import os
import shutil
import uuid
import re
import tempfile
from datetime import datetime
from typing import List, Optional, Dict, Tuple
from urllib.parse import quote

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from config import settings
from database import engine, Base, get_db, run_migrations, init_db_with_retry
from models import Manual, ManualImage, ManualRevision, AiModel
from schemas import (
    ManualResponse, ManualDetailResponse, ManualUpdate,
    ManualCreate, ManualImageResponse, ManualImageUpdateMetaRequest, ExtractFrameRequest,
    ManualRefineRequest, ManualRefineResponse, GenerateFromExistingVideoRequest,
    ManualRevisionResponse, DashboardStatsResponse,
    ApiKeyStatusResponse, AiModelResponse, AiModelSelectionUpdateRequest,
    ApiKeyAddRequest, ApiKeySelectRequest, ApiKeyItemResponse, ApiKeysStatusResponse,
    BackupItemResponse, BackupRestoreResponse
)

from services.video_service import VideoService
from services.gemini_service import GeminiService, classify_gemini_model_metadata
from services.pdf_service import PDFService
from services.html_import_service import HtmlImportService
from services.key_service import KeyService
from services.backup_service import BackupService


# データベーステーブル作成および既存DB向けマイグレーションの実行（DB起動待ちリトライ付き）
init_db_with_retry()

app = FastAPI(title="ManualAI v3 Argon Edition API")

# CORS設定（withCredentials: true との共存のためオリジンを動的許可）
cors_origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]

if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=r"https?://.*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://.*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# メディアおよびバックアップディレクトリの存在保証
os.makedirs(os.path.join(settings.MEDIA_DIR, "videos"), exist_ok=True)
os.makedirs(os.path.join(settings.MEDIA_DIR, "images"), exist_ok=True)
os.makedirs(os.path.join(settings.MEDIA_DIR, "pdfs"), exist_ok=True)
os.makedirs(settings.BACKUP_DIR, exist_ok=True)


# ==============================================================================
# ヘルパー関数（算出メタデータ・バージョン履歴作成）
# ==============================================================================
def _compute_manual_metrics(manual: Manual, include_revisions: bool = False) -> Manual:
    """
    ダッシュボードやエディタでステップ数・読了時間・サムネイル画像を表示できるよう、
    モデルインスタンスに算出プロパティを付与する。
    """
    content = manual.content or ""
    images = manual.images or []

    # 先頭画像のパスをサムネイルとして設定
    manual.thumbnail_path = images[0].image_path if len(images) > 0 else None
    manual.image_count = len(images)

    # Markdownの見出し（## または ###）からステップ数を推計
    headings = re.findall(r'^#{2,3}\s+.+$', content, flags=re.MULTILINE)
    manual.step_count = len(headings) if len(headings) > 0 else (1 if content.strip() else 0)

    # 日本語文字数（平均500文字/分）＋画像確認時間（1枚あたり10秒）から読了目安時間を算出
    clean_text = re.sub(r'!\[[^\]]*\]\([^)]+\)', '', content)
    char_count = len(clean_text.strip())
    estimated_minutes = max(1, round((char_count / 500.0) + (len(images) * 0.15)))
    manual.reading_time_minutes = estimated_minutes

    # リビジョン総数を常に算出してダッシュボード等でも参照可能にする
    manual.revision_count = len(manual.revisions or [])

    return manual


def _record_revision(db: Session, manual: Manual, summary: str = "手動保存") -> ManualRevision:
    """
    手順書の変更履歴（スナップショット）を保存し、いつでも過去の状態へ復元できるようにする。
    """
    rev = ManualRevision(
        manual_id=manual.id,
        title=manual.title,
        content=manual.content or "",
        change_summary=summary
    )
    db.add(rev)
    db.commit()
    db.refresh(rev)
    return rev


# ==============================================================================
# 動画ストリーミング配信 (HTTP 206 Partial Content 対応)
# ==============================================================================
@app.get("/api/media/videos/{filename}")
def stream_video(filename: str, request: Request):
    """
    ブラウザのHTML5動画プレイヤーで任意の秒数へ滑らかにシークできるよう、
    HTTP Range Requests (206 Partial Content) に対応したストリーミング配信を行う。
    """
    video_path = os.path.join(settings.MEDIA_DIR, "videos", filename)
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video file not found")

    file_size = os.path.getsize(video_path)
    range_header = request.headers.get("range")

    if not range_header:
        def full_file_iterator():
            with open(video_path, "rb") as f:
                while chunk := f.read(1024 * 1024):
                    yield chunk

        return StreamingResponse(
            full_file_iterator(),
            media_type="video/mp4",
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
            }
        )

    try:
        units, range_str = range_header.split("=")
        if units.strip() != "bytes":
            raise ValueError()

        start_str, end_str = range_str.split("-")
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1

        if start >= file_size or end >= file_size or start > end:
            raise ValueError()

    except ValueError:
        return Response(
            status_code=416,
            headers={
                "Content-Range": f"bytes */{file_size}",
                "Accept-Ranges": "bytes"
            }
        )

    chunk_size = (end - start) + 1

    def range_stream_iterator():
        with open(video_path, "rb") as f:
            f.seek(start)
            bytes_left = chunk_size
            while bytes_left > 0:
                read_size = min(1024 * 1024, bytes_left)
                data = f.read(read_size)
                if not data:
                    break
                bytes_left -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_size),
        "Content-Type": "video/mp4",
    }

    return StreamingResponse(
        range_stream_iterator(),
        status_code=206,
        headers=headers,
        media_type="video/mp4"
    )


# 静止画等の静的メディア配信
app.mount("/api/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")

gemini_service = GeminiService()

COOKIE_KEY_NAME = "gemini_user_api_keys"


