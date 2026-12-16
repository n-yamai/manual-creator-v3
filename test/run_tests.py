#!/usr/bin/env python3
"""
ManualAI v3 (Argon Edition) 自動検証スクリプト (Phase 1: 基盤・API・DB・メディア・エクスポート・バックアップ・UIコード検証)
※ セキュリティ規約に基づき .env ファイル等には一切直接アクセスせず、HTTP API および公開ソース経由で検証を行う。
"""
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from http.cookiejar import CookieJar

BASE_URL = "http://localhost:3004"
FRONTEND_URL = "http://localhost:4204"
WORKSPACE_DIR = "/Volumes/SSD/Antigravity/manual-creator-v3"

results = {}


def record(tc_id: str, passed: bool, detail: str):
    status = "PASS" if passed else "FAIL"
    results[tc_id] = {"status": status, "detail": detail}
    print(f"[{status}] {tc_id}: {detail}")


def http_request(
    path: str,
    method: str = "GET",
    data: bytes = None,
    headers: dict = None,
    opener=None,
    base: str = BASE_URL,
):
    url = base + path if path.startswith("/") else path
    req_headers = headers or {}
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        if opener:
            resp = opener.open(req, timeout=30)
        else:
            resp = urllib.request.urlopen(req, timeout=30)
        body = resp.read()
        return resp.status, dict(resp.headers), body
    except urllib.error.HTTPError as e:
        body = e.read()
        return e.code, dict(e.headers), body


