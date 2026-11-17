from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class Manual(Base):
    """
    手順書のメタデータおよび最新のMarkdown本文を管理するエンティティ。
    v3ではカテゴリ分類・タグ検索・公開ステータス管理・お気に入りピン留めに対応するためカラムを拡張している。
    """
    __tablename__ = "manuals"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True, nullable=False)
    content = Column(Text, nullable=True)  # Markdown形式の手順書本文
    video_path = Column(String, nullable=True)
    category = Column(String, default="業務手順", nullable=True)  # 手順書の用途別分類を容易にするため
    tags = Column(String, default="", nullable=True)  # カンマ区切りで複数キーワードによる横断検索を可能にするため
    status = Column(String, default="published", nullable=True)  # draft / review / published の進行状態を識別するため
    is_favorite = Column(Boolean, default=False, nullable=True)  # 頻繁に参照する重要マニュアルへ即座にアクセスできるようにするため
    template_type = Column(String, default="standard", nullable=True)  # 生成時に適用した構成テンプレートを記録するため
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    images = relationship(
        "ManualImage",
        back_populates="manual",
        cascade="all, delete-orphan",
        order_by="ManualImage.id.asc()"
    )
    revisions = relationship(
        "ManualRevision",
        back_populates="manual",
        cascade="all, delete-orphan",
        order_by="ManualRevision.created_at.desc()"
    )


class ManualImage(Base):
    """
    手順書に紐づく動画切り出し静止画および手動アップロード画像を管理するエンティティ。
    """
    __tablename__ = "manual_images"

    id = Column(Integer, primary_key=True, index=True)
    manual_id = Column(Integer, ForeignKey("manuals.id", ondelete="CASCADE"), nullable=False)
    image_path = Column(String, nullable=False)
    timestamp = Column(Float, nullable=True)  # 動画からの切り出し秒数（手動アップロード画像の場合はNone）
    description = Column(String, nullable=True)
    image_type = Column(String, default="extracted", nullable=True)  # "extracted" または "uploaded"
    sort_order = Column(Integer, default=0, nullable=True)  # 画像一覧の表示順序を制御するため
    created_at = Column(DateTime, default=datetime.utcnow)

    manual = relationship("Manual", back_populates="images")


class ManualRevision(Base):
    """
    手動保存時やAI補正実行時の本文スナップショットを保持するエンティティ。
    誤編集やAIによる意図しない書き換えからワンクリックで以前の状態へ復元できるようにするため導入している。
    """
    __tablename__ = "manual_revisions"

    id = Column(Integer, primary_key=True, index=True)
    manual_id = Column(Integer, ForeignKey("manuals.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=True)
    change_summary = Column(String, default="手動保存", nullable=True)  # 変更の契機（初期生成・手動保存・AI補正など）を識別するため
    created_at = Column(DateTime, default=datetime.utcnow)

    manual = relationship("Manual", back_populates="revisions")


class AiModel(Base):
    """
    Gemini API からダウンロードした利用可能なAIモデル一覧と、
    ユーザーが選択肢として使用するかどうか（is_enabled）の設定を永続化するエンティティ。
    AIモデルの世代交代や仕様変更時にコード修正なしで追従できるようにするため導入している。
    """
    __tablename__ = "ai_models"

    id = Column(String, primary_key=True, index=True)  # モデル識別子（例: gemini-2.5-flash）
    name = Column(String, nullable=False)              # 表示名（display_name）
    description = Column(Text, nullable=True)          # モデルの説明文
    is_enabled = Column(Boolean, default=False, nullable=False)  # 各画面のモデル選択肢として表示するかどうか
    sort_order = Column(Integer, default=0, nullable=False)      # 一覧および選択肢での表示順序
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

