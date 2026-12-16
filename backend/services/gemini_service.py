import time
import json
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel
from google import genai
from google.genai import types
from config import settings


logger = logging.getLogger(__name__)


class KeyframeInfo(BaseModel):
    timestamp: float
    description: str


class ManualGenerationResult(BaseModel):
    title: str
    content: str
    keyframes: List[KeyframeInfo]
    suggested_category: Optional[str] = "業務手順"
    suggested_tags: Optional[str] = ""


def parse_gemini_error(e: Exception) -> str:
    """
    Gemini API から返却された例外を解析し、ユーザーが対処方法を即座に判断できる具体的な日本語メッセージへ変換する。
    """
    error_str = str(e)
    error_type = type(e).__name__

    # 1. 認証エラー・APIキー無効
    if any(k in error_str for k in ["401", "403", "API_KEY_INVALID", "API key not valid", "PermissionDenied", "Unauthenticated", "UNAUTHENTICATED", "PERMISSION_DENIED"]):
        return "【認証エラー】Gemini APIキーが無効であるか、アクセス権限がありません。APIキー設定をご確認ください。"

    # 2. クォータ制限・利用制限・クレジット不足
    if any(k in error_str for k in ["429", "RESOURCE_EXHAUSTED", "QuotaExceeded", "quota", "Rate limit", "rate_limit"]):
        return "【利用制限/クレジット不足】Gemini APIの利用制限（レートリミットまたはクォータ制限）に達しました。時間をおくか、別キーへの切り替えをご検討ください。"

    # 3. リソース不在・モデル名エラー
    if any(k in error_str for k in ["404", "NOT_FOUND", "NotFound", "model not found"]):
        return "【モデル不在エラー】指定されたAIモデルが見つかりません。有効なGeminiモデルを選択してください。"

    # 4. リクエスト不正
    if any(k in error_str for k in ["400", "INVALID_ARGUMENT", "InvalidArgument"]):
        return f"【リクエスト不正エラー】送信されたデータまたはパラメーターが不正です。動画フォーマットや指示文をご確認ください。（詳細: {error_str}）"

    # 5. Gemini API サーバーエラー
    if any(k in error_str for k in ["500", "502", "503", "504", "INTERNAL", "UNAVAILABLE", "ServiceUnavailable", "InternalServerError"]):
        return "【Gemini APIサーバーエラー】Google Gemini APIサーバー側で一時的な障害が発生しています。しばらく時間を置いてから再度お試しください。"

    # 6. 通信・ネットワークエラー
    if any(k in error_type for k in ["Connect", "Timeout", "Network", "Connection"]) or any(k in error_str for k in ["connection", "timeout", "timed out", "NameResolutionError"]):
        return "【通信エラー】Gemini APIサーバーとの通信に失敗しました。ネットワーク接続やプロキシ設定をご確認ください。"

    # 7. その他の例外
    return f"【Gemini APIエラー】AI処理中にエラーが発生しました（{error_type}: {error_str}）"