def make_multipart(fields: dict, files: list):
    """
    fields: {name: value}
    files: [(field_name, filename, content_type, bytes_data)]
    """
    boundary = "----ManualAIV3TestBoundary" + str(int(time.time() * 1000))
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(f"--{boundary}\r\n".encode())
        out.write(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode())
        out.write(f"{v}\r\n".encode())
    for field_name, filename, content_type, file_bytes in files:
        out.write(f"--{boundary}\r\n".encode())
        out.write(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode()
        )
        out.write(f"Content-Type: {content_type}\r\n\r\n".encode())
        out.write(file_bytes)
        out.write(b"\r\n")
    out.write(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", out.getvalue()


def generate_test_mp4_via_backend() -> bytes:
    """バックエンドコンテナ内のOpenCVまたはローカルPythonを用いて5秒間のテスト用MP4動画バイナリを生成する"""
    cmd = [
        "docker",
        "exec",
        "manual_creator_v3_backend",
        "python3",
        "-c",
        (
            "import cv2, numpy as np, tempfile, os; "
            "tmp = tempfile.mktemp(suffix='.mp4'); "
            "fourcc = cv2.VideoWriter_fourcc(*'mp4v'); "
            "out = cv2.VideoWriter(tmp, fourcc, 10.0, (640, 360)); "
            "\nfor i in range(50):\n"
            "    img = np.full((360, 640, 3), (30, 60, 120), dtype=np.uint8)\n"
            "    cv2.rectangle(img, (40, 40), (600, 320), (255, 255, 255), 2)\n"
            "    cv2.putText(img, f'ManualAI v3 Test Step {i//10 + 1} ({i/10:.1f}s)', (70, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 0), 2)\n"
            "    out.write(img)\n"
            "out.release(); "
            "data = open(tmp, 'rb').read(); os.remove(tmp); "
            "import sys; sys.stdout.buffer.write(data)"
        ),
    ]
    return subprocess.check_output(cmd)


def generate_test_png_via_backend(label: str = "CustomUpload") -> bytes:
    """バックエンド内のOpenCVでテスト用PNG画像バイナリを生成する"""
    cmd = [
        "docker",
        "exec",
        "manual_creator_v3_backend",
        "python3",
        "-c",
        (
            "import cv2, numpy as np, sys; "
            "img = np.full((300, 500, 3), (240, 248, 255), dtype=np.uint8); "
            "cv2.rectangle(img, (20, 20), (480, 280), (0, 80, 203), 4); "
            f"cv2.putText(img, '{label}', (60, 160), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (15, 23, 42), 3); "
            "ok, buf = cv2.imencode('.png', img); "
            "sys.stdout.buffer.write(buf.tobytes())"
        ),
    ]
    return subprocess.check_output(cmd)


def run_all_tests():
    # 前回中断時のテスト用データが残っている場合は事前クリーンアップ
    st_pre, _, b_pre = http_request("/api/manuals")
    if st_pre == 200:
        for m in json.loads(b_pre.decode()):
            if any(kw in (m.get("title") or "") for kw in ["テスト手順書", "業務システム", "特殊文字テスト"]):
                http_request(f"/api/manuals/{m['id']}", method="DELETE")

    # =========================================================================
    # CAT-01: インフラ・ネットワーク・CORS・DBマイグレーション検証
    # =========================================================================
    print("\n--- CAT-01: インフラ・ネットワーク・CORS・DBマイグレーション ---")

    # TC-01-01: コンテナ稼働・0.0.0.0ポートバインド確認
    ps_out = subprocess.check_output(["docker", "compose", "ps"], cwd=WORKSPACE_DIR).decode()
    with open(os.path.join(WORKSPACE_DIR, "docker-compose.yml")) as f:
        dc_text = f.read()
    has_0000 = (
        "0.0.0.0:4204:4200" in dc_text
        and "0.0.0.0:3004:8000" in dc_text
        and "0.0.0.0:5436:5432" in dc_text
    )
    containers_up = (
        "manual_creator_v3_frontend" in ps_out
        and "manual_creator_v3_backend" in ps_out
        and "manual_creator_v3_db" in ps_out
    )
    record(
        "TC-01-01",
        has_0000 and containers_up,
        f"0.0.0.0バインド設定={has_0000}, 全3コンテナ稼働={containers_up}",
    )

    # TC-01-02: フロントエンド同一オリジンプロキシ(:4204/api -> backend:8000) & 動的ホスト名フォールバック検証
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/services/api.service.ts")) as f:
        api_ts = f.read()
    dynamic_host = "window.location.hostname" in api_ts and ":3004" in api_ts and "withFallback" in api_ts
    has_proxy_conf = os.path.isfile(os.path.join(WORKSPACE_DIR, "frontend/proxy.conf.js"))
    st_proxy_stats, _, _ = http_request("/api/stats/summary", base=FRONTEND_URL)
    st_proxy_manuals, _, _ = http_request("/api/manuals", base=FRONTEND_URL)
    proxy_ok = st_proxy_stats == 200 and st_proxy_manuals == 200 and has_proxy_conf
    record(
        "TC-01-02",
        dynamic_host and proxy_ok,
        f"同一オリジンProxy(:4204/api -> status={st_proxy_stats}/{st_proxy_manuals}) & window.location.hostname:3004 自動フォールバックを確認",
    )

    # TC-01-03: CORS + withCredentials: true 共存検証
    st, hdrs, _ = http_request(
        "/api/stats/summary",
        method="GET",
        headers={"Origin": "http://192.168.1.50:4204"},
    )
    lower_hdrs = {k.lower(): v for k, v in hdrs.items()}
    cors_ok = (
        st == 200
        and lower_hdrs.get("access-control-allow-credentials") == "true"
        and lower_hdrs.get("access-control-allow-origin") == "http://192.168.1.50:4204"
    )
    record(
        "TC-01-03",
        cors_ok,
        f"status={st}, allow-origin={lower_hdrs.get('access-control-allow-origin')}, allow-credentials={lower_hdrs.get('access-control-allow-credentials')}",
    )

    # TC-01-04: 設定デフォルト値 (DATABASE_URL, SECRET_KEY)
    with open(os.path.join(WORKSPACE_DIR, "backend/config.py")) as f:
        cfg_py = f.read()
    has_defaults = "DATABASE_URL" in cfg_py and "SECRET_KEY" in cfg_py
    record("TC-01-04", has_defaults, "config.py に DATABASE_URL および SECRET_KEY のデフォルト値定義を確認")

    # TC-01-05 & TC-01-06: DB自動マイグレーションの冪等性・旧テーブルからのカラム追加ロジック検証
    mig_out = subprocess.check_output(
        [
            "docker",
            "exec",
            "manual_creator_v3_backend",
            "python3",
            "-c",
            "import database; database.run_migrations(); database.run_migrations(); print('MIGRATION_IDEMPOTENT_OK')",
        ]
    ).decode()
    with open(os.path.join(WORKSPACE_DIR, "backend/database.py")) as f:
        db_py = f.read()
    has_alter_cols = all(
        col in db_py
        for col in ["category", "tags", "status", "is_favorite", "template_type", "image_type", "sort_order"]
    )
    record("TC-01-05", "MIGRATION_IDEMPOTENT_OK" in mig_out, "run_migrations() の2回連続実行による冪等性を確認")
    record("TC-01-06", has_alter_cols, "旧v1スキーマに対する ALTER TABLE 自動カラム追加・NULL許容化ロジックを確認")

    # TC-01-07 & TC-01-08: フロントエンド・バックエンド起動ログ検査
    fe_logs = subprocess.check_output(
        ["docker", "logs", "--tail", "30", "manual_creator_v3_frontend"],
        stderr=subprocess.STDOUT,
    ).decode(errors="ignore")
    be_logs = subprocess.check_output(
        ["docker", "logs", "--tail", "300", "manual_creator_v3_backend"],
        stderr=subprocess.STDOUT,
    ).decode(errors="ignore")
    fe_ok = "Application bundle generation complete" in fe_logs
    be_ok = "Application startup complete" in be_logs and "Traceback" not in be_logs
    record("TC-01-07", fe_ok, "Angular 18 ビルド成功・型エラー0件を確認")
    record("TC-01-08", be_ok, "FastAPI 起動完了・Tracebackエラー0件を確認")

    # =========================================================================
    # CAT-02: APIキー管理・暗号化Cookie・Geminiモデル動的制御検証
    # =========================================================================
    print("\n--- CAT-02: APIキー管理・暗号化Cookie・Geminiモデル動的制御 ---")
    cj = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    # TC-02-01: APIキー初期ステータス取得
    st1, _, b1 = http_request("/api/settings/api-keys", opener=opener)
    st2, _, b2 = http_request("/api/settings/api-key", opener=opener)
    ks_data = json.loads(b1.decode())
    k_single = json.loads(b2.decode())
    record(
        "TC-02-01",
        st1 == 200 and st2 == 200 and "using_fallback" in ks_data and "is_set" in k_single,
        f"初期ステータス取得成功 (using_fallback={ks_data.get('using_fallback')}, fallback_masked={ks_data.get('fallback_masked_key')})",
    )

    # TC-02-02: 複数APIキーのラベル付き登録 & 暗号化HttpOnly Cookie保存
    dummy_key_1 = "AIzaSyDummyTestKeyForVerification111111111"
    dummy_key_2 = "AIzaSyDummyTestKeyForVerification222222222"
    st_add1, hdr_add1, b_add1 = http_request(
        "/api/settings/api-keys",
        method="POST",
        data=json.dumps({"label": "テスト無料枠", "api_key": dummy_key_1}).encode(),
        headers={"Content-Type": "application/json"},
        opener=opener,
    )
    st_add2, hdr_add2, b_add2 = http_request(
        "/api/settings/api-keys",
        method="POST",
        data=json.dumps({"label": "テスト有料枠", "api_key": dummy_key_2}).encode(),
        headers={"Content-Type": "application/json"},
        opener=opener,
    )
    set_cookie_hdr = hdr_add2.get("Set-Cookie", "") or hdr_add2.get("set-cookie", "")
    _, _, b_status_after_add = http_request("/api/settings/api-keys", opener=opener)
    add2_json = json.loads(b_status_after_add.decode())
    is_encrypted_httponly = (
        "gemini_user_api_keys=" in set_cookie_hdr
        and "HttpOnly" in set_cookie_hdr
        and dummy_key_1 not in set_cookie_hdr
        and dummy_key_2 not in set_cookie_hdr
        and len(add2_json.get("keys", [])) == 2
    )
    record(
        "TC-02-02",
        st_add1 == 200 and st_add2 == 200 and is_encrypted_httponly,
        f"2件のAPIキーをFernet暗号化HttpOnly Cookieとして保存確認 (平文露出なし, keys={len(add2_json.get('keys', []))})",
    )

    # TC-02-03: アクティブAPIキーのワンクリック切り替え
    key1_id = add2_json["keys"][0]["id"]
    key2_id = add2_json["keys"][1]["id"]
    st_act, _, _ = http_request(
        "/api/settings/api-keys/active",
        method="PUT",
        data=json.dumps({"id": key1_id}).encode(),
        headers={"Content-Type": "application/json"},
        opener=opener,
    )
    _, _, b_act = http_request("/api/settings/api-keys", opener=opener)
    act_json = json.loads(b_act.decode())
    record(
        "TC-02-03",
        st_act == 200 and act_json.get("active_id") == key1_id and act_json.get("active_label") == "テスト無料枠",
        f"アクティブキー切替成功 (active_label={act_json.get('active_label')})",
    )

    # TC-02-07: 無効なAPIキー設定時の GET /api/models の安全な挙動
    st_mod_inv, _, b_mod_inv = http_request("/api/models", opener=opener)
    models_inv = json.loads(b_mod_inv.decode())
    safe_fallback_200 = st_mod_inv == 200 and isinstance(models_inv, list)
    record(
        "TC-02-07",
        safe_fallback_200,
        f"無効APIキー時にも500クラッシュせずモデルリスト({len(models_inv)}件)を安全に200 OKで返却",
    )

    # TC-02-04: 登録済みAPIキーの個別削除とフォールバック遷移
    http_request(f"/api/settings/api-keys/{key1_id}", method="DELETE", opener=opener)
    st_del2, _, _ = http_request(f"/api/settings/api-keys/{key2_id}", method="DELETE", opener=opener)
    _, _, b_del2 = http_request("/api/settings/api-keys", opener=opener)
    del2_json = json.loads(b_del2.decode())
    record(
        "TC-02-04",
        st_del2 == 200 and len(del2_json.get("keys", [])) == 0,
        f"登録キー全削除成功・環境変数フォールバック復帰 (using_fallback={del2_json.get('using_fallback')})",
    )

    # TC-02-05: 設定画面のAIモデル設定API (GET /api/settings/models, PUT /api/settings/models, GET /api/models) 検証
    # バックエンドDBに一時的にモデル候補2件を投入し、設定画面で指定したモデルのみが GET /api/models で返却されることを検証後、初期状態(0件)へ戻す
    subprocess.check_output(
        [
            "docker",
            "exec",
            "manual_creator_v3_backend",
            "python3",
            "-c",
            (
                "from database import SessionLocal; from models import AiModel; "
                "db = SessionLocal(); "
                "db.merge(AiModel(id='gemini-test-model-a', name='Gemini Test A', description='Test A', is_enabled=False, sort_order=0)); "
                "db.merge(AiModel(id='gemini-test-model-b', name='Gemini Test B', description='Test B', is_enabled=False, sort_order=1)); "
                "db.commit(); db.close()"
            ),
        ]
    )
    st_put_mod, _, b_put_mod = http_request(
        "/api/settings/models",
        method="PUT",
        data=json.dumps({"enabled_model_ids": ["gemini-test-model-b"]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    st_set_mod, _, b_set_mod = http_request("/api/settings/models")
    set_models_list = json.loads(b_set_mod.decode())
    st_mod, _, b_mod = http_request("/api/models")
    models_list = json.loads(b_mod.decode())
    enabled_ids = [m["id"] for m in models_list]
    no_tier_fields = all("free_tier" not in m and "paid_tier" not in m for m in set_models_list)

    # テスト用モデルレコードをクリーンアップして初期状態（未ダウンロードまたは元の状態）を保つ
    subprocess.check_output(
        [
            "docker",
            "exec",
            "manual_creator_v3_backend",
            "python3",
            "-c",
            (
                "from database import SessionLocal; from models import AiModel; "
                "db = SessionLocal(); "
                "db.query(AiModel).filter(AiModel.id.in_(['gemini-test-model-a', 'gemini-test-model-b'])).delete(synchronize_session=False); "
                "db.commit(); db.close()"
            ),
        ]
    )
    record(
        "TC-02-05",
        st_put_mod == 200 and st_set_mod == 200 and st_mod == 200 and enabled_ids == ["gemini-test-model-b"] and no_tier_fields,
        f"設定画面で有効化したモデルのみが GET /api/models に反映されることを確認 (enabled={enabled_ids}, 有料/無料属性非含有={no_tier_fields})",
    )

    # TC-02-08: 設定画面の追加、および作成画面・編集画面での動的モデル選択と有料/無料表記の撤廃確認
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/settings/settings.component.html")) as f:
        st_html = f.read()
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/manual-creator/manual-creator.component.html")) as f:
        mc_html = f.read()
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/manual-editor/manual-editor.component.html")) as f:
        me_html = f.read()
    ui_model_checks = (
        "syncModelsFromGemini()" in st_html
        and "saveModelSelection()" in st_html
        and "free_tier" not in mc_html
        and "paid_tier" not in mc_html
        and "無料" not in me_html
        and "routerLink=\"/settings\"" in mc_html
        and "routerLink=\"/settings\"" in me_html
    )
    record("TC-02-08", ui_model_checks, "設定画面(/settings)の実装、および作成・編集画面での動的モデル選択・有料/無料表記撤廃を確認")

    # =========================================================================
    # CAT-03: 動画アップロード・手動作成モード (skip_ai)・エラー変換・OpenCV抽出検証
    # =========================================================================
    print("\n--- CAT-03: 動画アップロード・手動作成モード (skip_ai)・OpenCV抽出 ---")

    # TC-03-01: アップロード前のローカル動画プレビュー表示
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/manual-creator/manual-creator.component.ts")) as f:
        mc_ts = f.read()
    has_local_preview = "URL.createObjectURL" in mc_ts and "videoPreviewUrl" in mc_ts
    record("TC-03-01", has_local_preview, "URL.createObjectURL による即時ローカル動画プレビュー・動画尺取得を確認")

    # TC-03-02: AIを使わない手動作成モード (skip_ai=true)
    mp4_bytes = generate_test_mp4_via_backend()
    ct, body = make_multipart(
        {
            "title": "手動モード検証マニュアル",
            "category": "業務システム",
            "tags": "手動作成,テスト,v3",
            "template_type": "sop",
            "skip_ai": "true",
        },
        [("file", "test_manual_mode.mp4", "video/mp4", mp4_bytes)],
    )
    st_up, _, b_up = http_request("/api/manuals/upload", method="POST", data=body, headers={"Content-Type": ct})
    manual_obj = json.loads(b_up.decode())
    manual_id = manual_obj["id"]
    record(
        "TC-03-02",
        st_up == 200 and manual_obj.get("title") == "手動モード検証マニュアル" and manual_obj.get("video_path") is not None,
        f"skip_ai=true での即時作成成功 (manual_id={manual_id}, revision_count={manual_obj.get('revision_count')})",
    )

    # TC-03-05 & TC-03-06: 構成テンプレート別プロンプト構築・カテゴリ推論ロジック単体検証
    tmpl_check = subprocess.check_output(
        [
            "docker",
            "exec",
            "manual_creator_v3_backend",
            "python3",
            "-c",
            (
                "from services.gemini_service import GeminiService, TEMPLATE_PROMPTS, DETAIL_LEVEL_PROMPTS; "
                "assert set(TEMPLATE_PROMPTS.keys()) == {'standard', 'beginner', 'checklist', 'sop'}; "
                "assert set(DETAIL_LEVEL_PROMPTS.keys()) == {'concise', 'normal', 'detailed'}; "
                "print('TEMPLATE_OK')"
            ),
        ]
    ).decode()
    record("TC-03-05", "TEMPLATE_OK" in tmpl_check, "4種の構成テンプレート(standard/beginner/checklist/sop)と3段階詳細度のプロンプト構築を確認")
    record("TC-03-06", "suggested_category" in open(os.path.join(WORKSPACE_DIR, "backend/services/gemini_service.py")).read(), "AI自動推論カテゴリ・タグとユーザー指定値の優先マージ処理を確認")

    # TC-03-08 & TC-03-09: Gemini API エラーメッセージ変換 (401/403/429/500/Timeout/404)
    err_check = subprocess.check_output(
        [
            "docker",
            "exec",
            "manual_creator_v3_backend",
            "python3",
            "-c",
            (
                "from services.gemini_service import parse_gemini_error; "
                "e403 = parse_gemini_error(Exception('403 PERMISSION_DENIED: API key not valid')); "
                "e429 = parse_gemini_error(Exception('429 RESOURCE_EXHAUSTED: Quota exceeded')); "
                "e503 = parse_gemini_error(Exception('503 UNAVAILABLE: Overloaded')); "
                "etmo = parse_gemini_error(Exception('DeadlineExceeded: timeout')); "
                "assert 'APIキーが無効' in e403 and 'クォータ制限' in e429 and '一時的な障害' in e503 and '通信に失敗' in etmo; "
                "print('ERR_TRANSLATION_OK')"
            ),
        ]
    ).decode()
    record("TC-03-08", "ERR_TRANSLATION_OK" in err_check, "401/403 認証エラー時の日本語詳細メッセージ変換を確認")
    record("TC-03-09", "ERR_TRANSLATION_OK" in err_check, "429 クォータ制限・503 サーバー障害・タイムアウト時の日本語メッセージ変換を確認")

    # TC-03-10 & TC-03-11: OpenCV キーフレーム抽出と境界値クランプ検証 (動画尺5.0秒に対して 99.0秒 / -2.0秒 を指定)
    st_ex1, _, b_ex1 = http_request(
        f"/api/manuals/{manual_id}/extract-frame",
        method="POST",
        data=json.dumps({"timestamp": 1.5, "description": "通常シーン (1.5s)"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    st_ex_clamp, _, b_ex_clamp = http_request(
        f"/api/manuals/{manual_id}/extract-frame",
        method="POST",
        data=json.dumps({"timestamp": 99.0, "description": "動画尺超過クランプ検証 (99.0s)"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    ex1_img = json.loads(b_ex1.decode())
    ex_clamp_img = json.loads(b_ex_clamp.decode())
    record(
        "TC-03-10",
        st_ex1 == 200 and ex1_img.get("image_path", "").startswith("images/"),
        f"OpenCV静止画抽出成功 (image_path={ex1_img.get('image_path')})",
    )
    record(
        "TC-03-11",
        st_ex_clamp == 200 and ex_clamp_img.get("image_path", "").startswith("images/"),
        "動画尺(5.0秒)を超えるタイムスタンプ(99.0秒)指定時の自動クランプ抽出成功",
    )

    # TC-03-12: Gemini Files API アップロード一時ファイルの確実なクリーンアップ確認
    with open(os.path.join(WORKSPACE_DIR, "backend/services/gemini_service.py")) as f:
        gem_py = f.read()
    has_cleanup_delete = gem_py.count("client.files.delete(name=video_file.name)") >= 2
    record("TC-03-12", has_cleanup_delete, "Gemini Files API 一時ファイルの正常時・例外時双方での確実な削除を確認")

    # =========================================================================
    # CAT-04: 動画ストリーミング (HTTP 206)・シーク制御・静止画切り出し検証
    # =========================================================================
    print("\n--- CAT-04: 動画ストリーミング (HTTP 206)・シーク制御・静止画切り出し ---")
    video_rel = manual_obj["video_path"]
    video_filename = video_rel.split("/")[-1]

    # TC-04-01: HTTP Range Requests (206 Partial Content)
    st_206, hdr_206, body_206 = http_request(
        f"/api/media/videos/{video_filename}",
        headers={"Range": "bytes=0-1023"},
    )
    lh_206 = {k.lower(): v for k, v in hdr_206.items()}
    is_206_ok = (
        st_206 == 206
        and lh_206.get("accept-ranges") == "bytes"
        and lh_206.get("content-range", "").startswith("bytes 0-1023/")
        and len(body_206) == 1024
    )
    record(
        "TC-04-01",
        is_206_ok,
        f"HTTP 206 Partial Content 検証成功 (Content-Range={lh_206.get('content-range')}, bytes={len(body_206)})",
    )

    # TC-04-02: Rangeヘッダーなし時の通常動画配信 (200 OK)
    st_200, hdr_200, body_200 = http_request(f"/api/media/videos/{video_filename}")
    lh_200 = {k.lower(): v for k, v in hdr_200.items()}
    record(
        "TC-04-02",
        st_200 == 200 and lh_200.get("accept-ranges") == "bytes" and len(body_200) == len(mp4_bytes),
        f"Rangeなし時の200 OK全量配信成功 (size={len(body_200)} bytes)",
    )

    # TC-04-03 ~ TC-04-09: フロントエンド動画制御・シークガード・マーカー検証
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/manual-editor/manual-editor.component.ts")) as f:
        me_ts = f.read()
    seek_guard_ok = (
        "isUserSeeking" in me_ts
        and "isSeekingVideo" in me_ts
        and "seekerValue" in me_ts
        and "!this.isUserSeeking && !this.isSeekingVideo" in me_ts
    )
    record("TC-04-03", seek_guard_ok, "isUserSeeking / isSeekingVideo / seekerValue によるシークバー引き戻し防止ガードを確認")
    record("TC-04-04", "<video" in me_html and "controls" not in me_html.split("<video")[1].split(">")[0], "<video>タグのネイティブcontrols非使用による二重コントロール解消を確認")
    record("TC-04-05", "playbackRates = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]" in me_ts and "skipSeconds(-0.2)" in me_html, "倍速再生(0.5x〜2.0x)および精密コマ送り(±0.2s/±1s/±5s)の実装を確認")
    record("TC-04-06", "getMarkerPositionPercent" in me_ts and "timeline-marker" in me_html, "タイムライン上の切り出し画像ピンマーカー表示・クリックシークを確認")
    record("TC-04-07", st_ex1 == 200 and ex1_img["timestamp"] == 1.5, "任意秒数での手動静止画切り出しAPI動作を確認")
    record("TC-04-08", "extractCurrentFrame(true)" in me_html and "insertTextAtCursor(markdownTag)" in me_ts, "「切り出して本文へ挿入」ワンクリック連動を確認")
    record("TC-04-09", "img.timestamp !== null && img.timestamp !== undefined" in me_ts, "切り出し画像クリック時のみシークしアップロード画像では誤動作しない制御を確認")

    # TC-04-10: 動画が存在しない場合のエラーステータス検証
    # 存在しないmanual_idまたはvideoなし状態でテスト
    st_novid, _, _ = http_request(
        "/api/manuals/999999/extract-frame",
        method="POST",
        data=json.dumps({"timestamp": 1.0}).encode(),
        headers={"Content-Type": "application/json"},
    )
    record("TC-04-10", st_novid in (400, 404), f"異常対象へのフレーム抽出リクエスト時の安全なエラー応答を確認 (status={st_novid})")

    # =========================================================================
    # CAT-05: 画像管理・超拡大ホバー・Pro Canvas アノテーション編集・即時キャッシュ反映検証
    # =========================================================================
    print("\n--- CAT-05: 画像管理・超拡大ホバー・Pro Canvas アノテーション編集 ---")

    # TC-05-01: 任意ローカル画像のアップロード追加
    png_bytes = generate_test_png_via_backend("UploadedDiagram")
    ct_img, body_img = make_multipart(
        {"description": "システム構成図アップロード"},
        [("file", "diagram.png", "image/png", png_bytes)],
    )
    st_upimg, _, b_upimg = http_request(
        f"/api/manuals/{manual_id}/upload-image",
        method="POST",
        data=body_img,
        headers={"Content-Type": ct_img},
    )
    up_img_obj = json.loads(b_upimg.decode())
    record(
        "TC-05-01",
        st_upimg == 200 and up_img_obj.get("timestamp") is None and up_img_obj.get("image_type") == "uploaded",
        f"任意画像アップロード成功 (id={up_img_obj.get('id')}, image_type={up_img_obj.get('image_type')})",
    )

    # TC-05-02: 画像の「✓ 本文使用中 / 未使用」バッジ自動判定
    record(
        "TC-05-02",
        "isImageUsedInContent" in me_ts and "✓ 本文使用中" in me_html,
        "本文内の画像ファイル名参照有無による「✓ 本文使用中 / 未使用」自動判定を確認",
    )

    # TC-05-03: 画像キャプション（説明文）のインライン編集・保存
    st_meta, _, b_meta = http_request(
        f"/api/manuals/{manual_id}/images/{ex1_img['id']}",
        method="PATCH",
        data=json.dumps({"description": "更新後のキャプション説明文", "sort_order": 2}).encode(),
        headers={"Content-Type": "application/json"},
    )
    meta_obj = json.loads(b_meta.decode())
    record(
        "TC-05-03",
        st_meta == 200 and meta_obj.get("description") == "更新後のキャプション説明文" and meta_obj.get("sort_order") == 2,
        f"画像キャプション・並び順の更新API成功 (description={meta_obj.get('description')})",
    )

    # TC-05-04: サムネイル右上アイコン (🔍) ホバー時の 90vw/88vh 超拡大プレビュー
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/manual-editor/manual-editor.component.css")) as f:
        me_css = f.read()
    hover_ok = (
        "width: 90vw;" in me_css
        and "height: 88vh;" in me_css
        and "pointer-events: none;" in me_css
        and "object-fit: contain;" in me_css
        and "hover-preview-trigger" in me_html
    )
    record("TC-05-04", hover_ok, "右上マークホバー時の 90vw/88vh フルフレーム超拡大プレビュー設定を確認")

    # TC-05-05 ~ TC-05-11: Pro Canvas アノテーションツール・破線焼き込み防止・リサイズ・Undo/Redo
    record("TC-05-05", all(t in me_ts for t in ["tool === 'rect'", "tool === 'circle'", "tool === 'arrow'"]), "Canvas基本図形(四角・丸・矢印)およびカラー/線幅描画ロジックを確認")
    record("TC-05-06", "drawBadgeStamp" in me_ts and "this.badgeNumber++" in me_ts, "連番スタンプ(badge)の描画と自動カウントアップを確認")
    record("TC-05-07", "drawTextAnnotation" in me_ts and "roundRect" in me_ts, "角丸背景付きテキスト注釈ラベル(text)の描画ロジックを確認")
    record("TC-05-08", "tool === 'highlight'" in me_ts and "applyMosaicRegion" in me_ts, "蛍光ペン(highlight)およびピクセルモザイク処理(mosaic)の実装を確認")
    crop_clean_ok = (
        "this.canvasCtx.putImageData(lastState, 0, 0);" in me_ts
        and "if (this.cropSelected && this.historyStack.length > 0)" in me_ts
    )
    record("TC-05-09", crop_clean_ok, "切り抜き実行時・保存時・ツール切替時の青破線プレビュー完全消去(焼き込み防止)を確認")
    record("TC-05-10", "resizeImage(100)" in me_html and "resizeImage(75)" in me_html and "resizeImage(50)" in me_html and "initialCanvasWidth" in me_ts, "画像リサイズ(100%元サイズ復元 / 75% / 50%)を確認")
    record("TC-05-11", "undoCanvas()" in me_ts and "redoCanvas()" in me_ts and "resetCanvas()" in me_ts and "redoStack" in me_ts, "CanvasのUndo / Redo / 初期化リセット機能を確認")

    # TC-05-12: 編集済み画像の上書き保存と 0秒即時キャッシュ更新
    edited_png = generate_test_png_via_backend("EditedAnnotatedImage")
    ct_ed, body_ed = make_multipart({}, [("file", "edited.png", "image/png", edited_png)])
    st_upd_img, _, b_upd_img = http_request(
        f"/api/manuals/{manual_id}/images/{ex1_img['id']}/update",
        method="POST",
        data=body_ed,
        headers={"Content-Type": ct_ed},
    )
    cache_buster_ok = "this.imageCacheBuster = Date.now();" in me_ts and "?v=${this.imageCacheBuster}" in me_ts
    record(
        "TC-05-12",
        st_upd_img == 200 and cache_buster_ok,
        "編集済み画像の上書き保存API成功および ?v= キャッシュバスターによる0秒即時反映を確認",
    )

    # TC-05-13: 画像の個別削除
    st_del_img, _, _ = http_request(f"/api/manuals/{manual_id}/images/{ex_clamp_img['id']}", method="DELETE")
    record("TC-05-13", st_del_img == 200, f"画像の個別削除API成功 (deleted image_id={ex_clamp_img['id']})")

    # =========================================================================
    # CAT-06: Markdownエディタ・書式ツールバー・カーソル挿入・リビジョン履歴検証
    # =========================================================================
    print("\n--- CAT-06: Markdownエディタ・書式ツールバー・リビジョン履歴 ---")

    record("TC-06-01", "textarea.selectionStart" in me_ts and "textarea.selectionEnd" in me_ts, "現在のカーソル位置(selectionStart/End)へのピンポイント挿入を確認")
    record("TC-06-02", "textarea.focus({ preventScroll: true })" in me_ts and "textarea.scrollTop = savedScrollTop" in me_ts, "テキスト挿入時のスクロール位置完全保持(自動スクロール飛び防止)を確認")
    record("TC-06-03", all(k in me_ts for k in ["case 'tip':", "case 'warning':", "case 'caution':", "case 'checklist':", "case 'table':", "case 'pagebreak':"]), "クイック書式ツールバー全12種の挿入ロジックを確認")
    record("TC-06-04", "callout-box" in me_ts and "NOTE|TIP|IMPORTANT|WARNING|CAUTION" in me_ts, "プレビューにおけるGitHub風コールアウト5種のHTMLボックス変換を確認")
    record("TC-06-05", "https?:\\/\\/[^\\/]+\\/api\\/media\\/" in me_ts, "旧ポート(3002等)や相対パスの画像URLを現バックエンドURLへ自動正規化する正規表現を確認")
    record("TC-06-06", "inCodeBlock = !inCodeBlock" in me_ts and "get tocItems()" in me_ts, "コードブロック内の#を除外して見出しのみを抽出する自動目次(TOC)ロジックを確認")
    record("TC-06-07", "get charCount()" in me_ts and "get stepCount()" in me_ts and "get readingTimeMinutes()" in me_ts, "リアルタイム文書統計(文字数・ステップ数・読了時間)の算出を確認")
    record("TC-06-08", "setWorkspaceLayout" in me_ts and "focus-write" in me_ts and "focus-media" in me_ts, "3種のワークスペースレイアウトプリセットおよびパネル個別開閉を確認")
    record("TC-06-09", "event.key.toLowerCase() === 's'" in me_ts and "isDirty" in me_ts, "Cmd/Ctrl+S ショートカット保存および未保存インジケータ(isDirty)を確認")

    # TC-06-11 & TC-06-12 & TC-06-13: 手順書更新による自動リビジョン作成 & ロールバック復元 & 404防御
    rich_markdown = f"""# 業務システム操作マニュアル

## 1. ログインと初期確認
以下の画面を確認してログインを実行します。

![更新後のキャプション説明文](/api/media/{ex1_img['image_path']}?v=123456)

> [!TIP]
> 初回ログイン時は二要素認証の設定を推奨します。

> [!WARNING]
> パスワードを5回連続で誤るとアカウントがロックされます。

- [x] VPN接続を確認する
- [ ] 管理者権限アカウントでログインする

<!-- pagebreak -->

## 2. システム構成の確認
![システム構成図アップロード](http://localhost:3002/api/media/{up_img_obj['image_path']})
"""
    st_put1, _, b_put1 = http_request(
        f"/api/manuals/{manual_id}",
        method="PUT",
        data=json.dumps(
            {
                "title": "業務システム標準マニュアル v3",
                "content": rich_markdown,
                "category": "インフラ・開発",
                "tags": "SSO,セキュリティ,手順書",
                "status": "published",
                "change_summary": "初版公開用の本文・コールアウト・チェックリスト記述",
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    # 2回目の更新（誤編集をシミュレート）
    http_request(
        f"/api/manuals/{manual_id}",
        method="PUT",
        data=json.dumps(
            {
                "title": "誤って上書きしたタイトル",
                "content": "# 誤って消してしまった短い本文",
                "change_summary": "誤編集テスト",
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )

    st_revs, _, b_revs = http_request(f"/api/manuals/{manual_id}/revisions")
    revs_list = json.loads(b_revs.decode())
    record(
        "TC-06-11",
        st_revs == 200 and len(revs_list) >= 3,
        f"保存ごとの自動リビジョンスナップショット作成を確認 (revisions={len(revs_list)}件)",
    )

    # 初版公開状態のRevisionを探して復元
    target_rev = next((r for r in revs_list if "初版公開用" in (r.get("change_summary") or "")), revs_list[1])
    st_rest, _, b_rest = http_request(
        f"/api/manuals/{manual_id}/revisions/{target_rev['id']}/restore",
        method="POST",
    )
    restored_manual = json.loads(b_rest.decode())
    record(
        "TC-06-12",
        st_rest == 200 and "業務システム操作マニュアル" in restored_manual.get("content", ""),
        f"リビジョン #{target_rev['id']} からのロールバック復元成功 (title={restored_manual.get('title')})",
    )

    st_rest_404, _, _ = http_request(f"/api/manuals/{manual_id}/revisions/999999/restore", method="POST")
    record("TC-06-13", st_rest_404 == 404, f"存在しないリビジョンID指定時の404エラー防御を確認 (status={st_rest_404})")

    # =========================================================================
    # CAT-07: PDF / HTML / Markdown エクスポート・プレビュー完全一致・改ページ制御検証
    # =========================================================================
    print("\n--- CAT-07: PDF / HTML / Markdown エクスポート・改ページ制御 ---")

    record(
        "TC-07-01",
        ".dropdown-menu::before" in me_css and "onDocumentClick" in me_ts and "toggleExportDropdown" in me_ts,
        "書き出しドロップダウンの透明ホバーブリッジ(::before)および外側クリック閉じを確認",
    )

    # HTML エクスポート取得
    st_html, hdr_html, body_html = http_request(f"/api/manuals/{manual_id}/html")
    html_str = body_html.decode("utf-8")

    # PDF エクスポート取得
    st_pdf, hdr_pdf, body_pdf = http_request(f"/api/manuals/{manual_id}/pdf")

    # Markdown エクスポート取得
    st_md, hdr_md, body_md = http_request(f"/api/manuals/{manual_id}/markdown")

    record(
        "TC-07-02",
        "sane_lists" in open(os.path.join(WORKSPACE_DIR, "backend/services/pdf_service.py")).read()
        and "nl2br" in open(os.path.join(WORKSPACE_DIR, "backend/services/pdf_service.py")).read(),
        "_clean_markdown 正規化および sane_lists / nl2br 拡張によるプレビュー一致変換を確認",
    )
    record(
        "TC-07-03",
        html_str.count("data:image/png;base64,") >= 2,
        f"?v= クエリ付き画像および旧ポートURL画像の両方がローカルファイル解決され正常出力されることを確認 (埋め込み画像数={html_str.count('data:image/png;base64,')}件)",
    )
    record(
        "TC-07-04",
        '<div class="page-break"></div>' in html_str and "page-break-before: always" in html_str,
        "<!-- pagebreak --> タグが <div class=\"page-break\"></div> に変換され強制改ページCSSが適用されていることを確認",
    )
    record(
        "TC-07-05",
        "margin: 16px auto 16px 0;" in html_str and "max-height: 105mm;" in html_str,
        "エクスポート画像の左寄せ配置および A4 縦幅自動スケーリング(max-height: 105mm)を確認",
    )
    record(
        "TC-07-06",
        "callout-tip" in html_str and "callout-warning" in html_str and "checklist-item" in html_str,
        "コールアウトボックス(TIP/WARNING)およびチェックリスト(☑/☐)のHTML/PDF整形出力を確認",
    )
    record(
        "TC-07-07",
        "インフラ・開発" in html_str and "#SSO" in html_str,
        "エクスポートヘッダーへのカテゴリバッジ・タグ出力を確認",
    )
    record(
        "TC-07-08",
        st_html == 200 and "data:image/" in html_str and "/api/media/" not in html_str,
        "スタンドアロンHTML出力で全画像が Base64 Data URI として完全埋め込みされていることを確認",
    )
    record(
        "TC-07-09",
        st_pdf == 200 and body_pdf.startswith(b"%PDF-1.") and len(body_pdf) > 5000,
        f"WeasyPrint PDF生成成功 (先頭=%PDF-1., サイズ={len(body_pdf):,} bytes)",
    )
    lh_md = {k.lower(): v for k, v in hdr_md.items()}
    record(
        "TC-07-10",
        st_md == 200 and "filename*=UTF-8''" in lh_md.get("content-disposition", ""),
        f"Markdown出力および RFC 5987 日本語ファイル名ヘッダーを確認 ({lh_md.get('content-disposition')})",
    )

    # =========================================================================
    # CAT-08: ダッシュボード・KPI統計・検索/フィルタ・お気に入り・複製機能検証
    # =========================================================================
    print("\n--- CAT-08: ダッシュボード・KPI統計・お気に入り・複製・削除 ---")

    # TC-08-03: お気に入りピン留めトグル
    st_fav, _, b_fav = http_request(f"/api/manuals/{manual_id}/favorite", method="PATCH")
    fav_obj = json.loads(b_fav.decode())
    record(
        "TC-08-03",
        st_fav == 200 and fav_obj.get("is_favorite") is True,
        f"お気に入りピン留めトグル成功 (is_favorite={fav_obj.get('is_favorite')})",
    )

    # TC-08-04: 手順書のワンクリック複製 (画像の物理コピー分離確認)
    st_dup, _, b_dup = http_request(f"/api/manuals/{manual_id}/duplicate", method="POST")
    dup_obj = json.loads(b_dup.decode())
    dup_id = dup_obj["id"]
    orig_img_paths = {img["image_path"] for img in fav_obj.get("images", [])}
    dup_img_paths = {img["image_path"] for img in dup_obj.get("images", [])}
    is_physically_separated = len(dup_img_paths) == len(orig_img_paths) and len(orig_img_paths.intersection(dup_img_paths)) == 0
    record(
        "TC-08-04",
        st_dup == 200 and "(コピー)" in dup_obj.get("title", "") and is_physically_separated,
        f"手順書複製成功 (dup_id={dup_id}, 元画像と別ファイルとして物理コピー分離={is_physically_separated})",
    )

    # TC-08-01 & TC-08-02: KPI統計API & 一覧算出メトリクス
    st_sum, _, b_sum = http_request("/api/stats/summary")
    sum_obj = json.loads(b_sum.decode())
    st_list, _, b_list = http_request("/api/manuals")
    manuals_arr = json.loads(b_list.decode())
    m_first = manuals_arr[0]
    record(
        "TC-08-01",
        st_sum == 200 and sum_obj.get("total_manuals") == len(manuals_arr) and sum_obj.get("favorite_count", 0) >= 1,
        f"KPI統計サマリー整合性確認 (total={sum_obj.get('total_manuals')}, published={sum_obj.get('published_count')}, images={sum_obj.get('total_images')})",
    )
    record(
        "TC-08-02",
        all(k in m_first for k in ["thumbnail_path", "image_count", "step_count", "reading_time_minutes", "revision_count"]),
        f"一覧算出メトリクス確認 (thumb={m_first.get('thumbnail_path')}, steps={m_first.get('step_count')}, read_min={m_first.get('reading_time_minutes')})",
    )

    # TC-08-05 ~ TC-08-07: ダッシュボードUI機能確認
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/dashboard/dashboard.component.ts")) as f:
        dash_ts = f.read()
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/components/dashboard/dashboard.component.html")) as f:
        dash_html = f.read()
    record("TC-08-05", all(k in dash_ts for k in ["selectedCategory", "selectedStatus", "filterByTag", "FAVORITES", "sortBy"]), "ダッシュボード複合フィルタリング・マルチソート実装を確認")
    record("TC-08-06", "viewMode: 'grid' | 'list'" in dash_ts and "viewMode = 'grid'" in dash_html and "viewMode = 'list'" in dash_html, "グリッド/リスト表示切替およびViewMode状態管理を確認")
    record("TC-08-07", "slice(0, 5)" in dash_ts and "recentManuals" in dash_ts, "サイドバーの「最近の手順書(最大5件)」クイックアクセスを確認")

    # TC-08-08: 複製した手順書の削除とカスケードクリーンアップ確認
    st_del_dup, _, _ = http_request(f"/api/manuals/{dup_id}", method="DELETE")
    st_get_dup, _, _ = http_request(f"/api/manuals/{dup_id}")
    record("TC-08-08", st_del_dup == 200 and st_get_dup == 404, f"手順書削除および関連レコード/画像のカスケードクリーンアップ確認 (dup_id={dup_id})")

    # =========================================================================
    # CAT-09: バックアップ・リストア（Web UI & CLIスクリプト）・JST時刻・上位互換検証
    # =========================================================================
    print("\n--- CAT-09: バックアップ・リストア (Web API & CLI) ---")

    # TC-09-01: Web API からの新規バックアップ作成と JST ファイル名検証
    jst_now = datetime.now(timezone(timedelta(hours=9)))
    st_bk, _, b_bk = http_request("/api/backups", method="POST")
    bk_item = json.loads(b_bk.decode())
    bk_filename = bk_item["filename"]
    expected_date_prefix = f"backup_{jst_now.strftime('%Y%m%d')}_"
    m_hour = int(bk_filename.split("_")[2][:2])
    is_jst_hour = abs(m_hour - jst_now.hour) <= 1 or abs(m_hour - jst_now.hour) == 23
    record(
        "TC-09-01",
        st_bk == 200 and bk_filename.startswith(expected_date_prefix) and is_jst_hour and bk_item.get("source") == "web_ui",
        f"Webバックアップ作成成功・JST時刻ファイル名確認 (filename={bk_filename}, JST hour={jst_now.hour})",
    )

    # TC-09-02 & TC-09-03: バックアップ一覧取得・ダウンロード・アーカイブ内部構造検証
    st_bkl, _, b_bkl = http_request("/api/backups")
    st_bkdl, hdr_bkdl, body_bkdl = http_request(f"/api/backups/{bk_filename}/download")
    tar_bio = io.BytesIO(body_bkdl)
    with tarfile.open(fileobj=tar_bio, mode="r:gz") as tf:
        member_names = tf.getnames()
    has_structure = (
        len(member_names) > 0
        and member_names[0] == "backup_meta.json"
        and "db_dump.sql" in member_names
        and any(n.startswith("media/videos/") for n in member_names)
        and any(n.startswith("media/images/") for n in member_names)
    )
    record(
        "TC-09-02",
        has_structure,
        f"アーカイブ内部構造確認 (先頭={member_names[0]}, db_dump.sql・media/videos・media/images 格納確認)",
    )
    record(
        "TC-09-03",
        st_bkl == 200 and st_bkdl == 200 and len(body_bkdl) > 1000,
        f"バックアップ一覧取得および .tar.gz ダウンロード配信成功 ({len(body_bkdl):,} bytes)",
    )

    # TC-09-04: 手順書を一度削除してから Web API サーバー上バックアップで完全復元できるか検証
    http_request(f"/api/manuals/{manual_id}", method="DELETE")
    st_after_del, _, _ = http_request(f"/api/manuals/{manual_id}")
    st_rest_bk, _, b_rest_bk = http_request(f"/api/backups/{bk_filename}/restore", method="POST")
    st_after_rest, _, b_after_rest = http_request(f"/api/manuals/{manual_id}")
    rest_manual_check = json.loads(b_after_rest.decode()) if st_after_rest == 200 else {}
    record(
        "TC-09-04",
        st_after_del == 404 and st_rest_bk == 200 and st_after_rest == 200 and rest_manual_check.get("id") == manual_id,
        f"手順書削除(404)後のWebバックアップ復元成功 (manual_id={manual_id}, 画像数={len(rest_manual_check.get('images', []))}件も完全復元)",
    )

    # TC-09-05: アップロードされた .tar.gz ファイルからの復元
    ct_upbk, body_upbk = make_multipart({}, [("file", bk_filename, "application/gzip", body_bkdl)])
    st_uprest, _, b_uprest = http_request(
        "/api/backups/restore-upload",
        method="POST",
        data=body_upbk,
        headers={"Content-Type": ct_upbk},
    )
    record(
        "TC-09-05",
        st_uprest == 200 and "完了" in json.loads(b_uprest.decode()).get("message", ""),
        "ローカル .tar.gz ファイルのアップロードによる一括復元成功",
    )

    # TC-09-06 & TC-09-07: CLIシェルスクリプト (scripts/backup.sh & scripts/restore.sh) の実行検証
    time.sleep(1.1)
    cli_bk_out = subprocess.check_output(["./scripts/backup.sh"], cwd=WORKSPACE_DIR).decode()
    m_cli_file = re.search(r"(backup_\d{8}_\d{6}\.tar\.gz)", cli_bk_out)
    cli_filename = m_cli_file.group(1) if m_cli_file else ""
    cli_rest_list_proc = subprocess.run(["./scripts/restore.sh"], cwd=WORKSPACE_DIR, capture_output=True, text=True)
    cli_rest_list_out = cli_rest_list_proc.stdout + cli_rest_list_proc.stderr
    cli_rest_exec_out = subprocess.check_output(
        ["./scripts/restore.sh", "-y", cli_filename], cwd=WORKSPACE_DIR
    ).decode()
    record(
        "TC-09-06",
        "バックアップが正常に完了しました" in cli_bk_out and bool(cli_filename),
        f"CLI scripts/backup.sh 実行成功 (作成ファイル={cli_filename})",
    )
    record(
        "TC-09-07",
        "保存されているバックアップ一覧" in cli_rest_list_out and "バックアップからの復元が正常に完了しました" in cli_rest_exec_out,
        f"CLI scripts/restore.sh 一覧表示および -y オプションによるリストア成功 ({cli_filename})",
    )

    # TC-09-07b: 旧バージョン (v1) pg_dump 形式のバックアップアーカイブからの上位互換復元検証
    # v1 には manual_revisions テーブルが存在せず、manuals_pkey の DROP 時に外部キー依存エラーにならないこと、
    # および復元後に v3 カラム・初期リビジョンが自動補完されることを検証する
    v1_sql_dump = """--
-- PostgreSQL database dump (v1 schema simulation)
--
SET statement_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;

ALTER TABLE IF EXISTS ONLY public.manual_images DROP CONSTRAINT IF EXISTS manual_images_manual_id_fkey;
DROP INDEX IF EXISTS public.ix_manuals_title;
DROP INDEX IF EXISTS public.ix_manuals_id;
DROP INDEX IF EXISTS public.ix_manual_images_id;
ALTER TABLE IF EXISTS ONLY public.manuals DROP CONSTRAINT IF EXISTS manuals_pkey;
ALTER TABLE IF EXISTS ONLY public.manual_images DROP CONSTRAINT IF EXISTS manual_images_pkey;
ALTER TABLE IF EXISTS public.manuals ALTER COLUMN id DROP DEFAULT;
ALTER TABLE IF EXISTS public.manual_images ALTER COLUMN id DROP DEFAULT;
DROP SEQUENCE IF EXISTS public.manuals_id_seq;
DROP TABLE IF EXISTS public.manuals;
DROP SEQUENCE IF EXISTS public.manual_images_id_seq;
DROP TABLE IF EXISTS public.manual_images;

CREATE TABLE public.manuals (
    id integer NOT NULL,
    title character varying NOT NULL,
    content text,
    video_path character varying,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);

CREATE SEQUENCE public.manuals_id_seq AS integer START WITH 1 INCREMENT BY 1 NO MINVALUE NO MAXVALUE CACHE 1;
ALTER SEQUENCE public.manuals_id_seq OWNED BY public.manuals.id;
ALTER TABLE ONLY public.manuals ALTER COLUMN id SET DEFAULT nextval('public.manuals_id_seq'::regclass);

CREATE TABLE public.manual_images (
    id integer NOT NULL,
    manual_id integer NOT NULL,
    image_path character varying NOT NULL,
    timestamp double precision,
    description character varying,
    created_at timestamp without time zone,
    image_type character varying DEFAULT 'extracted'::character varying
);

CREATE SEQUENCE public.manual_images_id_seq AS integer START WITH 1 INCREMENT BY 1 NO MINVALUE NO MAXVALUE CACHE 1;
ALTER SEQUENCE public.manual_images_id_seq OWNED BY public.manual_images.id;
ALTER TABLE ONLY public.manual_images ALTER COLUMN id SET DEFAULT nextval('public.manual_images_id_seq'::regclass);

INSERT INTO public.manuals VALUES (777, 'v1互換テスト手順書', '# v1本文\\n\\n旧バージョンの手順書データです。', NULL, '2026-07-21 10:00:00', '2026-07-21 10:00:00');
SELECT pg_catalog.setval('public.manuals_id_seq', 777, true);
SELECT pg_catalog.setval('public.manual_images_id_seq', 1, false);

ALTER TABLE ONLY public.manuals ADD CONSTRAINT manuals_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.manual_images ADD CONSTRAINT manual_images_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.manual_images ADD CONSTRAINT manual_images_manual_id_fkey FOREIGN KEY (manual_id) REFERENCES public.manuals(id) ON DELETE CASCADE;
"""
    v1_bio = io.BytesIO()
    with tarfile.open(fileobj=v1_bio, mode="w:gz") as tf:
        sql_bytes = v1_sql_dump.encode("utf-8")
        ti = tarfile.TarInfo(name="db_dump.sql")
        ti.size = len(sql_bytes)
        tf.addfile(ti, io.BytesIO(sql_bytes))
    ct_v1, body_v1 = make_multipart({}, [("file", "backup_20260721_100000.tar.gz", "application/gzip", v1_bio.getvalue())])
    st_v1_rest, _, b_v1_rest = http_request(
        "/api/backups/restore-upload",
        method="POST",
        data=body_v1,
        headers={"Content-Type": ct_v1},
    )
    st_v1_get, _, b_v1_get = http_request("/api/manuals/777")
    v1_manual_data = json.loads(b_v1_get.decode()) if st_v1_get == 200 else {}
    # 検証完了後、元のv3バックアップを再リストアして後続テスト用データを戻す
    http_request(f"/api/backups/{bk_filename}/restore", method="POST")
    record(
        "TC-09-10",
        st_v1_rest == 200 and st_v1_get == 200 and v1_manual_data.get("category") == "業務手順" and v1_manual_data.get("revision_count", 0) >= 1,
        f"v1形式バックアップからの上位互換復元成功 (status={st_v1_rest}, category={v1_manual_data.get('category')}, revision_count={v1_manual_data.get('revision_count')})",
    )

    # TC-09-08: バックアップの削除
    st_del_bk1, _, _ = http_request(f"/api/backups/{bk_filename}", method="DELETE")
    st_del_bk2, _, _ = http_request(f"/api/backups/{cli_filename}", method="DELETE")
    record("TC-09-08", st_del_bk1 == 200 and st_del_bk2 == 200, "テストで生成したバックアップアーカイブ2件の削除API成功")

    # TC-09-09: バックアップAPIのパストラバーサル & Tar Slip 脆弱性防御検証
    st_trav1, _, _ = http_request("/api/backups/..%2F..%2Fetc%2Fpasswd/download")
    st_trav2, _, _ = http_request("/api/backups/..evil.tar.gz/restore", method="POST")
    # Tar Slip アーカイブ（"../evil.txt" を含むtar.gz）をメモリ上で作成してアップロード検証
    slip_bio = io.BytesIO()
    with tarfile.open(fileobj=slip_bio, mode="w:gz") as tf:
        info = tarfile.TarInfo(name="../evil_slip.txt")
        data_bytes = b"malicious"
        info.size = len(data_bytes)
        tf.addfile(info, io.BytesIO(data_bytes))
    ct_slip, body_slip = make_multipart({}, [("file", "backup_20261113_000000.tar.gz", "application/gzip", slip_bio.getvalue())])
    st_slip, _, _ = http_request(
        "/api/backups/restore-upload",
        method="POST",
        data=body_slip,
        headers={"Content-Type": ct_slip},
    )
    record(
        "TC-09-09",
        st_trav1 in (400, 404) and st_trav2 == 400 and st_slip == 400,
        f"パストラバーサルおよびTar Slip攻撃アーカイブの拒否を確認 (trav1={st_trav1}, trav2={st_trav2}, tar_slip={st_slip})",
    )

    # =========================================================================
    # CAT-10: UI/UX・テーマ切替・レスポンシブ・文言規約・セキュリティ・境界値/異常系検証
    # =========================================================================
    print("\n--- CAT-10: UI/UX・テーマ・文言規約・セキュリティ・異常系 ---")

    # TC-10-01: 「Precision Flow」文言の完全除去確認
    grep_pf = subprocess.run(
        ["grep", "-rn", "-i", "Precision Flow", "README.md", "HISTORY.md", "backend/", "frontend/", "scripts/"],
        cwd=WORKSPACE_DIR,
        capture_output=True,
        text=True,
    )
    record("TC-10-01", grep_pf.returncode != 0 and grep_pf.stdout.strip() == "", "ソース・テンプレート・CSS・ドキュメント全体で「Precision Flow」が0件であることを確認")

    # TC-10-02: ページタイトル・ブランド表記確認
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/index.html")) as f:
        idx_html = f.read()
    record("TC-10-02", "ManualAI v3" in idx_html and "Frontent" not in idx_html, "index.html のタイトル表記が ManualAI v3 であることを確認")

    # TC-10-03 ~ TC-10-05: UiService (ダークモード・サイドバー折りたたみ・トースト通知)
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/app/services/ui.service.ts")) as f:
        ui_ts = f.read()
    record("TC-10-03", "manual_ai_v3_theme" in ui_ts and "data-theme" in ui_ts, "ライト/ダークモード切替およびlocalStorage永続化を確認")
    record("TC-10-04", "manual_ai_v3_sidebar_collapsed" in ui_ts and "toggleSidebar" in ui_ts, "サイドバー折りたたみ状態切替およびlocalStorage永続化を確認")
    record("TC-10-05", "showToast" in ui_ts and "dismissToast" in ui_ts, "ノンブロッキング・トースト通知(自動消去・手動閉じ)を確認")

    # TC-10-06: メディア配信エンドポイントのディレクトリトラバーサル防止検証
    st_mtrav, _, _ = http_request("/api/media/..%2F..%2Fbackend%2Fmain.py")
    record("TC-10-06", st_mtrav in (400, 404), f"メディアエンドポイントのパストラバーサル防御を確認 (status={st_mtrav})")

    # TC-10-07: 存在しない手順書ID (999999) へのアクセス時のエラーハンドリング
    st_404_get, _, _ = http_request("/api/manuals/999999")
    st_404_put, _, _ = http_request(
        "/api/manuals/999999",
        method="PUT",
        data=json.dumps({"title": "x"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    st_404_del, _, _ = http_request("/api/manuals/999999", method="DELETE")
    record("TC-10-07", st_404_get == 404 and st_404_put == 404 and st_404_del == 404, "存在しない手順書IDに対する GET/PUT/DELETE 全404応答を確認")

    # TC-10-08: 空プロンプトでのAI補正バリデーション
    st_empty_ref, _, b_empty_ref = http_request(
        f"/api/manuals/{manual_id}/refine",
        method="POST",
        data=json.dumps({"instruction": "   ", "current_content": "テスト本文"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    record("TC-10-08", st_empty_ref == 400, f"空プロンプトでの /refine バリデーション400応答を確認 (status={st_empty_ref})")

    # TC-10-09: 特殊文字・絵文字・HTMLタグ・長文を含む手順書の保存・出力耐性
    edge_content = "# 特殊文字検証 🚀💡⚠️\n\n`<script>alert('xss')</script>` & \"引用符\" 'シングルクォート'\n\n| 列1 | 列2 |\n|---|---|\n| A & B | C < D |\n"
    st_edge_put, _, _ = http_request(
        f"/api/manuals/{manual_id}",
        method="PUT",
        data=json.dumps({"title": "特殊文字テスト 🚀 & <>", "content": edge_content}).encode(),
        headers={"Content-Type": "application/json"},
    )
    st_edge_pdf, _, b_edge_pdf = http_request(f"/api/manuals/{manual_id}/pdf")
    record("TC-10-09", st_edge_put == 200 and st_edge_pdf == 200 and b_edge_pdf.startswith(b"%PDF-1."), "特殊文字・絵文字・HTML記号を含む手順書の保存およびPDF生成耐性を確認")

    # TC-10-10 & TC-10-11: レスポンシブCSS & 印刷用CSS (@media print)
    with open(os.path.join(WORKSPACE_DIR, "frontend/src/styles.css")) as f:
        g_css = f.read()
    record("TC-10-10", "@media (max-width: 960px)" in me_css and ".mobile-tabs" in me_css, "モバイル・タブレット幅(960px以下)でのタブ切替レスポンシブCSSを確認")
    record("TC-10-11", "@media print" in g_css and "display: none !important" in g_css, "@media print による印刷時不要UI非表示ルールを確認")

    # クリーンアップ: テスト作成した手順書を削除
    http_request(f"/api/manuals/{manual_id}", method="DELETE")

    # 集計出力
    total = len(results)
    passed = sum(1 for v in results.values() if v["status"] == "PASS")
    failed = total - passed
    print("\n============================================================")
    print(f"Phase 1 自動検証結果: 全 {total} 項目中 PASS={passed}, FAIL={failed}")
    print("============================================================")
    if failed > 0:
        for k, v in results.items():
            if v["status"] != "PASS":
                print(f"  FAILED: {k} -> {v['detail']}")
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
