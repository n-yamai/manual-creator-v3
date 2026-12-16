from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional, Dict


# ==============================================================================
# 画像関連スキーマ
# ==============================================================================
class ManualImageBase(BaseModel):
    timestamp: Optional[float] = None
    description: Optional[str] = None
    image_type: Optional[str] = "extracted"
    sort_order: Optional[int] = 0


class ManualImageCreate(ManualImageBase):
    image_path: str


class ManualImageUpdateMetaRequest(BaseModel):
    """画像の説明文（キャプション）や並び順を個別に更新できるようにするため。"""
    description: Optional[str] = None
    sort_order: Optional[int] = None


class ExtractFrameRequest(BaseModel):
    timestamp: float
    description: Optional[str] = None


class ManualImageResponse(ManualImageBase):
    id: int
    manual_id: int
    image_path: str
    created_at: datetime

    class Config:
        from_attributes = True


# ==============================================================================
# バージョン履歴（リビジョン）関連スキーマ
# ==============================================================================
class ManualRevisionResponse(BaseModel):
    id: int
    manual_id: int
    title: str
    content: Optional[str] = None
    change_summary: Optional[str] = "手動保存"
    created_at: datetime

    class Config:
        from_attributes = True


# ==============================================================================
# 手順書（Manual）関連スキーマ
# ==============================================================================
class ManualBase(BaseModel):
    title: str
    content: Optional[str] = None
    category: Optional[str] = "業務手順"
    tags: Optional[str] = ""
    status: Optional[str] = "published"
    is_favorite: Optional[bool] = False
    template_type: Optional[str] = "standard"


class ManualCreate(ManualBase):
    video_path: Optional[str] = None


class ManualUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[str] = None
    status: Optional[str] = None
    is_favorite: Optional[bool] = None
    change_summary: Optional[str] = None


class ManualResponse(ManualBase):
    id: int
    video_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    # ダッシュボードでの視認性を高めるための算出メタフィールド
    thumbnail_path: Optional[str] = None
    image_count: int = 0
    step_count: int = 0
    reading_time_minutes: int = 1
    revision_count: int = 0

    class Config:
        from_attributes = True


class ManualDetailResponse(ManualResponse):
    images: List[ManualImageResponse] = []

    class Config:
        from_attributes = True


class DashboardStatsResponse(BaseModel):
    """ダッシュボード上部のBentoカードで全体の利用状況を即座に把握できるようにするため。"""
    total_manuals: int
    published_count: int
    draft_count: int
    review_count: int
    favorite_count: int
    with_video_count: int
    total_images: int
    categories: Dict[str, int]


class GenerateRequest(BaseModel):
    title: str
    prompt_instruction: Optional[str] = None


class ManualRefineRequest(BaseModel):
    instruction: str
    current_content: str
    model_name: Optional[str] = None

    model_config = {'protected_namespaces': ()}


class ManualRefineResponse(BaseModel):
    refined_content: str
    revision_id: Optional[int] = None


class GenerateFromExistingVideoRequest(BaseModel):
    """手動モードで作成した手順書に対して、後からAI自動生成を実行できるようにするため。"""
    prompt_instruction: Optional[str] = None
    model_name: Optional[str] = None
    template_type: Optional[str] = "standard"
    detail_level: Optional[str] = "normal"

    model_config = {'protected_namespaces': ()}


# ==============================================================================
# APIキー管理・AIモデル定義スキーマ
# ==============================================================================
class ApiKeySetRequest(BaseModel):
    api_key: str


class ApiKeyStatusResponse(BaseModel):
    is_set: bool
    masked_key: Optional[str] = None
    using_fallback: bool = False


class ApiKeyAddRequest(BaseModel):
    label: str
    api_key: str


class ApiKeySelectRequest(BaseModel):
    id: str


class ApiKeyItemResponse(BaseModel):
    id: str
    label: str
    masked_key: str
    is_active: bool


class ApiKeysStatusResponse(BaseModel):
    active_id: Optional[str] = None
    active_label: Optional[str] = None
    keys: List[ApiKeyItemResponse] = []
    using_fallback: bool = False
    fallback_masked_key: Optional[str] = None


class AiModelResponse(BaseModel):
    """ダウンロード済みのGemini AIモデル情報および使用設定・適性・消費目安をフロントエンドへ返却するため。"""
    id: str
    name: str
    description: Optional[str] = None
    is_enabled: bool = False
    sort_order: int = 0
    updated_at: Optional[datetime] = None
    is_recommended: bool = False
    suitability: str = "standard"
    recommendation_badge: Optional[str] = None
    suitability_note: Optional[str] = None
    credit_cost_level: str = "medium"
    credit_cost_label: Optional[str] = None

    class Config:
        from_attributes = True


class AiModelSelectionUpdateRequest(BaseModel):
    """設定画面で選択された「使用するAIモデル」のID一覧を一括保存できるようにするため。"""
    enabled_model_ids: List[str]


# ==============================================================================
# バックアップ・復元関連スキーマ
# ==============================================================================
class BackupItemResponse(BaseModel):
    filename: str
    size_bytes: int
    created_at: str
    manual_count: Optional[int] = None
    video_count: Optional[int] = None
    image_count: Optional[int] = None
    source: Optional[str] = "web_ui"


class BackupRestoreResponse(BaseModel):
    message: str
    restored_videos: int
    restored_images: int