def classify_gemini_model_metadata(
    model_id: str,
    name: str = "",
    description: str = "",
) -> Dict[str, Any]:
    """
    モデルID・表示名・説明文から、本アプリ（動画マルチモーダル解析＋日本語Markdown手順書生成）への
    適性（おすすめ表記）と消費クレジット目安を判定する。
    Gemini APIのListModelsには価格やアプリ適性情報が含まれないため、ユーザーが画像生成モデル等を
    誤選択したり想定外の高コストモデルを選んでしまうのを防ぐ目的でメタ情報を補完する。
    """
    mid = (model_id or "").lower()
    desc_lower = (description or "").lower()
    name_lower = (name or "").lower()
    combined = f"{mid} {name_lower} {desc_lower}"

    # 1. 本アプリ（動画解析・手順書生成）に不向きな特化モデルを最優先で分類する
    is_image_model = (
        any(k in mid for k in ["image", "imagen", "nano-banana"])
        or "image generation" in desc_lower
        or "generate images" in desc_lower
    )
    if is_image_model:
        return {
            "is_recommended": False,
            "suitability": "unsuitable",
            "recommendation_badge": "画像生成向け（非推奨）",
            "suitability_note": "画像生成に特化したモデルのため、動画解析や手順書テキスト生成には適していません。",
            "credit_cost_level": "medium",
            "credit_cost_label": "消費目安: ★★★☆☆（画像生成課金・用途外）",
            "display_priority": 90,
        }

    is_audio_live_model = any(
        k in mid for k in ["tts", "audio", "live", "speech", "dialog"]
    )
    if is_audio_live_model:
        return {
            "is_recommended": False,
            "suitability": "unsuitable",
            "recommendation_badge": "音声・会話向け（非推奨）",
            "suitability_note": "音声合成・リアルタイム会話向けモデルのため、手順書生成には適していません。",
            "credit_cost_level": "medium",
            "credit_cost_label": "消費目安: ★★★☆☆（音声処理向け・用途外）",
            "display_priority": 91,
        }

    is_special_model = any(
        k in mid for k in ["embedding", "aqa", "robotics", "computer-use", "veo", "lyria"]
    ) or "gemma" in mid
    if is_special_model:
        return {
            "is_recommended": False,
            "suitability": "unsuitable",
            "recommendation_badge": "特殊用途（非推奨）",
            "suitability_note": "動画からの手順書生成以外の特殊用途向けモデルです。",
            "credit_cost_level": "unknown",
            "credit_cost_label": "消費目安: ―（用途外モデル）",
            "display_priority": 92,
        }

    # 2. モデル系統（Flash-Lite / Flash / Pro / Thinking）と世代・安定版の判定
    is_lite = any(k in mid for k in ["flash-lite", "flash-8b", "lite"])
    is_flash = ("flash" in mid) and not is_lite
    is_pro = "pro" in mid
    is_thinking = any(k in mid for k in ["thinking", "deep-research"])
    is_preview_or_exp = any(k in mid for k in ["preview", "exp", "experimental", "learnlm"])
    is_legacy = any(k in mid for k in ["gemini-1.0", "gemini-1.5", "gemini-pro-vision"])
    is_modern = any(k in mid for k in ["gemini-2.5", "gemini-2.0", "gemini-3", "gemini-flash-latest", "gemini-pro-latest"])

    # 3. コスト目安の算出（動画1本あたりのおおよそのクレジット・料金感）
    if is_lite:
        cost_level = "low"
        cost_label = "消費目安: ★☆☆☆☆（超低コスト・無料枠◎ / 動画1本 約0.1〜0.5円）"
    elif is_flash:
        cost_level = "low"
        cost_label = "消費目安: ★★☆☆☆（低コスト・コスパ◎ / 動画1本 約0.5〜2円）"
    elif is_thinking:
        cost_level = "high"
        cost_label = "消費目安: ★★★★☆（高コスト・推論トークン消費大 / 動画1本 約5〜25円）"
    elif is_pro:
        cost_level = "high"
        cost_label = "消費目安: ★★★★☆（高コスト・高精度 / 動画1本 約5〜20円）"
    else:
        cost_level = "medium"
        cost_label = "消費目安: ★★★☆☆（標準コスト / 動画1本 約2〜8円）"

    # 4. 本アプリへのおすすめ度・適性バッジの判定
    if is_thinking:
        return {
            "is_recommended": False,
            "suitability": "caution",
            "recommendation_badge": "推論特化（消費大）",
            "suitability_note": "思考トークンを多く消費するため応答が遅くコストが高めです。通常はFlash系がおすすめです。",
            "credit_cost_level": cost_level,
            "credit_cost_label": cost_label,
            "display_priority": 55,
        }

    if is_modern and not is_preview_or_exp and not is_legacy:
        if is_flash:
            return {
                "is_recommended": True,
                "suitability": "recommended",
                "recommendation_badge": "★ おすすめ（最適バランス）",
                "suitability_note": "動画解析の精度・処理速度・消費クレジットのバランスが最も優れており、本アプリに最適です。",
                "credit_cost_level": cost_level,
                "credit_cost_label": cost_label,
                "display_priority": 10 if "2.5" in mid or "3" in mid else 15,
            }
        if is_lite:
            return {
                "is_recommended": True,
                "suitability": "recommended",
                "recommendation_badge": "★ おすすめ（省コスト）",
                "suitability_note": "クレジット消費を抑えつつ高速に手順書を生成できます。無料枠や短い動画に最適です。",
                "credit_cost_level": cost_level,
                "credit_cost_label": cost_label,
                "display_priority": 20,
            }
        if is_pro:
            return {
                "is_recommended": True,
                "suitability": "recommended",
                "recommendation_badge": "★ おすすめ（高精度重視）",
                "suitability_note": "消費クレジットは高めですが、複雑な画面操作や長尺動画から高品質な手順書を生成できます。",
                "credit_cost_level": cost_level,
                "credit_cost_label": cost_label,
                "display_priority": 25,
            }

    if is_preview_or_exp:
        return {
            "is_recommended": False,
            "suitability": "caution",
            "recommendation_badge": "プレビュー / 実験版",
            "suitability_note": "仕様変更やレート制限が厳しい場合があります。安定利用にはおすすめモデルを推奨します。",
            "credit_cost_level": cost_level,
            "credit_cost_label": cost_label,
            "display_priority": 50,
        }

    if is_legacy:
        return {
            "is_recommended": False,
            "suitability": "standard",
            "recommendation_badge": "旧世代モデル",
            "suitability_note": "旧世代のモデルです。より高速・高精度な最新世代のおすすめモデルを推奨します。",
            "credit_cost_level": cost_level,
            "credit_cost_label": cost_label,
            "display_priority": 60,
        }

    return {
        "is_recommended": False,
        "suitability": "standard",
        "recommendation_badge": "汎用モデル",
        "suitability_note": "手順書生成に利用可能な汎用Geminiモデルです。",
        "credit_cost_level": cost_level,
        "credit_cost_label": cost_label,
        "display_priority": 40,
    }