# ==============================================================================
# APIキー管理 (暗号化 HttpOnly Cookie)
# ==============================================================================
def get_storage_data_from_cookie(request: Request) -> dict:
    """HttpOnly Cookieから暗号化データを復号して取得する。"""
    encrypted_token = request.cookies.get(COOKIE_KEY_NAME)
    if not encrypted_token:
        legacy_token = request.cookies.get("gemini_user_api_key")
        if legacy_token:
            encrypted_token = legacy_token

    if encrypted_token:
        data = KeyService.decrypt_data(encrypted_token)
        if data and isinstance(data, dict):
            return data
    return {"active_id": None, "keys": []}


def save_storage_data_to_cookie(response: Response, storage_data: dict) -> str:
    """辞書データを暗号化して HttpOnly Cookie に保存する。"""
    encrypted_token = KeyService.encrypt_data(storage_data)
    response.set_cookie(
        key=COOKIE_KEY_NAME,
        value=encrypted_token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 90
    )
    return encrypted_token


def get_current_api_key(request: Request) -> Optional[str]:
    """現在アクティブなAPIキーの文字列を取得する。"""
    storage = get_storage_data_from_cookie(request)
    active_id = storage.get("active_id")
    keys = storage.get("keys", [])

    if active_id and keys:
        for k in keys:
            if k.get("id") == active_id:
                return k.get("api_key")

    if keys:
        return keys[0].get("api_key")

    return None


@app.get("/api/settings/api-keys", response_model=ApiKeysStatusResponse)
def get_api_keys_status(request: Request):
    storage = get_storage_data_from_cookie(request)
    active_id = storage.get("active_id")
    keys_data = storage.get("keys", [])

    items: List[ApiKeyItemResponse] = []
    active_label = None

    for k in keys_data:
        kid = k.get("id", "")
        label = k.get("label", "登録キー")
        raw_key = k.get("api_key", "")
        is_active = (kid == active_id) if active_id else False

        if is_active:
            active_label = label

        items.append(ApiKeyItemResponse(
            id=kid,
            label=label,
            masked_key=KeyService.mask_api_key(raw_key),
            is_active=is_active
        ))

    if items and not any(i.is_active for i in items):
        items[0].is_active = True
        active_id = items[0].id
        active_label = items[0].label

    fallback_key = settings.GEMINI_API_KEY
    using_fallback = len(items) == 0 and bool(fallback_key and fallback_key.strip())
    fallback_masked = KeyService.mask_api_key(fallback_key) if fallback_key else None

    return ApiKeysStatusResponse(
        active_id=active_id,
        active_label=active_label,
        keys=items,
        using_fallback=using_fallback,
        fallback_masked_key=fallback_masked
    )


@app.post("/api/settings/api-keys")
def add_api_key(req: ApiKeyAddRequest, request: Request, response: Response):
    clean_key = req.api_key.strip()
    clean_label = req.label.strip() if req.label and req.label.strip() else "APIキー"

    if not clean_key:
        raise HTTPException(status_code=400, detail="APIキーを入力してください。")

    try:
        gemini_service.get_client(api_key=clean_key)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"APIキーの検証に失敗しました: {str(e)}")

    storage = get_storage_data_from_cookie(request)
    keys = storage.get("keys", [])

    new_id = f"key_{uuid.uuid4().hex[:8]}"
    new_item = {
        "id": new_id,
        "label": clean_label,
        "api_key": clean_key
    }
    keys.append(new_item)
    storage["keys"] = keys
    storage["active_id"] = new_id

    save_storage_data_to_cookie(response, storage)
    return {"message": f"APIキー「{clean_label}」を追加し、有効化しました。", "id": new_id}


@app.put("/api/settings/api-keys/active")
def select_active_api_key(req: ApiKeySelectRequest, request: Request, response: Response):
    storage = get_storage_data_from_cookie(request)
    keys = storage.get("keys", [])

    target_item = next((k for k in keys if k.get("id") == req.id), None)
    if not target_item:
        raise HTTPException(status_code=404, detail="指定されたAPIキーが見つかりません。")

    storage["active_id"] = req.id
    save_storage_data_to_cookie(response, storage)
    return {"message": f"使用するAPIキーを「{target_item.get('label')}」に切り替えました。"}


@app.delete("/api/settings/api-keys/{key_id}")
def delete_api_key_item(key_id: str, request: Request, response: Response):
    storage = get_storage_data_from_cookie(request)
    keys = storage.get("keys", [])

    filtered_keys = [k for k in keys if k.get("id") != key_id]
    if len(filtered_keys) == len(keys):
        raise HTTPException(status_code=404, detail="指定されたAPIキーが見つかりません。")

    storage["keys"] = filtered_keys

    if storage.get("active_id") == key_id:
        if filtered_keys:
            storage["active_id"] = filtered_keys[0].get("id")
        else:
            storage["active_id"] = None

    save_storage_data_to_cookie(response, storage)
    return {"message": "APIキーを削除しました。"}


@app.get("/api/settings/api-key", response_model=ApiKeyStatusResponse)
def get_api_key_status(request: Request):
    user_key = get_current_api_key(request)
    if user_key:
        return ApiKeyStatusResponse(is_set=True, masked_key=KeyService.mask_api_key(user_key), using_fallback=False)
    fallback_key = settings.GEMINI_API_KEY
    if fallback_key and fallback_key.strip():
        return ApiKeyStatusResponse(is_set=False, masked_key=KeyService.mask_api_key(fallback_key), using_fallback=True)
    return ApiKeyStatusResponse(is_set=False, masked_key=None, using_fallback=False)


