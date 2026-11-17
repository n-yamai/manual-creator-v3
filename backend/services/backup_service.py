import os
import re
import json
import shutil
import tarfile
import tempfile
import subprocess
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse
from sqlalchemy.orm import Session

from config import settings
from database import engine, Base, run_migrations
from models import Manual, ManualImage, ManualRevision, AiModel


# パストラバーサル攻撃（../ 等）を確実に遮断するため、許可するバックアップファイル名の形式を厳格に制限する
VALID_BACKUP_FILENAME_PATTERN = re.compile(r"^[a-zA-Z0-9._-]+\.tar\.gz$")

# Dockerコンテナ内のデフォルトタイムゾーン（UTC）に影響されず、常に日本標準時（JST: UTC+9）でファイル名を生成するための定義
JST = timezone(timedelta(hours=9))


class BackupService:
    """
    データベース論理ダンプ（db_dump.sql）およびメディアファイル（videos/, images/）の
    バックアップ作成・一覧取得・復元・削除を一元管理するサービスクラス。
    v1/v2で作成されたバックアップアーカイブとも完全な相互互換性を持つ。
    """

    @staticmethod
    def ensure_backup_directory() -> str:
        """バックアップ保存先ディレクトリが存在することを保証する。"""
        os.makedirs(settings.BACKUP_DIR, exist_ok=True)
        return settings.BACKUP_DIR

    @staticmethod
    def validate_backup_filename(filename: str) -> str:
        """
        入力されたファイル名にディレクトリトラバーサル文字列や不正な拡張子が含まれていないか検証する。
        セキュリティ確保のため、不正なファイル名は即座に ValueError として拒否する。
        """
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            raise ValueError("不正なバックアップファイル名が指定されました。")
        if not VALID_BACKUP_FILENAME_PATTERN.match(filename):
            raise ValueError("バックアップファイルは .tar.gz 形式である必要があります。")
        return filename

    @staticmethod
    def get_backup_file_path(filename: str) -> str:
        """検証済みのバックアップファイル絶対パスを返し、実在確認を行う。"""
        safe_filename = BackupService.validate_backup_filename(filename)
        backup_dir = os.path.abspath(BackupService.ensure_backup_directory())
        full_path = os.path.abspath(os.path.join(backup_dir, safe_filename))

        if not full_path.startswith(backup_dir + os.sep):
            raise ValueError("バックアップディレクトリ外のファイルにはアクセスできません。")

        if not os.path.isfile(full_path):
            raise FileNotFoundError(f"バックアップファイルが見つかりません: {safe_filename}")

        return full_path

    @staticmethod
    def _parse_database_connection_info() -> Dict[str, str]:
        """pg_dump / psql コマンド実行用に DATABASE_URL から接続パラメータを抽出する。"""
        parsed = urlparse(settings.DATABASE_URL)
        return {
            "user": parsed.username or "manual_user",
            "password": parsed.password or "",
            "host": parsed.hostname or "db",
            "port": str(parsed.port or 5432),
            "dbname": (parsed.path or "/manual_db").lstrip("/"),
        }

    @staticmethod
    def _sql_literal(value: Any) -> str:
        if value is None:
            return "NULL"
        if isinstance(value, bool):
            return "TRUE" if value else "FALSE"
        if isinstance(value, (int, float)):
            return str(value)
        if isinstance(value, datetime):
            return "'" + value.isoformat(sep=" ") + "'"
        escaped = str(value).replace("'", "''")
        return f"'{escaped}'"

    @staticmethod
    def _generate_sql_dump_via_sqlalchemy(db: Session, output_sql_path: str) -> None:
        """
        pg_dump と PostgreSQL サーバー間のバージョン不一致時にも確実に動作するフォールバックとして、
        psql 完全互換の SQL ダンプファイルを出力する。
        """
        manuals: List[Manual] = db.query(Manual).order_by(Manual.id.asc()).all()
        images: List[ManualImage] = db.query(ManualImage).order_by(ManualImage.id.asc()).all()
        revisions: List[ManualRevision] = db.query(ManualRevision).order_by(ManualRevision.id.asc()).all()
        ai_models: List[AiModel] = db.query(AiModel).order_by(AiModel.sort_order.asc(), AiModel.id.asc()).all()

        lines: List[str] = [
            "--",
            "-- ManualAI v3 PostgreSQL Database Dump",
            f"-- Generated at: {datetime.now(timezone.utc).isoformat()}",
            "--",
            "SET statement_timeout = 0;",
            "SET client_encoding = 'UTF8';",
            "SET standard_conforming_strings = on;",
            "",
            "CREATE TABLE IF NOT EXISTS public.manuals (",
            "    id SERIAL PRIMARY KEY,",
            "    title VARCHAR NOT NULL,",
            "    content TEXT,",
            "    video_path VARCHAR,",
            "    category VARCHAR DEFAULT '業務手順',",
            "    tags VARCHAR DEFAULT '',",
            "    status VARCHAR DEFAULT 'published',",
            "    is_favorite BOOLEAN DEFAULT FALSE,",
            "    template_type VARCHAR DEFAULT 'standard',",
            "    created_at TIMESTAMP WITHOUT TIME ZONE,",
            "    updated_at TIMESTAMP WITHOUT TIME ZONE",
            ");",
            "",
            "CREATE TABLE IF NOT EXISTS public.manual_images (",
            "    id SERIAL PRIMARY KEY,",
            "    manual_id INTEGER NOT NULL REFERENCES public.manuals(id) ON DELETE CASCADE,",
            "    image_path VARCHAR NOT NULL,",
            "    timestamp DOUBLE PRECISION,",
            "    description VARCHAR,",
            "    image_type VARCHAR DEFAULT 'extracted',",
            "    sort_order INTEGER DEFAULT 0,",
            "    created_at TIMESTAMP WITHOUT TIME ZONE",
            ");",
            "",
            "CREATE TABLE IF NOT EXISTS public.manual_revisions (",
            "    id SERIAL PRIMARY KEY,",
            "    manual_id INTEGER NOT NULL REFERENCES public.manuals(id) ON DELETE CASCADE,",
            "    title VARCHAR NOT NULL,",
            "    content TEXT,",
            "    change_summary VARCHAR DEFAULT '手動保存',",
            "    created_at TIMESTAMP WITHOUT TIME ZONE",
            ");",
            "",
            "-- 既存データをクリアしてバックアップ時点の状態へ完全復元する",
            "TRUNCATE TABLE public.manual_revisions, public.manual_images, public.manuals RESTART IDENTITY CASCADE;",
            "",
        ]

        max_manual_id = 0
        for m in manuals:
            if m.id > max_manual_id:
                max_manual_id = m.id
            lines.append(
                "INSERT INTO public.manuals (id, title, content, video_path, category, tags, status, is_favorite, template_type, created_at, updated_at) VALUES ("
                f"{BackupService._sql_literal(m.id)}, "
                f"{BackupService._sql_literal(m.title)}, "
                f"{BackupService._sql_literal(m.content)}, "
                f"{BackupService._sql_literal(m.video_path)}, "
                f"{BackupService._sql_literal(getattr(m, 'category', '業務手順'))}, "
                f"{BackupService._sql_literal(getattr(m, 'tags', ''))}, "
                f"{BackupService._sql_literal(getattr(m, 'status', 'published'))}, "
                f"{BackupService._sql_literal(bool(getattr(m, 'is_favorite', False)))}, "
                f"{BackupService._sql_literal(getattr(m, 'template_type', 'standard'))}, "
                f"{BackupService._sql_literal(m.created_at)}, "
                f"{BackupService._sql_literal(m.updated_at)}"
                ");"
            )

        lines.append("")
        max_image_id = 0
        for img in images:
            if img.id > max_image_id:
                max_image_id = img.id
            lines.append(
                "INSERT INTO public.manual_images (id, manual_id, image_path, timestamp, description, image_type, sort_order, created_at) VALUES ("
                f"{BackupService._sql_literal(img.id)}, "
                f"{BackupService._sql_literal(img.manual_id)}, "
                f"{BackupService._sql_literal(img.image_path)}, "
                f"{BackupService._sql_literal(img.timestamp)}, "
                f"{BackupService._sql_literal(img.description)}, "
                f"{BackupService._sql_literal(img.image_type)}, "
                f"{BackupService._sql_literal(getattr(img, 'sort_order', 0))}, "
                f"{BackupService._sql_literal(img.created_at)}"
                ");"
            )

        lines.append("")
        max_revision_id = 0
        for rev in revisions:
            if rev.id > max_revision_id:
                max_revision_id = rev.id
            lines.append(
                "INSERT INTO public.manual_revisions (id, manual_id, title, content, change_summary, created_at) VALUES ("
                f"{BackupService._sql_literal(rev.id)}, "
                f"{BackupService._sql_literal(rev.manual_id)}, "
                f"{BackupService._sql_literal(rev.title)}, "
                f"{BackupService._sql_literal(rev.content)}, "
                f"{BackupService._sql_literal(rev.change_summary)}, "
                f"{BackupService._sql_literal(rev.created_at)}"
                ");"
            )

        lines.append("")
        if max_manual_id > 0:
            lines.append(f"SELECT pg_catalog.setval(pg_get_serial_sequence('public.manuals', 'id'), {max_manual_id}, true);")
        else:
            lines.append("SELECT pg_catalog.setval(pg_get_serial_sequence('public.manuals', 'id'), 1, false);")

        if max_image_id > 0:
            lines.append(f"SELECT pg_catalog.setval(pg_get_serial_sequence('public.manual_images', 'id'), {max_image_id}, true);")
        else:
            lines.append("SELECT pg_catalog.setval(pg_get_serial_sequence('public.manual_images', 'id'), 1, false);")

        if max_revision_id > 0:
            lines.append(f"SELECT pg_catalog.setval(pg_get_serial_sequence('public.manual_revisions', 'id'), {max_revision_id}, true);")
        else:
            lines.append("SELECT pg_catalog.setval(pg_get_serial_sequence('public.manual_revisions', 'id'), 1, false);")

        if ai_models:
            lines.extend([
                "",
                "CREATE TABLE IF NOT EXISTS public.ai_models (",
                "    id VARCHAR PRIMARY KEY,",
                "    name VARCHAR NOT NULL,",
                "    description TEXT,",
                "    is_enabled BOOLEAN NOT NULL DEFAULT FALSE,",
                "    sort_order INTEGER NOT NULL DEFAULT 0,",
                "    updated_at TIMESTAMP WITHOUT TIME ZONE",
                ");",
                "TRUNCATE TABLE public.ai_models;",
            ])
            for am in ai_models:
                lines.append(
                    "INSERT INTO public.ai_models (id, name, description, is_enabled, sort_order, updated_at) VALUES ("
                    f"{BackupService._sql_literal(am.id)}, "
                    f"{BackupService._sql_literal(am.name)}, "
                    f"{BackupService._sql_literal(am.description)}, "
                    f"{BackupService._sql_literal(bool(am.is_enabled))}, "
                    f"{BackupService._sql_literal(am.sort_order or 0)}, "
                    f"{BackupService._sql_literal(am.updated_at)}"
                    ");"
                )

        lines.append("")

        with open(output_sql_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    @staticmethod
    def _sanitize_sql_dump_file(sql_path: str) -> None:
        """
        1) pg_dump 17 が出力する PostgreSQL 17 固有のパラメータ (SET transaction_timeout) や
           メタコマンド (\\restrict / \\unrestrict) を除去する。
        2) 旧バージョン（v1/v2）で作成されたダンプには v3 で新設された manual_revisions テーブルの
           DROP 文が含まれていないため、manuals_pkey 削除時に外部キー依存エラーが発生するのを防ぐ目的で、
           先頭に派生テーブルの事前削除（DROP TABLE IF EXISTS public.manual_revisions CASCADE;）を補完し、
           各 DROP CONSTRAINT / DROP TABLE / DROP SEQUENCE 文にも CASCADE を付与する。
        """
        if not os.path.isfile(sql_path):
            return
        with open(sql_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()

        cleaned: List[str] = []
        has_pre_drop_revisions = False
        drop_stmt_pattern = re.compile(
            r"^(?:ALTER\s+TABLE\s+.*?\s+DROP\s+CONSTRAINT\s+|DROP\s+(?:TABLE|SEQUENCE|INDEX)\s+)",
            flags=re.IGNORECASE,
        )
        cascade_suffix_pattern = re.compile(r"\bCASCADE\s*;\s*$", flags=re.IGNORECASE)

        for line in lines:
            stripped = line.strip()
            if (
                stripped.startswith("SET transaction_timeout")
                or stripped.startswith("\\restrict")
                or stripped.startswith("\\unrestrict")
            ):
                continue

            if stripped.upper() == "DROP TABLE IF EXISTS PUBLIC.MANUAL_REVISIONS CASCADE;":
                has_pre_drop_revisions = True

            # DROP CONSTRAINT / DROP TABLE 等で他オブジェクト依存エラーが起きないよう CASCADE を補完する
            if drop_stmt_pattern.match(stripped) and stripped.endswith(";") and not cascade_suffix_pattern.search(stripped):
                line = re.sub(r";\s*$", " CASCADE;", line)

            cleaned.append(line)

        if not has_pre_drop_revisions:
            # v1/v2 ダンプには manual_revisions の DROP / TRUNCATE が含まれないため、
            # 外部キー依存の解消およびリストア前の古いリビジョン残存防止として先頭で確実に削除する
            cleaned.insert(0, "DROP TABLE IF EXISTS public.manual_revisions CASCADE;")

        with open(sql_path, "w", encoding="utf-8") as f:
            f.write("\n".join(cleaned) + "\n")

    @staticmethod
    def _dump_database(db: Session, output_sql_path: str) -> None:
        conn_info = BackupService._parse_database_connection_info()
        env = os.environ.copy()
        env["PGPASSWORD"] = conn_info["password"]

        if shutil.which("pg_dump"):
            try:
                cmd = [
                    "pg_dump",
                    "-h", conn_info["host"],
                    "-p", conn_info["port"],
                    "-U", conn_info["user"],
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--no-privileges",
                    "--inserts",
                    "-f", output_sql_path,
                    conn_info["dbname"],
                ]
                result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
                if result.returncode == 0 and os.path.exists(output_sql_path) and os.path.getsize(output_sql_path) > 0:
                    BackupService._sanitize_sql_dump_file(output_sql_path)
                    return
            except Exception as pg_err:
                print(f"Notice: pg_dump execution skipped/fell back to SQLAlchemy dump ({pg_err})")

        BackupService._generate_sql_dump_via_sqlalchemy(db, output_sql_path)

    @staticmethod
    def create_backup(db: Session) -> Dict[str, Any]:
        backup_dir = BackupService.ensure_backup_directory()
        now_jst = datetime.now(JST)
        timestamp_str = now_jst.strftime("%Y%m%d_%H%M%S")
        archive_filename = f"backup_{timestamp_str}.tar.gz"

        counter = 1
        while os.path.exists(os.path.join(backup_dir, archive_filename)):
            archive_filename = f"backup_{timestamp_str}_{counter}.tar.gz"
            counter += 1

        final_archive_path = os.path.join(backup_dir, archive_filename)
        temp_archive_path = os.path.join(backup_dir, f".tmp_{archive_filename}")

        try:
            with tempfile.TemporaryDirectory(prefix="manual_backup_") as stage_dir:
                sql_dump_path = os.path.join(stage_dir, "db_dump.sql")
                BackupService._dump_database(db, sql_dump_path)

                stage_media_dir = os.path.join(stage_dir, "media")
                stage_videos_dir = os.path.join(stage_media_dir, "videos")
                stage_images_dir = os.path.join(stage_media_dir, "images")
                os.makedirs(stage_videos_dir, exist_ok=True)
                os.makedirs(stage_images_dir, exist_ok=True)

                src_videos_dir = os.path.join(settings.MEDIA_DIR, "videos")
                src_images_dir = os.path.join(settings.MEDIA_DIR, "images")

                video_count = 0
                if os.path.isdir(src_videos_dir):
                    for entry in os.listdir(src_videos_dir):
                        src_file = os.path.join(src_videos_dir, entry)
                        if os.path.isfile(src_file) and not entry.startswith("."):
                            shutil.copy2(src_file, os.path.join(stage_videos_dir, entry))
                            video_count += 1

                image_count = 0
                if os.path.isdir(src_images_dir):
                    for entry in os.listdir(src_images_dir):
                        src_file = os.path.join(src_images_dir, entry)
                        if os.path.isfile(src_file) and not entry.startswith("."):
                            shutil.copy2(src_file, os.path.join(stage_images_dir, entry))
                            image_count += 1

                manual_count = db.query(Manual).count()

                meta_data = {
                    "version": "3.0",
                    "filename": archive_filename,
                    "created_at": now_jst.isoformat(timespec="seconds"),
                    "manual_count": manual_count,
                    "video_count": video_count,
                    "image_count": image_count,
                    "source": "web_ui",
                }
                meta_path = os.path.join(stage_dir, "backup_meta.json")
                with open(meta_path, "w", encoding="utf-8") as mf:
                    json.dump(meta_data, mf, ensure_ascii=False, indent=2)

                with tarfile.open(temp_archive_path, "w:gz") as tar:
                    tar.add(meta_path, arcname="backup_meta.json")
                    tar.add(sql_dump_path, arcname="db_dump.sql")
                    tar.add(stage_media_dir, arcname="media")

            os.replace(temp_archive_path, final_archive_path)
            size_bytes = os.path.getsize(final_archive_path)

            return {
                "filename": archive_filename,
                "size_bytes": size_bytes,
                "created_at": meta_data["created_at"],
                "manual_count": manual_count,
                "video_count": video_count,
                "image_count": image_count,
                "source": "web_ui",
            }
        except Exception as e:
            if os.path.exists(temp_archive_path):
                try:
                    os.remove(temp_archive_path)
                except OSError:
                    pass
            raise RuntimeError(f"バックアップの作成に失敗しました: {str(e)}") from e

    @staticmethod
    def _extract_meta_from_archive(archive_path: str, filename: str) -> Dict[str, Any]:
        stat = os.stat(archive_path)
        fallback_created_at = datetime.fromtimestamp(stat.st_mtime, tz=JST).isoformat(timespec="seconds")
        default_meta = {
            "filename": filename,
            "size_bytes": stat.st_size,
            "created_at": fallback_created_at,
            "manual_count": None,
            "video_count": None,
            "image_count": None,
            "source": "unknown",
        }

        try:
            with tarfile.open(archive_path, "r:gz") as tar:
                checked_entries = 0
                for member in tar:
                    checked_entries += 1
                    norm_name = member.name.lstrip("./")
                    if norm_name == "backup_meta.json":
                        extracted = tar.extractfile(member)
                        if extracted:
                            raw = json.loads(extracted.read().decode("utf-8"))
                            return {
                                "filename": filename,
                                "size_bytes": stat.st_size,
                                "created_at": raw.get("created_at") or fallback_created_at,
                                "manual_count": raw.get("manual_count"),
                                "video_count": raw.get("video_count"),
                                "image_count": raw.get("image_count"),
                                "source": raw.get("source", "cli_script"),
                            }
                    if checked_entries >= 5:
                        break
        except Exception as e:
            print(f"Warning: Could not read backup_meta.json from {filename}: {e}")

        return default_meta

    @staticmethod
    def list_backups() -> List[Dict[str, Any]]:
        backup_dir = BackupService.ensure_backup_directory()
        items: List[Dict[str, Any]] = []

        for entry in os.listdir(backup_dir):
            if entry.startswith(".") or not entry.endswith(".tar.gz"):
                continue
            full_path = os.path.join(backup_dir, entry)
            if not os.path.isfile(full_path):
                continue
            items.append(BackupService._extract_meta_from_archive(full_path, entry))

        items.sort(key=lambda x: x["created_at"], reverse=True)
        return items

    @staticmethod
    def delete_backup(filename: str) -> None:
        archive_path = BackupService.get_backup_file_path(filename)
        os.remove(archive_path)

    @staticmethod
    def _safe_extract_tar(tar: tarfile.TarFile, target_dir: str) -> None:
        abs_target_dir = os.path.abspath(target_dir)
        safe_members = []
        for member in tar.getmembers():
            member_path = os.path.abspath(os.path.join(abs_target_dir, member.name))
            if not (member_path == abs_target_dir or member_path.startswith(abs_target_dir + os.sep)):
                raise ValueError(f"アーカイブ内に不正なパスが含まれています: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"セキュリティ保護のためシンボリックリンクを含むアーカイブは復元できません: {member.name}")
            safe_members.append(member)

        tar.extractall(path=abs_target_dir, members=safe_members)

    @staticmethod
    def _restore_database_from_sql_file(sql_dump_path: str) -> None:
        engine.dispose()
        BackupService._sanitize_sql_dump_file(sql_dump_path)

        conn_info = BackupService._parse_database_connection_info()
        env = os.environ.copy()
        env["PGPASSWORD"] = conn_info["password"]

        if shutil.which("psql"):
            terminate_sql = (
                f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                f"WHERE datname = '{conn_info['dbname']}' AND pid <> pg_backend_pid();"
            )
            subprocess.run(
                [
                    "psql",
                    "-h", conn_info["host"],
                    "-p", conn_info["port"],
                    "-U", conn_info["user"],
                    "-d", "postgres",
                    "-c", terminate_sql,
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

            restore_cmd = [
                "psql",
                "-v", "ON_ERROR_STOP=1",
                "-h", conn_info["host"],
                "-p", conn_info["port"],
                "-U", conn_info["user"],
                "-d", conn_info["dbname"],
                "-f", sql_dump_path,
            ]
            result = subprocess.run(restore_cmd, env=env, capture_output=True, text=True, timeout=180)
            if result.returncode != 0:
                raise RuntimeError(f"DBリストア中にエラーが発生しました: {result.stderr.strip()}")
            return

        with open(sql_dump_path, "r", encoding="utf-8") as f:
            sql_content = f.read()

        filtered_lines = [
            line for line in sql_content.splitlines()
            if not line.strip().startswith("\\")
        ]
        clean_sql = "\n".join(filtered_lines)

        raw_conn = engine.raw_connection()
        try:
            cursor = raw_conn.cursor()
            cursor.execute(clean_sql)
            raw_conn.commit()
            cursor.close()
        except Exception as db_err:
            raw_conn.rollback()
            raise RuntimeError(f"データベース復元エラー: {str(db_err)}") from db_err
        finally:
            raw_conn.close()

    @staticmethod
    def restore_from_archive_path(archive_path: str) -> Dict[str, Any]:
        if not os.path.isfile(archive_path):
            raise FileNotFoundError("指定されたバックアップファイルが存在しません。")

        try:
            with tempfile.TemporaryDirectory(prefix="manual_restore_") as extract_dir:
                try:
                    with tarfile.open(archive_path, "r:gz") as tar:
                        BackupService._safe_extract_tar(tar, extract_dir)
                except tarfile.TarError as te:
                    raise ValueError(f"アーカイブファイルが破損しているか、有効な .tar.gz 形式ではありません: {str(te)}")

                root_candidate = extract_dir
                if not os.path.isfile(os.path.join(root_candidate, "db_dump.sql")):
                    subdirs = [
                        os.path.join(extract_dir, d)
                        for d in os.listdir(extract_dir)
                        if os.path.isdir(os.path.join(extract_dir, d))
                    ]
                    if len(subdirs) == 1 and os.path.isfile(os.path.join(subdirs[0], "db_dump.sql")):
                        root_candidate = subdirs[0]
                    else:
                        raise ValueError("アーカイブ内に db_dump.sql が見つかりません。有効なManualAIバックアップファイルを指定してください。")

                sql_dump_path = os.path.join(root_candidate, "db_dump.sql")

                # 1. データベースの復元
                BackupService._restore_database_from_sql_file(sql_dump_path)

                # 旧バージョン(v1/v2)のバックアップをリストアした場合でもv3テーブル・カラムが揃うようマイグレーションを実行する
                Base.metadata.create_all(bind=engine)
                run_migrations()

                # 2. メディアファイルの復元
                dest_videos_dir = os.path.join(settings.MEDIA_DIR, "videos")
                dest_images_dir = os.path.join(settings.MEDIA_DIR, "images")
                os.makedirs(dest_videos_dir, exist_ok=True)
                os.makedirs(dest_images_dir, exist_ok=True)

                for target_dir in (dest_videos_dir, dest_images_dir):
                    for existing in os.listdir(target_dir):
                        existing_path = os.path.join(target_dir, existing)
                        if os.path.isfile(existing_path) and not existing.startswith("."):
                            os.remove(existing_path)

                extracted_videos_dir = os.path.join(root_candidate, "media", "videos")
                restored_videos = 0
                if os.path.isdir(extracted_videos_dir):
                    for entry in os.listdir(extracted_videos_dir):
                        src_file = os.path.join(extracted_videos_dir, entry)
                        if os.path.isfile(src_file) and not entry.startswith("."):
                            shutil.copy2(src_file, os.path.join(dest_videos_dir, entry))
                            restored_videos += 1

                extracted_images_dir = os.path.join(root_candidate, "media", "images")
                restored_images = 0
                if os.path.isdir(extracted_images_dir):
                    for entry in os.listdir(extracted_images_dir):
                        src_file = os.path.join(extracted_images_dir, entry)
                        if os.path.isfile(src_file) and not entry.startswith("."):
                            shutil.copy2(src_file, os.path.join(dest_images_dir, entry))
                            restored_images += 1

                return {
                    "message": "バックアップからの復元が正常に完了しました。",
                    "restored_videos": restored_videos,
                    "restored_images": restored_images,
                }
        except (ValueError, FileNotFoundError):
            raise
        except Exception as e:
            raise RuntimeError(f"バックアップの復元に失敗しました: {str(e)}") from e