TEMPLATE_PROMPTS = {
    "standard": (
        "【構成テンプレート: 標準ステップバイステップ手順書】\n"
        "- 「## 1. 概要・目的」「## 2. 事前準備・前提条件」「## 3. 操作手順（ステップ別）」「## 4. 確認ポイント・注意事項」の構成で整理してください。\n"
        "- 各ステップは見出し（`### Step 1: ...`）を付け、操作対象（ボタン名・メニュー名など）を `**太字**` で強調してください。\n"
        "- 重要な補足やヒントには `> [!TIP]` や `> [!NOTE]`、注意事項には `> [!WARNING]` ブロックを活用してください。\n"
    ),
    "beginner": (
        "【構成テンプレート: 新人・初心者向け丁寧ガイド】\n"
        "- 初めて業務やシステムに触れる初心者でも一切迷わないよう、専門用語にはカッコ書きで平易な解説を添えてください。\n"
        "- 「なぜその操作を行うのか（目的・背景）」と「操作後の正しい画面状態（どうなれば成功か）」を各ステップに明記してください。\n"
        "- つまずきやすいポイントや誤操作防止のアドバイスを `> [!TIP]` や `> [!IMPORTANT]` で手厚く記載してください。\n"
    ),
    "checklist": (
        "【構成テンプレート: クイックリファレンス & チェックリスト】\n"
        "- 実務現場で素早く確認・実行できるよう、要点を絞った簡潔な表現とチェックリスト（`- [ ] 確認項目`）を中心に構成してください。\n"
        "- 「## 作業チェックリスト Summary」「## 各ステップの要点」「## 最終完了確認リスト」を含めてください。\n"
    ),
    "sop": (
        "【構成テンプレート: 標準作業手順書 (SOP) / トラブルシューティング対応】\n"
        "- 品質管理・監査にも耐えうるフォーマルなSOP（標準作業手順書）形式で記述してください。\n"
        "- 「## 1. 目的および適用範囲」「## 2. 前提条件・必要権限」「## 3. 標準作業手順」「## 4. 異常時の判断基準・トラブルシューティング」「## 5. 完了確認基準」の構成としてください。\n"
        "- リスクや禁止事項には `> [!CAUTION]` または `> [!WARNING]` を明記してください。\n"
    )
}