def _serialize_ai_models(models: List[AiModel]) -> List[AiModelResponse]:
    """
    DBに保存されたAIモデル一覧に、本アプリへの適性（おすすめ表記）と消費クレジット目安を付与し、
    おすすめモデルが上位・用途外モデルが下位に表示されるよう整列して返却する。
    """
    enriched = []
    for m in models:
        meta = classify_gemini_model_metadata(m.id, m.name or "", m.description or "")
        enriched.append((
            meta["display_priority"],
            m.sort_order or 0,
            m.id,
            AiModelResponse(
                id=m.id,
                name=m.name,
                description=m.description,
                is_enabled=m.is_enabled,
                sort_order=m.sort_order,
                updated_at=m.updated_at,
                is_recommended=meta["is_recommended"],
                suitability=meta["suitability"],
                recommendation_badge=meta["recommendation_badge"],
                suitability_note=meta["suitability_note"],
                credit_cost_level=meta["credit_cost_level"],
                credit_cost_label=meta["credit_cost_label"],
            )
        ))
    enriched.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in enriched]


@app.get("/api/models", response_model=List[AiModelResponse])
def get_enabled_models(db: Session = Depends(get_db)):
    """
    動画アップロード画面・エディタ画面の選択肢として使用するよう設定されたAIモデル一覧を返却する。
    """
    models = db.query(AiModel).filter(
        AiModel.is_enabled == True
    ).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    return _serialize_ai_models(models)


@app.get("/api/settings/models", response_model=List[AiModelResponse])
def get_all_downloaded_models(db: Session = Depends(get_db)):
    """
    設定画面用：ダウンロード済みの全Gemini AIモデル一覧（使用可否フラグ含む）を返却する。
    """
    models = db.query(AiModel).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    return _serialize_ai_models(models)


@app.post("/api/settings/models/sync", response_model=List[AiModelResponse])
def sync_gemini_models(request: Request, db: Session = Depends(get_db)):
    """
    設定画面の「AIモデル更新」機能：
    現在有効なAPIキーを用いて Gemini API から利用可能なモデル一覧をダウンロードし、
    既存の「使用するモデル（is_enabled）」設定を維持したままデータベースを更新する。
    """
    user_key = get_current_api_key(request)
    try:
        fetched_models = gemini_service.fetch_available_gemini_models(api_key=user_key)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    existing_models = db.query(AiModel).all()
    existing_map = {m.id: m for m in existing_models}
    fetched_ids = set()
    now = datetime.utcnow()

    for item in fetched_models:
        mid = item["id"]
        fetched_ids.add(mid)
        if mid in existing_map:
            db_model = existing_map[mid]
            db_model.name = item["name"]
            db_model.description = item["description"]
            db_model.sort_order = item["sort_order"]
            db_model.updated_at = now
        else:
            new_model = AiModel(
                id=mid,
                name=item["name"],
                description=item["description"],
                is_enabled=False,
                sort_order=item["sort_order"],
                updated_at=now
            )
            db.add(new_model)

    # API側で提供終了となったモデルを整理する
    for old_id, old_model in existing_map.items():
        if old_id not in fetched_ids:
            db.delete(old_model)

    db.commit()
    models = db.query(AiModel).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    return _serialize_ai_models(models)


@app.put("/api/settings/models", response_model=List[AiModelResponse])
def update_enabled_models(req: AiModelSelectionUpdateRequest, db: Session = Depends(get_db)):
    """
    設定画面の「使用するAIモデル設定」機能：
    指定されたモデルIDリストに基づいて、選択肢として使用するモデルの有効/無効を一括更新する。
    """
    enabled_set = set(req.enabled_model_ids or [])
    all_models = db.query(AiModel).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    now = datetime.utcnow()

    for m in all_models:
        new_state = m.id in enabled_set
        if m.is_enabled != new_state:
            m.is_enabled = new_state
            m.updated_at = now

    db.commit()
    models = db.query(AiModel).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    return _serialize_ai_models(models)


def _resolve_ai_model(db: Session, requested_model: Optional[str]) -> Tuple[str, List[str]]:
    """
    リクエストで指定されたモデル名、および設定画面で有効化されているモデル一覧を解決する。
    モデルが未指定かつ有効化モデルも未設定の場合は 400 エラーで設定画面での設定を促す。
    """
    enabled_models = db.query(AiModel).filter(
        AiModel.is_enabled == True
    ).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()
    enabled_ids = [m.id for m in enabled_models]

    clean_req = requested_model.strip() if (requested_model and requested_model.strip()) else None
    target_model = clean_req or (enabled_ids[0] if enabled_ids else None)

    if not target_model:
        raise HTTPException(
            status_code=400,
            detail="使用するAIモデルが設定されていません。設定画面からAIモデルのダウンロードおよび使用モデルの設定を行ってください。"
        )

    return target_model, enabled_ids


# ==============================================================================
# ダッシュボード統計サマリー & 手順書 CRUD API
# ==============================================================================
@app.get("/api/stats/summary", response_model=DashboardStatsResponse)
def get_dashboard_stats(db: Session = Depends(get_db)):
    """ダッシュボード全体の統計情報を集計して返却する。"""
    manuals = db.query(Manual).all()
    total_images = db.query(ManualImage).count()

    published_count = 0
    draft_count = 0
    review_count = 0
    favorite_count = 0
    with_video_count = 0
    categories: Dict[str, int] = {}

    for m in manuals:
        st = getattr(m, "status", "published") or "published"
        if st == "draft":
            draft_count += 1
        elif st == "review":
            review_count += 1
        else:
            published_count += 1

        if getattr(m, "is_favorite", False):
            favorite_count += 1

        if m.video_path:
            with_video_count += 1

        cat = getattr(m, "category", "業務手順") or "業務手順"
        categories[cat] = categories.get(cat, 0) + 1

    return DashboardStatsResponse(
        total_manuals=len(manuals),
        published_count=published_count,
        draft_count=draft_count,
        review_count=review_count,
        favorite_count=favorite_count,
        with_video_count=with_video_count,
        total_images=total_images,
        categories=categories
    )


