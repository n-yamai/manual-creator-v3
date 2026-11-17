#!/usr/bin/env bash
# ==============================================================================
# ManualAI v3 バックアップ取得スクリプト (scripts/backup.sh)
# ------------------------------------------------------------------------------
# アプリケーション破損やデータ消失に備え、DBダンプおよびメディアファイル（動画・画像）を
# Web管理画面と完全互換の単一アーカイブ (.tar.gz) として ./backups/ に保存します。
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKUP_DIR="${PROJECT_ROOT}/backups"

DB_CONTAINER="manual_creator_v3_db"
BACKEND_CONTAINER="manual_creator_v3_backend"
DB_USER="manual_user"
DB_NAME="manual_db"

TIMESTAMP="$(date +"%Y%m%d_%H%M%S")"
CREATED_AT_ISO="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
ARCHIVE_FILENAME="backup_${TIMESTAMP}.tar.gz"
FINAL_ARCHIVE_PATH="${BACKUP_DIR}/${ARCHIVE_FILENAME}"
TEMP_ARCHIVE_PATH="${BACKUP_DIR}/.tmp_${ARCHIVE_FILENAME}"
STAGE_DIR="${BACKUP_DIR}/.stage_${TIMESTAMP}"

cleanup() {
  rm -rf "${STAGE_DIR}" "${TEMP_ARCHIVE_PATH}"
}
trap cleanup EXIT

echo "============================================================"
echo " 📦 ManualAI v3 バックアップ処理を開始します"
echo " 実行日時: $(date +"%Y-%m-%d %H:%M:%S")"
echo "============================================================"

mkdir -p "${BACKUP_DIR}"

if ! docker ps --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
  echo "❌ エラー: DBコンテナ (${DB_CONTAINER}) が起動していません。" >&2
  echo "   docker compose up -d を実行してから再度お試しください。" >&2
  exit 1
fi

if ! docker ps -a --format '{{.Names}}' | grep -q "^${BACKEND_CONTAINER}$"; then
  echo "❌ エラー: バックエンドコンテナ (${BACKEND_CONTAINER}) が存在しません。" >&2
  exit 1
fi

mkdir -p "${STAGE_DIR}/media/videos" "${STAGE_DIR}/media/images"

echo "➡️  [1/3] データベース (${DB_NAME}) のダンプを取得しています..."
docker exec "${DB_CONTAINER}" pg_dump \
  -U "${DB_USER}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --inserts \
  "${DB_NAME}" > "${STAGE_DIR}/db_dump.sql"

MANUAL_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -t -A -c "SELECT COUNT(*) FROM manuals;" 2>/dev/null || echo "0")
MANUAL_COUNT=$(echo "${MANUAL_COUNT}" | tr -d '[:space:]')
if [[ -z "${MANUAL_COUNT}" ]]; then
  MANUAL_COUNT=0
fi

echo "➡️  [2/3] アップロード動画および画像ファイルを収集しています..."
docker cp "${BACKEND_CONTAINER}:/app/media/videos/." "${STAGE_DIR}/media/videos/" 2>/dev/null || true
docker cp "${BACKEND_CONTAINER}:/app/media/images/." "${STAGE_DIR}/media/images/" 2>/dev/null || true

VIDEO_COUNT=$(find "${STAGE_DIR}/media/videos" -type f | wc -l | tr -d '[:space:]')
IMAGE_COUNT=$(find "${STAGE_DIR}/media/images" -type f | wc -l | tr -d '[:space:]')

cat > "${STAGE_DIR}/backup_meta.json" <<EOF
{
  "version": "3.0",
  "filename": "${ARCHIVE_FILENAME}",
  "created_at": "${CREATED_AT_ISO}",
  "manual_count": ${MANUAL_COUNT},
  "video_count": ${VIDEO_COUNT},
  "image_count": ${IMAGE_COUNT},
  "source": "cli_script"
}
EOF

echo "➡️  [3/3] アーカイブファイル (${ARCHIVE_FILENAME}) を圧縮生成しています..."
tar -czf "${TEMP_ARCHIVE_PATH}" -C "${STAGE_DIR}" backup_meta.json db_dump.sql media

mv "${TEMP_ARCHIVE_PATH}" "${FINAL_ARCHIVE_PATH}"
rm -rf "${STAGE_DIR}"

ARCHIVE_SIZE=$(du -h "${FINAL_ARCHIVE_PATH}" | cut -f1)

echo "============================================================"
echo " ✅ バックアップが正常に完了しました！"
echo "------------------------------------------------------------"
echo " 📄 保存ファイル : ${FINAL_ARCHIVE_PATH}"
echo " 💾 ファイル容量 : ${ARCHIVE_SIZE}"
echo " 📚 手順書データ : ${MANUAL_COUNT} 件"
echo " 🎥 動画ファイル : ${VIDEO_COUNT} 件"
echo " 🖼  画像ファイル : ${IMAGE_COUNT} 件"
echo "============================================================"
