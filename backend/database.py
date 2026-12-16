import time
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from config import settings


# リストア処理やDB再起動等で切断されたコネクションを自動検知・再接続するため pool_pre_ping=True を有効化
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """リクエストごとに独立したDBセッションを提供し、処理終了時に確実にクローズするため。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations():
    """
    既存のデータベースや旧バージョン（v1/v2）のバックアップ復元後であっても、
    データを損なうことなくv3の新機能用カラム・テーブル構造へ自動的にアップグレードするため。
    """
    try:
        inspector = inspect(engine)
        tables = inspector.get_table_names()

        with engine.connect() as conn:
            # 1. manuals テーブルの後方互換マイグレーション
            if "manuals" in tables:
                manual_columns = [c["name"] for c in inspector.get_columns("manuals")]

                if "category" not in manual_columns:
                    conn.execute(text("ALTER TABLE manuals ADD COLUMN category VARCHAR(100) DEFAULT '業務手順';"))
                    conn.commit()

                if "tags" not in manual_columns:
                    conn.execute(text("ALTER TABLE manuals ADD COLUMN tags VARCHAR(500) DEFAULT '';"))
                    conn.commit()

                if "status" not in manual_columns:
                    conn.execute(text("ALTER TABLE manuals ADD COLUMN status VARCHAR(50) DEFAULT 'published';"))
                    conn.commit()

                if "is_favorite" not in manual_columns:
                    conn.execute(text("ALTER TABLE manuals ADD COLUMN is_favorite BOOLEAN DEFAULT FALSE;"))
                    conn.commit()

                if "template_type" not in manual_columns:
                    conn.execute(text("ALTER TABLE manuals ADD COLUMN template_type VARCHAR(50) DEFAULT 'standard';"))
                    conn.commit()

                # 旧バージョンのダンプ復元時に NULL となっている可能性があるカラムを初期値で補完し、レスポンス検証エラーを防ぐ
                conn.execute(text("UPDATE manuals SET category = '業務手順' WHERE category IS NULL;"))
                conn.execute(text("UPDATE manuals SET tags = '' WHERE tags IS NULL;"))
                conn.execute(text("UPDATE manuals SET status = 'published' WHERE status IS NULL;"))
                conn.execute(text("UPDATE manuals SET is_favorite = FALSE WHERE is_favorite IS NULL;"))
                conn.execute(text("UPDATE manuals SET template_type = 'standard' WHERE template_type IS NULL;"))
                conn.execute(text("UPDATE manuals SET created_at = NOW() WHERE created_at IS NULL;"))
                conn.execute(text("UPDATE manuals SET updated_at = COALESCE(created_at, NOW()) WHERE updated_at IS NULL;"))
                conn.commit()

            # 2. manual_images テーブルの後方互換マイグレーション
            if "manual_images" in tables:
                image_columns = [c["name"] for c in inspector.get_columns("manual_images")]

                if "image_type" not in image_columns:
                    conn.execute(text("ALTER TABLE manual_images ADD COLUMN image_type VARCHAR(50) DEFAULT 'extracted';"))
                    conn.commit()

                if "sort_order" not in image_columns:
                    conn.execute(text("ALTER TABLE manual_images ADD COLUMN sort_order INTEGER DEFAULT 0;"))
                    conn.commit()

                if "timestamp" in image_columns:
                    try:
                        conn.execute(text("ALTER TABLE manual_images ALTER COLUMN timestamp DROP NOT NULL;"))
                        conn.commit()
                    except Exception:
                        pass

                conn.execute(text("UPDATE manual_images SET image_type = 'extracted' WHERE image_type IS NULL;"))
                conn.execute(text("UPDATE manual_images SET sort_order = 0 WHERE sort_order IS NULL;"))
                conn.execute(text("UPDATE manual_images SET created_at = NOW() WHERE created_at IS NULL;"))
                conn.commit()

            # 3. manual_revisions テーブルの後方互換マイグレーション（v1/v2復元データ向けの初期リビジョン補完）
            if "manuals" in tables and "manual_revisions" in tables:
                conn.execute(text(
                    "INSERT INTO manual_revisions (manual_id, title, content, change_summary, created_at) "
                    "SELECT m.id, m.title, COALESCE(m.content, ''), '初期バージョン', COALESCE(m.updated_at, m.created_at, NOW()) "
                    "FROM manuals m "
                    "WHERE NOT EXISTS (SELECT 1 FROM manual_revisions r WHERE r.manual_id = m.id);"
                ))
                conn.commit()

            # 4. ai_models テーブルの後方互換マイグレーション
            if "ai_models" not in tables:
                conn.execute(text(
                    "CREATE TABLE IF NOT EXISTS ai_models ("
                    "id VARCHAR PRIMARY KEY, "
                    "name VARCHAR NOT NULL, "
                    "description TEXT, "
                    "is_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
                    "sort_order INTEGER NOT NULL DEFAULT 0, "
                    "updated_at TIMESTAMP WITHOUT TIME ZONE"
                    ");"
                ))
                conn.commit()

            # 5. リストア後の新規レコード追加時に主キー重複が起きないよう各テーブルのシーケンス値を同期する
            for tbl in ("manuals", "manual_images", "manual_revisions"):
                if tbl in tables:
                    try:
                        conn.execute(text(
                            f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {tbl}), 1), "
                            f"(SELECT COUNT(*) > 0 FROM {tbl}));"
                        ))
                        conn.commit()
                    except Exception:
                        pass

    except Exception as e:
        print(f"Migration check completed with notice/warning: {e}")


def init_db_with_retry(max_retries: int = 30, retry_interval: float = 2.0) -> None:
    """
    外部サーバでの初回起動時やDBコンテナ再起動時に、PostgreSQLの初期化完了前に
    バックエンドが起動して接続拒否（Connection refused）でワーカープロセスが停止するのを防ぐため、
    DB接続確認・テーブル作成・マイグレーションをリトライ付きで安全に実行する。
    """
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)
            run_migrations()
            return
        except Exception as e:
            last_error = e
            print(f"[Database Init] Waiting for PostgreSQL to be ready ({attempt}/{max_retries}): {e}")
            time.sleep(retry_interval)

    print(f"[Database Init] Warning: Could not initialize database after {max_retries} attempts: {last_error}")