@app.get("/api/manuals", response_model=List[ManualResponse])
def list_manuals(db: Session = Depends(get_db)):
    """全手順書の一覧を算出メトリクス付きで返却する。"""
    manuals = db.query(Manual).order_by(Manual.updated_at.desc(), Manual.created_at.desc()).all()
    return [_compute_manual_metrics(m) for m in manuals]


@app.get("/api/manuals/{manual_id}", response_model=ManualDetailResponse)
def get_manual(manual_id: int, db: Session = Depends(get_db)):
    """指定された手順書の詳細（画像一覧・リビジョン件数含む）を取得する。"""
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")
    return _compute_manual_metrics(manual, include_revisions=True)


@app.post("/api/manuals", response_model=ManualResponse)
def create_manual(manual: ManualCreate, db: Session = Depends(get_db)):
    """新規手順書レコードを作成する。"""
    db_manual = Manual(
        title=manual.title,
        content=manual.content,
        video_path=manual.video_path,
        category=manual.category or "業務手順",
        tags=manual.tags or "",
        status=manual.status or "published",
        is_favorite=bool(manual.is_favorite),
        template_type=manual.template_type or "standard"
    )
    db.add(db_manual)
    db.commit()
    db.refresh(db_manual)
    _record_revision(db, db_manual, "新規作成")
    return _compute_manual_metrics(db_manual)


@app.put("/api/manuals/{manual_id}", response_model=ManualResponse)
def update_manual(manual_id: int, manual_update: ManualUpdate, db: Session = Depends(get_db)):
    """手順書のタイトル・本文・カテゴリ・タグ・ステータスを更新し、履歴スナップショットを記録する。"""
    db_manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not db_manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    content_changed = False
    if manual_update.title is not None:
        if db_manual.title != manual_update.title:
            content_changed = True
        db_manual.title = manual_update.title
    if manual_update.content is not None:
        if db_manual.content != manual_update.content:
            content_changed = True
        db_manual.content = manual_update.content
    if manual_update.category is not None:
        db_manual.category = manual_update.category
    if manual_update.tags is not None:
        db_manual.tags = manual_update.tags
    if manual_update.status is not None:
        db_manual.status = manual_update.status
    if manual_update.is_favorite is not None:
        db_manual.is_favorite = manual_update.is_favorite

    db_manual.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(db_manual)

    if content_changed:
        summary = manual_update.change_summary or "手動保存"
        _record_revision(db, db_manual, summary)

    return _compute_manual_metrics(db_manual)


@app.patch("/api/manuals/{manual_id}/favorite", response_model=ManualResponse)
def toggle_manual_favorite(manual_id: int, db: Session = Depends(get_db)):
    """手順書のお気に入り（ピン留め）状態を反転させる。"""
    db_manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not db_manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    db_manual.is_favorite = not bool(db_manual.is_favorite)
    db.commit()
    db.refresh(db_manual)
    return _compute_manual_metrics(db_manual)


@app.post("/api/manuals/{manual_id}/duplicate", response_model=ManualResponse)
def duplicate_manual(manual_id: int, db: Session = Depends(get_db)):
    """
    既存の手順書を複製して新しい手順書を作成する。
    元の手順書と画像ファイルが干渉しないよう、切り出し・追加画像も別ファイルとして物理コピーする。
    """
    orig = db.query(Manual).filter(Manual.id == manual_id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="Manual not found")

    new_manual = Manual(
        title=f"{orig.title} (コピー)",
        content=orig.content or "",
        video_path=orig.video_path,
        category=orig.category or "業務手順",
        tags=orig.tags or "",
        status="draft",
        is_favorite=False,
        template_type=orig.template_type or "standard"
    )
    db.add(new_manual)
    db.commit()
    db.refresh(new_manual)

    new_content = orig.content or ""
    unique_suffix = uuid.uuid4().hex[:6]

    for idx, img in enumerate(orig.images or []):
        orig_abs_path = os.path.join(settings.MEDIA_DIR, img.image_path)
        orig_filename = os.path.basename(img.image_path)
        ext = os.path.splitext(orig_filename)[1] or ".png"
        new_filename = f"manual_{new_manual.id}_dup_{idx}_{unique_suffix}{ext}"
        new_rel_path = f"images/{new_filename}"
        new_abs_path = os.path.join(settings.MEDIA_DIR, "images", new_filename)

        if os.path.exists(orig_abs_path):
            try:
                shutil.copy2(orig_abs_path, new_abs_path)
            except Exception as e:
                print(f"Warning: Failed to copy image on duplicate: {e}")
                new_rel_path = img.image_path
        else:
            new_rel_path = img.image_path

        dup_img = ManualImage(
            manual_id=new_manual.id,
            image_path=new_rel_path,
            timestamp=img.timestamp,
            description=img.description,
            image_type=img.image_type or "extracted",
            sort_order=img.sort_order or idx
        )
        db.add(dup_img)

        if orig_filename in new_content:
            new_content = new_content.replace(orig_filename, os.path.basename(new_rel_path))

    new_manual.content = new_content
    db.commit()
    db.refresh(new_manual)

    _record_revision(db, new_manual, f"「{orig.title}」から複製")
    return _compute_manual_metrics(new_manual)


@app.delete("/api/manuals/{manual_id}")
def delete_manual(manual_id: int, db: Session = Depends(get_db)):
    """手順書および関連するメディアファイルを削除する（他手順書で共有されている動画は保護する）。"""
    db_manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not db_manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    if db_manual.video_path and os.path.exists(db_manual.video_path):
        other_using_video = db.query(Manual).filter(
            Manual.id != manual_id,
            Manual.video_path == db_manual.video_path
        ).count()
        if other_using_video == 0:
            try:
                os.remove(db_manual.video_path)
            except Exception as e:
                print(f"Error removing video file: {e}")

    for img in db_manual.images:
        abs_img_path = os.path.join(settings.MEDIA_DIR, img.image_path)
        if os.path.exists(abs_img_path):
            try:
                os.remove(abs_img_path)
            except Exception as e:
                print(f"Error removing image file: {e}")

    db.delete(db_manual)
    db.commit()
    return {"message": "Manual successfully deleted"}


