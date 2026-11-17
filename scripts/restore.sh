#!/usr/bin/env bash
# ==============================================================================
# ManualAI v3 バックアップ復元（リストア）スクリプト (scripts/restore.sh)
# ------------------------------------------------------------------------------
# scripts/backup.sh または Web管理画面で作成したバックアップアーカイブ (.tar.gz) から
# DBデータ・アップロード動画・画像ファイルを復元します（v1/v2アーカイブとも互換）。
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKUP_DIR="${PROJECT_ROOT}/backups"

DB_CONTAINER="manual_creator_v3_db"
BACKEND_CONTAINER="manual_creator_v3_backend"
DB_USER="manual_user"
DB_NAME="manual_db"

AUTO_YES=false
ARCHIVE_ARG=""

for arg in "$@"; do
  case "${arg}" in
    -y|--yes)
      AUTO_YES=true
      ;;
    *)
      ARCHIVE_ARG="${arg}"
      ;;
  esac
done

if [[ -z "${ARCHIVE_ARG}" ]]; then
  echo "使用方法: $0 [-y] <バックアップファイル(.tar.gz)のパス>"
  echo ""
  echo "📂 現在 ./backups/ に保存されているバックアップ一覧:"
  if ls -1t "${BACKUP_DIR}"/backup_*.tar.gz >/dev/null 2>&1; then
    ls -lh "${BACKUP_DIR}"/backup_*.tar.gz | awk '{print "  - " $9 " (" $5 ")"}'
  else
    echo "  (バックアップファイルが見つかりません)"
  fi
  exit 1
fi

if [[ -f "${ARCHIVE_ARG}" ]]; then
  ARCHIVE_PATH="$(cd "$(dirname "${ARCHIVE_ARG}")" && pwd)/$(basename "${ARCHIVE_ARG}")"
elif [[ -f "${BACKUP_DIR}/${ARCHIVE_ARG}" ]]; then
  ARCHIVE_PATH="${BACKUP_DIR}/${ARCHIVE_ARG}"
else
  echo "❌ エラー: 指定されたバックアップファイルが見つかりません: ${ARCHIVE_ARG}" >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
  echo "❌ エラー: DBコンテナ (${DB_CONTAINER}) が起動していません。" >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -q "^${BACKEND_CONTAINER}$"; then
  echo "❌ エラー: バックエンドコンテナ (${BACKEND_CONTAINER}) が起動していません。" >&2
  exit 1
fi

echo "============================================================"
echo " ⚠️  ManualAI v3 バックアップ復元（リストア）確認"
echo "------------------------------------------------------------"
echo " 対象アーカイブ: ${ARCHIVE_PATH}"
echo " ※ 現在のデータベースおよび動画・画像ファイルはバックアップ時点の状態に上書きされます。"
echo "============================================================"

if [[ "${AUTO_YES}" != "true" ]]; then
  read -r -p "本当に復元を実行しますか？ (y/N): " CONFIRM
  if [[ ! "${CONFIRM}" =~ ^[yY]([eE][sS])?$ ]]; then
    echo "復元処理をキャンセルしました。"
    exit 0
  fi
fi

TEMP_EXTRACT_DIR="${BACKUP_DIR}/.restore_$(date +"%Y%m%d_%H%M%S")_$$"
cleanup() {
  rm -rf "${TEMP_EXTRACT_DIR}"
}
trap cleanup EXIT

mkdir -p "${TEMP_EXTRACT_DIR}"

echo "➡️  [1/3] バックアップアーカイブを展開・検証しています..."
tar -xzf "${ARCHIVE_PATH}" -C "${TEMP_EXTRACT_DIR}"

if [[ ! -f "${TEMP_EXTRACT_DIR}/db_dump.sql" ]]; then
  echo "❌ エラー: アーカイブ内に db_dump.sql が含まれていません。有効なバックアップファイルか確認してください。" >&2
  exit 1
fi

echo "➡️  [2/3] データベース (${DB_NAME}) を復元しています..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true

# v1/v2 ダンプには manual_revisions の DROP 文が含まれないため、manuals_pkey 削除時の外部キー依存エラーを防ぐ目的で事前削除する
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -c \
  "DROP TABLE IF EXISTS public.manual_revisions CASCADE;" >/dev/null 2>&1 || true

grep -v -E '^(\\restrict|\\unrestrict|SET transaction_timeout)' "${TEMP_EXTRACT_DIR}/db_dump.sql" | \
  sed -E '/^(ALTER TABLE .* DROP CONSTRAINT|DROP (TABLE|SEQUENCE|INDEX)) / { /CASCADE;[[:space:]]*$/! s/;[[:space:]]*$/ CASCADE;/; }' | \
  docker exec -i "${DB_CONTAINER}" psql -v ON_ERROR_STOP=1 -U "${DB_USER}" -d "${DB_NAME}" >/dev/null

# 旧バージョンからのリストア時にもv3スキーマを自動補完する
docker exec "${BACKEND_CONTAINER}" python -c "from database import engine, Base, run_migrations; import models; Base.metadata.create_all(bind=engine); run_migrations()" >/dev/null 2>&1 || true

echo "➡️  [3/3] 動画・画像メディアファイルを復元しています..."
docker exec "${BACKEND_CONTAINER}" sh -c "mkdir -p /app/media/videos /app/media/images && rm -rf /app/media/videos/* /app/media/images/*"

if [[ -d "${TEMP_EXTRACT_DIR}/media/videos" ]]; then
  docker cp "${TEMP_EXTRACT_DIR}/media/videos/." "${BACKEND_CONTAINER}:/app/media/videos/"
fi

if [[ -d "${TEMP_EXTRACT_DIR}/media/images" ]]; then
  docker cp "${TEMP_EXTRACT_DIR}/media/images/." "${BACKEND_CONTAINER}:/app/media/images/"
fi

echo "============================================================"
echo " ✅ バックアップからの復元が正常に完了しました！"
echo "============================================================"