DETAIL_LEVEL_PROMPTS = {
    "concise": "文章は冗長な表現を省き、要点を素早く把握できる簡潔・シャープな文体で記述してください。",
    "normal": "標準的で読みやすい文量とし、操作手順と補足説明をバランスよく記述してください。",
    "detailed": "画面上の細かい変化、入力値の例、背景知識、前後の確認事項まで網羅した非常に詳細な解説を作成してください。"
}


class GeminiService:
    def get_client(self, api_key: Optional[str] = None) -> genai.Client:
        """指定されたAPIキー、または環境変数のフォールバックキーを使用して Client インスタンスを生成する。"""
        target_key = api_key.strip() if (api_key and api_key.strip()) else settings.GEMINI_API_KEY
        if not target_key:
            raise RuntimeError("Gemini APIキーが設定されていません。設定画面からAPIキーを登録してください。")
        return genai.Client(api_key=target_key)

    def fetch_available_gemini_models(self, api_key: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Gemini API (ListModels) から手順書生成に利用可能なモデル一覧（generateContent対応のgeminiモデル）を動的に取得する。
        ハードコードに依存せず最新の提供モデルへ追従できるようにするため。
        """
        try:
            client = self.get_client(api_key)
            all_models = client.models.list()
            result_models: List[Dict[str, Any]] = []
            seen_ids = set()

            for model in all_models:
                actions = getattr(model, "supported_actions", []) or []
                if "generateContent" not in actions:
                    continue

                raw_name = getattr(model, "name", "") or ""
                model_id = raw_name.replace("models/", "") if raw_name.startswith("models/") else raw_name
                if not model_id or model_id in seen_ids:
                    continue

                # 手順書生成に適した gemini モデルのみを抽出する
                if "gemini" not in model_id.lower():
                    continue

                seen_ids.add(model_id)
                display_name = getattr(model, "display_name", None) or model_id
                description = getattr(model, "description", None) or ""

                result_models.append({
                    "id": model_id,
                    "name": display_name,
                    "description": description,
                    "sort_order": len(result_models),
                })

            return result_models
        except RuntimeError:
            raise
        except Exception as e:
            detailed_msg = parse_gemini_error(e)
            logger.error(f"ListModels failed: {detailed_msg} | RAW: {type(e).__name__}: {e}")
            raise RuntimeError(detailed_msg) from e

    def generate_manual_from_video(
        self,
        video_path: str,
        model_name: str,
        user_instruction: Optional[str] = None,
        api_key: Optional[str] = None,
        template_type: str = "standard",
        detail_level: str = "normal",
        fallback_models: Optional[List[str]] = None
    ) -> ManualGenerationResult:
        """
        動画を Gemini API にアップロードして映像・音声をマルチモーダル解析し、
        選択されたテンプレート・詳細度に沿った手順書 Markdown と推奨キーフレームを自動生成する。
        """
        if not model_name or not model_name.strip():
            raise RuntimeError("使用するAIモデルが指定されていません。設定画面から使用するモデルを選択してください。")

        target_model = model_name.strip()
        logger.info(f"Uploading video {video_path} to Gemini (Model: {target_model}, Template: {template_type})...")
        client = self.get_client(api_key)

        try:
            video_file = client.files.upload(file=video_path)
            logger.info(f"Video uploaded. File name: {video_file.name}. Waiting for processing...")
        except Exception as e:
            detailed_msg = parse_gemini_error(e)
            logger.error(f"Failed to upload video to Gemini: {detailed_msg} | RAW: {type(e).__name__}: {e}")
            raise RuntimeError(detailed_msg) from e

        while video_file.state.name == "PROCESSING":
            time.sleep(4)
            try:
                video_file = client.files.get(name=video_file.name)
            except Exception as e:
                detailed_msg = parse_gemini_error(e)
                logger.error(f"Failed during file processing status check: {detailed_msg}")
                raise RuntimeError(detailed_msg) from e

        if video_file.state.name == "FAILED":
            raise RuntimeError("【Gemini動画解析エラー】アップロードされた動画のエンコード解析に失敗しました。動画ファイルが破損していないかご確認ください。")

        logger.info("Video processing complete. Starting generation...")

        template_guide = TEMPLATE_PROMPTS.get(template_type, TEMPLATE_PROMPTS["standard"])
        detail_guide = DETAIL_LEVEL_PROMPTS.get(detail_level, DETAIL_LEVEL_PROMPTS["normal"])

        prompt = (
            "【言語制約 - 最優先指示】\n"
            "生成する手順書のタイトル、本文、手順の説明、キーフレームの解説、カテゴリ・タグを含むすべての出力テキストは、"
            "必ず自然で読みやすい「日本語」で記述・作成してください。"
            "動画内の音声や画面表示が英語等の他言語であっても、解説テキストはすべて日本語で記述する必要があります。\n\n"
            "【指示内容】\n"
            "提供された動画ファイルの映像と音声を詳細に解析し、業務・操作トレーニング用のプロフェッショナルな手順書（Markdown形式）を作成してください。\n"
            "出力は指定された JSON スキーマに厳密に従ってください。\n\n"
            f"{template_guide}\n"
            f"【詳細度・文体指示】\n{detail_guide}\n\n"
            "【各フィールドの要求仕様】:\n"
            "1. title: 手順書の内容がひと目でわかる明確な日本語タイトル。\n"
            "2. content: Markdown形式で記述された手順書本文（全テキスト日本語）。\n"
            "   - 各ステップの具体的な操作方法（どの画面で、何をクリック/入力し、どうなるか）を分かりやすく記述してください。\n"
            "   - 重要ステップには必ず画像プレースホルダー `![image](IMAGE_INDEX)` を埋め込んでください。"
            "IMAGE_INDEX は `keyframes` 配列のインデックス（0開始の整数）に対応させます。"
            "例えば 3 つのキーフレームがある場合、本文の該当するステップの位置に `![image](0)`, `![image](1)`, `![image](2)` を配置してください。外部URLは使用しないでください。\n"
            "3. keyframes: 手順のキーとなる瞬間（秒単位の正確なタイムスタンプと、その場面の日本語による簡潔な説明文）のリスト。\n"
            "4. suggested_category: 動画の内容に最も適したカテゴリ名（「業務手順」「システム操作」「オンボーディング」「トラブルシューティング」「セキュリティ・管理」のいずれか）。\n"
            "5. suggested_tags: 内容を表す検索用キーワードタグ（2〜4個、カンマ区切りの日本語文字列。例: \"経費精算,システム操作,月次処理\"）。\n"
        )

        if user_instruction:
            prompt += f"\n【追加のユーザー指示】:\n{user_instruction}\n（※ユーザー指示が含まれる場合も、最終出力テキストはすべて日本語で記述してください。）\n"

        try:
            response = self._generate_content_with_resilience(
                client=client,
                target_model=target_model,
                contents=[video_file, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ManualGenerationResult,
                    temperature=0.2,
                ),
                fallback_models=fallback_models,
            )

            try:
                client.files.delete(name=video_file.name)
            except Exception as e:
                logger.warning(f"Failed to delete Gemini temp file: {e}")

            result_json = json.loads(response.text)
            return ManualGenerationResult(**result_json)

        except Exception as e:
            detailed_msg = parse_gemini_error(e)
            logger.error(f"Error calling Gemini API: {detailed_msg} | RAW: {type(e).__name__}: {e}")
            try:
                client.files.delete(name=video_file.name)
            except Exception:
                pass
            raise RuntimeError(detailed_msg) from e

    def _generate_content_with_resilience(
        self,
        client: genai.Client,
        target_model: str,
        contents: List[Any],
        config: types.GenerateContentConfig,
        fallback_models: Optional[List[str]] = None,
    ):
        """
        特定のGeminiモデルが一時的な高負荷（503 UNAVAILABLE）、モデル別クォータ制限（429 RESOURCE_EXHAUSTED）、
        または旧世代廃止（no longer available）となった際、設定画面で有効化されている他の使用可能モデルへ
        自動フォールバックして処理継続性を担保する。
        """
        candidates = [target_model] + [m for m in (fallback_models or []) if m != target_model]
        last_err: Optional[Exception] = None

        for idx, candidate in enumerate(candidates):
            try:
                return client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=config,
                )
            except Exception as err:
                last_err = err
                err_str = str(err)
                has_next = idx < len(candidates) - 1
                is_transient_503 = any(k in err_str for k in ["503", "UNAVAILABLE", "high demand", "overloaded"]) and has_next
                is_model_quota_429 = any(k in err_str for k in ["429", "RESOURCE_EXHAUSTED", "QuotaExceeded"]) and has_next
                is_deprecated_404 = ("no longer available" in err_str or "404" in err_str) and has_next
                if is_transient_503 or is_model_quota_429 or is_deprecated_404:
                    logger.warning(f"Model {candidate} unavailable ({err_str[:80]}); trying next enabled model...")
                    continue
                raise err

        if last_err:
            raise last_err
        raise RuntimeError("All candidate Gemini models failed.")

    def refine_manual_content(
        self,
        current_content: str,
        instruction: str,
        model_name: str,
        api_key: Optional[str] = None,
        fallback_models: Optional[List[str]] = None
    ) -> str:
        """
        既存の手順書 Markdown 本文を、埋め込み画像タグを維持したままユーザー指示に従ってリライト・補正する。
        """
        if not model_name or not model_name.strip():
            raise RuntimeError("使用するAIモデルが指定されていません。設定画面から使用するモデルを選択してください。")

        target_model = model_name.strip()
        logger.info(f"Refining manual content using Gemini (Model: {target_model})...")
        client = self.get_client(api_key)

        prompt = (
            "あなたはプロフェッショナルなテクニカルライターおよび業務マニュアル編集の専門家です。\n"
            "提供された【現在のマニュアル本文(Markdown)】を、【ユーザーからの修正指示】に従って正確に再構成・改善してください。\n\n"
            "【厳格な遵守事項】:\n"
            "1. すべてのテキストは必ず自然な「日本語」で記述してください。\n"
            "2. 修正後のMarkdownテキストのみを出力してください。冒頭の挨拶文、解説文、```markdown などのコードブロック囲みは一切含めないでください。\n"
            "3. 本文中に埋め込まれている画像タグ（例: `![alt](url)`）や改ページタグ（`<!-- pagebreak -->`）は削除・破損させず、適切なステップ位置にそのまま保持してください。\n"
            "4. 重要な補足や注意喚起には `> [!TIP]`、`> [!NOTE]`、`> [!WARNING]`、`> [!CAUTION]` などのコールアウト記法や `- [ ]` チェックリスト記法も効果的に活用してください。\n\n"
            f"【現在のマニュアル本文】:\n{current_content}\n\n"
            f"【ユーザーからの修正指示】:\n{instruction}\n"
        )

        try:
            response = self._generate_content_with_resilience(
                client=client,
                target_model=target_model,
                contents=[prompt],
                config=types.GenerateContentConfig(
                    temperature=0.3,
                ),
                fallback_models=fallback_models,
            )

            text = response.text.strip()
            if text.startswith("```markdown"):
                text = text[11:]
            elif text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]

            return text.strip()

        except Exception as e:
            detailed_msg = parse_gemini_error(e)
            logger.error(f"Error calling Gemini API for content refinement: {detailed_msg}")
            raise RuntimeError(detailed_msg) from e