# ==============================================================================
# バージョン履歴（リビジョン）API
# ==============================================================================
@app.get("/api/manuals/{manual_id}/revisions", response_model=List[ManualRevisionResponse])
def list_manual_revisions(manual_id: int, db: Session = Depends(get_db)):
    """手順書の保存・AI補正履歴一覧を新しい順で取得する。"""
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")
    return db.query(ManualRevision).filter(
        ManualRevision.manual_id == manual_id
    ).order_by(ManualRevision.created_at.desc(), ManualRevision.id.desc()).all()


@app.post("/api/manuals/{manual_id}/revisions/{revision_id}/restore", response_model=ManualDetailResponse)
def restore_manual_revision(manual_id: int, revision_id: int, db: Session = Depends(get_db)):
    """指定したバージョン履歴の時点へタイトルと本文を復元する。"""
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    revision = db.query(ManualRevision).filter(
        ManualRevision.id == revision_id,
        ManualRevision.manual_id == manual_id
    ).first()
    if not revision:
        raise HTTPException(status_code=404, detail="Revision not found")

    manual.title = revision.title
    manual.content = revision.content
    manual.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(manual)

    _record_revision(db, manual, f"履歴復元 ({revision.created_at.strftime('%m/%d %H:%M')} の状態へ復元)")
    return _compute_manual_metrics(manual, include_revisions=True)


# ==============================================================================
# 動画アップロード & AI手順書自動生成 API
# ==============================================================================
@app.post("/api/manuals/upload", response_model=ManualDetailResponse)
async def upload_and_generate_manual(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    template_type: Optional[str] = Form("standard"),
    detail_level: Optional[str] = Form("normal"),
    prompt_instruction: Optional[str] = Form(None),
    model_name: Optional[str] = Form(None),
    skip_ai: Optional[bool] = Form(False),
    db: Session = Depends(get_db)
):
    """
    動画をアップロードし、AIによる自動生成または手動編集用の初期マニュアルを作成する。
    v3ではテンプレート種別・詳細度・カテゴリ・タグ指定に対応している。
    """
    user_api_key = get_current_api_key(request)

    selected_model = None
    fallback_models: List[str] = []
    if not skip_ai:
        selected_model, fallback_models = _resolve_ai_model(db, model_name)

    file_ext = os.path.splitext(file.filename)[1] if file.filename else ".mp4"
    unique_id = str(uuid.uuid4())
    video_filename = f"{unique_id}{file_ext}"
    video_save_path = os.path.join(settings.MEDIA_DIR, "videos", video_filename)

    try:
        with open(video_save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"動画の保存に失敗しました: {str(e)}")

    orig_name = (
        title.strip()
        if (title and title.strip())
        else (os.path.splitext(file.filename)[0] if file.filename else "新規動画マニュアル")
    )

    if skip_ai:
        initial_content = (
            f"# {orig_name}\n\n"
            "## 1. 概要\n"
            "この手順書の目的や前提条件を記述してください。\n\n"
            "## 2. 操作手順\n"
            "### Step 1: 最初の操作\n"
            "左側の動画プレイヤーから「静止画切り出し」または「切り出して挿入」をクリックして手順を作成できます。\n"
        )
        db_manual = Manual(
            title=orig_name,
            content=initial_content,
            video_path=video_save_path,
            category=category.strip() if (category and category.strip()) else "業務手順",
            tags=tags.strip() if (tags and tags.strip()) else "",
            status="draft",
            is_favorite=False,
            template_type=template_type or "standard"
        )
        db.add(db_manual)
        db.commit()
        db.refresh(db_manual)
        _record_revision(db, db_manual, "手動モード初期作成")
        return _compute_manual_metrics(db_manual, include_revisions=True)

    # AI解析の実行
    try:
        gen_result = gemini_service.generate_manual_from_video(
            video_path=video_save_path,
            model_name=selected_model,
            user_instruction=prompt_instruction,
            api_key=user_api_key,
            template_type=template_type or "standard",
            detail_level=detail_level or "normal",
            fallback_models=fallback_models
        )
    except Exception as e:
        if os.path.exists(video_save_path):
            os.remove(video_save_path)
        raise HTTPException(status_code=500, detail=str(e))

    final_title = title.strip() if (title and title.strip()) else gen_result.title
    final_category = (
        category.strip()
        if (category and category.strip() and category.strip() not in ("未分類", "AUTO"))
        else (gen_result.suggested_category or "業務手順")
    )
    final_tags = (
        tags.strip()
        if (tags and tags.strip())
        else (gen_result.suggested_tags or "")
    )

    db_manual = Manual(
        title=final_title,
        content="",
        video_path=video_save_path,
        category=final_category,
        tags=final_tags,
        status="published",
        is_favorite=False,
        template_type=template_type or "standard"
    )
    db.add(db_manual)
    db.commit()
    db.refresh(db_manual)

    extracted_image_urls = {}

    for i, keyframe in enumerate(gen_result.keyframes):
        img_filename = f"manual_{db_manual.id}_{i}_{unique_id[:8]}.png"
        try:
            rel_image_path = VideoService.extract_frame(
                video_path=video_save_path,
                timestamp=keyframe.timestamp,
                output_filename=img_filename
            )

            db_image = ManualImage(
                manual_id=db_manual.id,
                image_path=rel_image_path,
                timestamp=keyframe.timestamp,
                description=keyframe.description,
                image_type="extracted",
                sort_order=i
            )
            db.add(db_image)
            extracted_image_urls[i] = f"/api/media/{rel_image_path}"
        except Exception as e:
            print(f"Failed to extract frame at {keyframe.timestamp}s: {e}")

    db.commit()

    final_content = gen_result.content
    for i, keyframe in enumerate(gen_result.keyframes):
        pattern = re.compile(rf'!\s*\[([^\]]*)\]\s*\(\s*{i}\s*\)')
        if i in extracted_image_urls:
            url = extracted_image_urls[i]
            desc = keyframe.description or "静止画"
            final_content = pattern.sub(f'![{desc}]({url})', final_content)
        else:
            final_content = pattern.sub(f'*([静止画抽出失敗 ({keyframe.timestamp:.1f}s)])*', final_content)

    db_manual.content = final_content
    db.commit()
    db.refresh(db_manual)

    _record_revision(db, db_manual, f"AI自動生成 ({selected_model})")
    return _compute_manual_metrics(db_manual, include_revisions=True)


@app.post("/api/manuals/{manual_id}/generate-from-video", response_model=ManualDetailResponse)
def generate_manual_from_existing_video(
    manual_id: int,
    req: GenerateFromExistingVideoRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    手動モード等で作成された既存手順書に紐づく動画から、後からAI自動生成を実行する。
    """
    user_api_key = get_current_api_key(request)
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual or not manual.video_path or not os.path.exists(manual.video_path):
        raise HTTPException(status_code=404, detail="紐付けられた動画ファイルが見つかりません。")

    selected_model, fallback_models = _resolve_ai_model(db, req.model_name)

    try:
        gen_result = gemini_service.generate_manual_from_video(
            video_path=manual.video_path,
            model_name=selected_model,
            user_instruction=req.prompt_instruction,
            api_key=user_api_key,
            template_type=req.template_type or manual.template_type or "standard",
            detail_level=req.detail_level or "normal",
            fallback_models=fallback_models
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    unique_id = uuid.uuid4().hex[:8]
    extracted_image_urls = {}

    for i, keyframe in enumerate(gen_result.keyframes):
        img_filename = f"manual_{manual.id}_gen_{i}_{unique_id}.png"
        try:
            rel_image_path = VideoService.extract_frame(
                video_path=manual.video_path,
                timestamp=keyframe.timestamp,
                output_filename=img_filename
            )
            db_image = ManualImage(
                manual_id=manual.id,
                image_path=rel_image_path,
                timestamp=keyframe.timestamp,
                description=keyframe.description,
                image_type="extracted",
                sort_order=i
            )
            db.add(db_image)
            extracted_image_urls[i] = f"/api/media/{rel_image_path}"
        except Exception as e:
            print(f"Failed to extract frame at {keyframe.timestamp}s: {e}")

    db.commit()

    final_content = gen_result.content
    for i, keyframe in enumerate(gen_result.keyframes):
        pattern = re.compile(rf'!\s*\[([^\]]*)\]\s*\(\s*{i}\s*\)')
        if i in extracted_image_urls:
            url = extracted_image_urls[i]
            desc = keyframe.description or "静止画"
            final_content = pattern.sub(f'![{desc}]({url})', final_content)
        else:
            final_content = pattern.sub(f'*([静止画抽出失敗 ({keyframe.timestamp:.1f}s)])*', final_content)

    manual.title = gen_result.title or manual.title
    manual.content = final_content
    if not manual.tags and gen_result.suggested_tags:
        manual.tags = gen_result.suggested_tags
    manual.status = "published"
    manual.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(manual)

    _record_revision(db, manual, f"動画からAI再生成 ({selected_model})")
    return _compute_manual_metrics(manual, include_revisions=True)


@app.post("/api/manuals/import-html", response_model=ManualDetailResponse)
async def import_manual_from_html(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """
    HTML形式で作成・書き出しされた手順書を読み込み、Markdown本文と埋め込み画像を抽出して
    エディタ画面で再編集可能な手順書レコードとして登録する。
    """
    filename = file.filename or "imported_manual.html"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".html", ".htm"):
        raise HTTPException(status_code=400, detail="HTMLファイル（.html / .htm）を選択してください。")

    raw_bytes = await file.read()
    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(status_code=400, detail="アップロードされたHTMLファイルが空です。")

    try:
        parsed = HtmlImportService.parse_html_manual(raw_bytes, filename)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"HTMLの解析に失敗しました: {str(e)}")

    final_title = (title.strip() if title and title.strip() else parsed.title) or "インポート手順書"
    final_category = (category.strip() if category and category.strip() else parsed.category) or "業務手順"
    final_tags = tags.strip() if tags and tags.strip() else parsed.tags

    db_manual = Manual(
        title=final_title,
        content=parsed.content,
        video_path=None,
        category=final_category,
        tags=final_tags,
        status="draft",
        template_type="standard"
    )
    db.add(db_manual)
    db.commit()
    db.refresh(db_manual)

    # HTML内にBase64埋め込み画像が含まれていた場合はサーバーへ保存し、本文中の参照を差し替える
    if parsed.embedded_images:
        try:
            placeholder_map, image_records = HtmlImportService.save_extracted_images(
                manual_id=db_manual.id,
                embedded_images=parsed.embedded_images,
                media_dir=settings.MEDIA_DIR
            )
            updated_content = db_manual.content or ""
            for placeholder, img_url in placeholder_map.items():
                updated_content = updated_content.replace(placeholder, img_url)
            db_manual.content = updated_content

            for idx, rec in enumerate(image_records):
                db_img = ManualImage(
                    manual_id=db_manual.id,
                    image_path=rec["image_path"],
                    timestamp=None,
                    description=rec["description"],
                    image_type="uploaded",
                    sort_order=idx
                )
                db.add(db_img)

            db.commit()
            db.refresh(db_manual)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"HTML内の埋め込み画像の保存に失敗しました: {str(e)}")

    _record_revision(db, db_manual, f"HTML手順書からインポート ({filename})")
    return _compute_manual_metrics(db_manual, include_revisions=True)


# ==============================================================================
# エクスポート API (PDF / HTML / Markdown)
# ==============================================================================
@app.get("/api/manuals/{manual_id}/pdf")
def export_pdf(manual_id: int, include_toc: bool = True, db: Session = Depends(get_db)):
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    created_at_str = manual.updated_at.strftime("%Y-%m-%d %H:%M") if manual.updated_at else manual.created_at.strftime("%Y-%m-%d %H:%M")
    pdf_filename = f"manual_{manual_id}.pdf"
    pdf_path = os.path.join(settings.MEDIA_DIR, "pdfs", pdf_filename)

    PDFService.generate_pdf(
        title=manual.title,
        markdown_content=manual.content or "",
        created_at_str=created_at_str,
        output_path=pdf_path,
        category=getattr(manual, "category", None),
        tags=getattr(manual, "tags", None),
        include_toc=include_toc
    )

    encoded_filename = quote(manual.title.replace(' ', '_'))
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}.pdf"}
    )


@app.get("/api/manuals/{manual_id}/html")
def export_html(
    manual_id: int,
    include_toc: bool = True,
    toc_style: str = "top",
    db: Session = Depends(get_db)
):
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    created_at_str = manual.updated_at.strftime("%Y-%m-%d %H:%M") if manual.updated_at else manual.created_at.strftime("%Y-%m-%d %H:%M")
    html_content = PDFService.generate_html(
        title=manual.title,
        markdown_content=manual.content or "",
        created_at_str=created_at_str,
        category=getattr(manual, "category", None),
        tags=getattr(manual, "tags", None),
        include_toc=include_toc,
        toc_style=toc_style
    )

    encoded_filename = quote(manual.title.replace(' ', '_'))
    return Response(
        content=html_content,
        media_type="text/html",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}.html"}
    )


@app.get("/api/manuals/{manual_id}/markdown")
def export_markdown(manual_id: int, db: Session = Depends(get_db)):
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    encoded_filename = quote(manual.title.replace(' ', '_'))
    return Response(
        content=manual.content or "",
        media_type="text/markdown",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}.md"}
    )


# ==============================================================================
# 画像操作 API（フレーム切り出し・任意アップロード・説明編集・Canvas上書き・削除）
# ==============================================================================
@app.post("/api/manuals/{manual_id}/extract-frame", response_model=ManualImageResponse)
def extract_frame_custom(
    manual_id: int,
    req: ExtractFrameRequest,
    db: Session = Depends(get_db)
):
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual or not manual.video_path:
        raise HTTPException(status_code=404, detail="Manual or associated video not found")

    if not os.path.exists(manual.video_path):
        raise HTTPException(status_code=404, detail="Video file missing on server")

    unique_id = str(uuid.uuid4())[:8]
    img_filename = f"manual_{manual.id}_user_{unique_id}.png"

    try:
        rel_image_path = VideoService.extract_frame(
            video_path=manual.video_path,
            timestamp=req.timestamp,
            output_filename=img_filename
        )

        description = req.description or f"静止画 ({req.timestamp:.1f}秒)"
        db_image = ManualImage(
            manual_id=manual.id,
            image_path=rel_image_path,
            timestamp=req.timestamp,
            description=description,
            image_type="extracted"
        )
        db.add(db_image)
        db.commit()
        db.refresh(db_image)
        return db_image
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract frame: {str(e)}")


@app.post("/api/manuals/{manual_id}/upload-image", response_model=ManualImageResponse)
async def upload_custom_image(
    manual_id: int,
    file: UploadFile = File(...),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    file_ext = os.path.splitext(file.filename)[1] if file.filename else ".png"
    if not file_ext:
        file_ext = ".png"

    unique_id = str(uuid.uuid4())[:8]
    img_filename = f"manual_{manual_id}_custom_{unique_id}{file_ext}"
    rel_image_path = f"images/{img_filename}"
    abs_image_save_path = os.path.join(settings.MEDIA_DIR, "images", img_filename)

    try:
        with open(abs_image_save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save custom image: {str(e)}")

    img_desc = description or (os.path.splitext(file.filename)[0] if file.filename else "追加画像")

    db_image = ManualImage(
        manual_id=manual.id,
        image_path=rel_image_path,
        timestamp=None,
        description=img_desc,
        image_type="uploaded"
    )
    db.add(db_image)
    db.commit()
    db.refresh(db_image)
    return db_image


@app.post("/api/manuals/{manual_id}/import-images", response_model=List[ManualImageResponse])
async def import_multiple_images(
    manual_id: int,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """
    手順書へ差し込むための画像ファイルのみを複数一括インポートして登録する。
    HTML逆編集後や手動作成時に大量のスクリーンショットをまとめて取り込む用途に対応する。
    """
    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    if not files:
        raise HTTPException(status_code=400, detail="インポートする画像ファイルを選択してください。")

    allowed_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg"}
    created_images: List[ManualImage] = []
    images_dir = os.path.join(settings.MEDIA_DIR, "images")
    os.makedirs(images_dir, exist_ok=True)

    for upload in files:
        orig_name = upload.filename or "image.png"
        ext = os.path.splitext(orig_name)[1].lower()
        content_type = (upload.content_type or "").lower()
        if ext not in allowed_exts and not content_type.startswith("image/"):
            raise HTTPException(
                status_code=400,
                detail=f"画像ファイル以外はインポートできません: {orig_name}"
            )
        if not ext or ext not in allowed_exts:
            ext = ".png"

        unique_id = str(uuid.uuid4())[:8]
        img_filename = f"manual_{manual_id}_import_{unique_id}{ext}"
        rel_image_path = f"images/{img_filename}"
        abs_image_save_path = os.path.join(images_dir, img_filename)

        try:
            with open(abs_image_save_path, "wb") as buffer:
                shutil.copyfileobj(upload.file, buffer)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"画像の保存に失敗しました ({orig_name}): {str(e)}")

        img_desc = os.path.splitext(os.path.basename(orig_name))[0] or "インポート画像"
        db_image = ManualImage(
            manual_id=manual.id,
            image_path=rel_image_path,
            timestamp=None,
            description=img_desc,
            image_type="uploaded"
        )
        db.add(db_image)
        created_images.append(db_image)

    db.commit()
    for img in created_images:
        db.refresh(img)
    return created_images


@app.patch("/api/manuals/{manual_id}/images/{image_id}", response_model=ManualImageResponse)
def update_manual_image_meta(
    manual_id: int,
    image_id: int,
    req: ManualImageUpdateMetaRequest,
    db: Session = Depends(get_db)
):
    """画像の説明文（キャプション）や並び順を更新する。"""
    image = db.query(ManualImage).filter(
        ManualImage.id == image_id,
        ManualImage.manual_id == manual_id
    ).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    if req.description is not None:
        image.description = req.description
    if req.sort_order is not None:
        image.sort_order = req.sort_order

    db.commit()
    db.refresh(image)
    return image


@app.delete("/api/manuals/{manual_id}/images/{image_id}")
def delete_manual_image(manual_id: int, image_id: int, db: Session = Depends(get_db)):
    image = db.query(ManualImage).filter(
        ManualImage.id == image_id,
        ManualImage.manual_id == manual_id
    ).first()

    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    abs_img_path = os.path.join(settings.MEDIA_DIR, image.image_path)
    if os.path.exists(abs_img_path):
        try:
            os.remove(abs_img_path)
        except Exception as e:
            print(f"Error removing image file: {e}")

    db.delete(image)
    db.commit()
    return {"message": "Image deleted successfully"}


@app.post("/api/manuals/{manual_id}/images/{image_id}/update", response_model=ManualImageResponse)
async def update_manual_image(
    manual_id: int,
    image_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    image = db.query(ManualImage).filter(
        ManualImage.id == image_id,
        ManualImage.manual_id == manual_id
    ).first()

    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    abs_img_path = os.path.join(settings.MEDIA_DIR, image.image_path)

    try:
        with open(abs_img_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update image file: {str(e)}")

    db.commit()
    db.refresh(image)
    return image


# ==============================================================================
# AI 補正・リライト API
# ==============================================================================
@app.post("/api/manuals/{manual_id}/refine", response_model=ManualRefineResponse)
def refine_manual(
    manual_id: int,
    req: ManualRefineRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    user_api_key = get_current_api_key(request)

    manual = db.query(Manual).filter(Manual.id == manual_id).first()
    if not manual:
        raise HTTPException(status_code=404, detail="Manual not found")

    if not req.instruction or not req.instruction.strip():
        raise HTTPException(status_code=400, detail="修正指示（プロンプト）を入力してください。")

    content_to_refine = req.current_content if req.current_content else (manual.content or "")
    if not content_to_refine.strip():
        raise HTTPException(status_code=400, detail="修正対象の手順書本文が空です。")

    selected_model, fallback_models = _resolve_ai_model(db, req.model_name)

    # AI補正実行前に現在の本文状態を自動的にリビジョンとしてバックアップする
    manual.content = content_to_refine
    db.commit()
    _record_revision(db, manual, "AI補正実行前の自動バックアップ")

    try:
        refined_content = gemini_service.refine_manual_content(
            current_content=content_to_refine,
            instruction=req.instruction,
            model_name=selected_model,
            api_key=user_api_key,
            fallback_models=fallback_models
        )
        manual.content = refined_content
        manual.updated_at = datetime.utcnow()
        db.commit()

        short_inst = req.instruction[:24] + ("..." if len(req.instruction) > 24 else "")
        rev = _record_revision(db, manual, f"AI補正: {short_inst}")
        return ManualRefineResponse(refined_content=refined_content, revision_id=rev.id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================================================================
# バックアップ・復元 (Backup & Restore) API
# ==============================================================================
@app.get("/api/backups", response_model=List[BackupItemResponse])
def list_backups():
    try:
        return BackupService.list_backups()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"バックアップ一覧の取得に失敗しました: {str(e)}")


@app.post("/api/backups", response_model=BackupItemResponse)
def create_backup(db: Session = Depends(get_db)):
    try:
        return BackupService.create_backup(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/backups/{filename}/download")
def download_backup(filename: str):
    try:
        archive_path = BackupService.get_backup_file_path(filename)
        return FileResponse(
            path=archive_path,
            media_type="application/gzip",
            filename=filename,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"バックアップのダウンロードに失敗しました: {str(e)}")


@app.post("/api/backups/{filename}/restore", response_model=BackupRestoreResponse)
def restore_backup(filename: str):
    try:
        archive_path = BackupService.get_backup_file_path(filename)
        return BackupService.restore_from_archive_path(archive_path)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/backups/restore-upload", response_model=BackupRestoreResponse)
async def restore_from_uploaded_archive(file: UploadFile = File(...)):
    if not file.filename or not file.filename.endswith(".tar.gz"):
        raise HTTPException(status_code=400, detail="バックアップファイルは .tar.gz 形式を指定してください。")

    temp_fd, temp_archive_path = tempfile.mkstemp(suffix=".tar.gz", prefix="upload_restore_")
    os.close(temp_fd)

    try:
        with open(temp_archive_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        return BackupService.restore_from_archive_path(temp_archive_path)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(temp_archive_path):
            try:
                os.remove(temp_archive_path)
            except OSError:
                pass


@app.delete("/api/backups/{filename}")
def delete_backup(filename: str):
    try:
        BackupService.delete_backup(filename)
        return {"message": f"バックアップ {filename} を削除しました。"}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"バックアップの削除に失敗しました: {str(e)}")
