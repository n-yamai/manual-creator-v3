#!/usr/bin/env python3
"""
ManualAI v3 (Argon Edition) — Phase 2 実Gemini API 総合検証スクリプト
対象項目: TC-02-06, TC-03-03, TC-03-04, TC-03-07, TC-06-10
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE_URL = "http://localhost:3004"


def http_request(path, method="GET", data=None, headers=None, timeout=180):
    url = f"{BASE_URL}{path}"
    req_headers = headers or {}
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def make_multipart(fields, files):
    boundary = f"----ManualAIV3LiveTest{uuid.uuid4().hex}"
    lines = []
    for k, v in fields.items():
        lines.append(f"--{boundary}".encode())
        lines.append(f'Content-Disposition: form-data; name="{k}"'.encode())
        lines.append(b"")
        lines.append(str(v).encode("utf-8"))
    for field_name, filename, content_type, file_bytes in files:
        lines.append(f"--{boundary}".encode())
        lines.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"'.encode()
        )
        lines.append(f"Content-Type: {content_type}".encode())
        lines.append(b"")
        lines.append(file_bytes)
    lines.append(f"--{boundary}--".encode())
    lines.append(b"")
    body = b"\r\n".join(lines)
    return f"multipart/form-data; boundary={boundary}", body


def generate_english_ui_test_mp4() -> bytes:
    """
    音声なし・英語UIテキストのみの6秒テスト動画(MP4)をバックエンドコンテナ内のOpenCV+ffmpegで生成する。
    (TC-03-03 のキーフレーム抽出検証および TC-03-04 の日本語出力強制プロンプト検証を同時に行うため)
    """
    py_script = (
        "import cv2, numpy as np, subprocess, tempfile, os, sys\n"
        "tmp_raw = tempfile.mktemp(suffix='.mp4')\n"
        "tmp_out = tempfile.mktemp(suffix='.mp4')\n"
        "fourcc = cv2.VideoWriter_fourcc(*'mp4v')\n"
        "out = cv2.VideoWriter(tmp_raw, fourcc, 5.0, (640, 360))\n"
        "scenes = [\n"
        "    ((30, 41, 59), 'STEP 1: Open System Settings', 'Click [Settings] button in top navigation'),\n"
        "    ((20, 83, 45), 'STEP 2: Configure Security 2FA', 'Select [Security] tab and enable Two-Factor Auth'),\n"
        "    ((30, 58, 138), 'STEP 3: Save Configuration', 'Click [Save Changes] to apply settings')\n"
        "]\n"
        "for bg, title, sub in scenes:\n"
        "    for _ in range(10):\n"
        "        frame = np.full((360, 640, 3), bg, dtype=np.uint8)\n"
        "        cv2.rectangle(frame, (30, 40), (610, 320), (255, 255, 255), 2)\n"
        "        cv2.putText(frame, title, (50, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2)\n"
        "        cv2.putText(frame, sub, (50, 210), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 230, 255), 2)\n"
        "        out.write(frame)\n"
        "out.release()\n"
        "subprocess.run(['ffmpeg', '-y', '-i', tmp_raw, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', tmp_out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)\n"
        "with open(tmp_out, 'rb') as f:\n"
        "    data = f.read()\n"
        "os.remove(tmp_raw)\n"
        "os.remove(tmp_out)\n"
        "sys.stdout.buffer.write(data)\n"
    )
    return subprocess.check_output(
        ["docker", "exec", "manual_creator_v3_backend", "python", "-c", py_script]
    )


def contains_japanese(text: str) -> bool:
    """文字列にひらがな・カタカナ・漢字が含まれているか判定する。"""
    return bool(re.search(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]", text or ""))


def main():
    results = {}

    def record(tc_id, passed, detail):
        status = "PASS" if passed else "FAIL"
        results[tc_id] = {"status": status, "detail": detail}
        print(f"[{status}] {tc_id}: {detail}")

    print("=== Phase 2: 実Gemini API 検証開始 ===")

    # 1. APIキー設定状態とモデル一覧の取得 (TC-02-06)
    st_key, _, b_key = http_request("/api/settings/api-keys")
    key_info = json.loads(b_key.decode())
    print(
        f"APIキー状態: using_fallback={key_info.get('using_fallback')}, "
        f"fallback_masked={key_info.get('fallback_masked_key')}"
    )

    st_mod, _, b_mod = http_request("/api/models")
    raw_mod = json.loads(b_mod.decode())
    models_data = raw_mod if isinstance(raw_mod, list) else raw_mod.get("models", [])
    avail_models = [m for m in models_data if m.get("available")]
    unavail_models = [m for m in models_data if not m.get("available")]
    print("モデル一覧判定結果:")
    for m in models_data:
        print(
            f"  - {m['id']}: available={m.get('available')}, "
            f"free_tier={m.get('free_tier')}, paid_tier={m.get('paid_tier')}"
        )

    record(
        "TC-02-06",
        st_mod == 200 and len(avail_models) >= 1 and key_info.get("using_fallback") is True,
        f"ListModels連携動的判定成功 (available={[m['id'] for m in avail_models]}, unavailable={[m['id'] for m in unavail_models]})",
    )

    # コマンドライン引数でモデル指定がある場合はそれを優先、なければ gemini-3.5-flash-lite を選択
    if len(sys.argv) > 1 and sys.argv[1].strip():
        target_model = sys.argv[1].strip()
    else:
        target_model = "gemini-3.5-flash-lite"
        for m in avail_models:
            if m["id"] == "gemini-3.5-flash-lite":
                target_model = m["id"]
                break
        else:
            free_avail = [m["id"] for m in avail_models if m.get("free_tier")]
            if free_avail:
                target_model = free_avail[0]
            elif avail_models:
                target_model = avail_models[0]["id"]

    print(f"\n実APIテストに使用するモデル: {target_model}")

    # テスト用動画(英語UI・音声なし・6秒)を生成
    mp4_bytes = generate_english_ui_test_mp4()
    print(f"テスト用英語UI動画生成完了 ({len(mp4_bytes):,} bytes)")

    # 2. TC-03-03 & TC-03-04: 動画アップロードからのGemini AI手順書自動生成 & 日本語出力強制検証
    ct_up, body_up = make_multipart(
        {
            "title": "",
            "model_name": target_model,
            "skip_ai": "false",
            "template_type": "standard",
            "detail_level": "normal",
            "category": "未分類",
            "tags": "",
            "prompt_instruction": "各ステップの画面操作手順を分かりやすく解説してください。",
        },
        [("file", "english_ui_operation.mp4", "video/mp4", mp4_bytes)],
    )
    print("POST /api/manuals/upload (skip_ai=false) 実行中...")
    t0 = time.time()
    st_up, _, b_up = http_request(
        "/api/manuals/upload",
        method="POST",
        data=body_up,
        headers={"Content-Type": ct_up},
        timeout=300,
    )
    elapsed_up = time.time() - t0

    if st_up != 200:
        err_msg = b_up.decode("utf-8", errors="replace")
        print(f"Upload failed ({st_up}): {err_msg}")
        record("TC-03-03", False, f"status={st_up}, detail={err_msg}")
        record("TC-03-04", False, f"status={st_up}")
        sys.exit(1)

    gen_manual = json.loads(b_up.decode())
    manual_id_1 = gen_manual["id"]
    gen_title = gen_manual.get("title", "")
    gen_content = gen_manual.get("content", "")
    gen_images = gen_manual.get("images", [])
    gen_cat = gen_manual.get("category", "")
    gen_tags = gen_manual.get("tags", "")

    has_media_links = "/api/media/images/" in gen_content and "![image](0)" not in gen_content
    record(
        "TC-03-03",
        st_up == 200 and len(gen_content) > 100 and len(gen_images) >= 1 and has_media_links,
        f"実Gemini API動画解析・手順書自動生成成功 ({elapsed_up:.1f}秒, id={manual_id_1}, title='{gen_title}', 抽出画像={len(gen_images)}枚, 推論カテゴリ='{gen_cat}', タグ='{gen_tags}')",
    )

    all_desc_jp = all(contains_japanese(img.get("description", "")) for img in gen_images)
    record(
        "TC-03-04",
        contains_japanese(gen_title) and contains_japanese(gen_content) and all_desc_jp,
        f"英語UI・音声なし動画からタイトル・本文・全画像キャプション({len(gen_images)}件)が自然な日本語で出力されたことを確認",
    )

    # 3. TC-06-10: AIアシスタントによる本文ブラッシュアップ (/refine) と画像タグ保持検証
    print(f"POST /api/manuals/{manual_id_1}/refine 実行中...")
    orig_image_paths = re.findall(r"/api/media/images/[^\)\s\"']+", gen_content)
    refine_payload = {
        "instruction": "冒頭に『> [!IMPORTANT]\\n> 設定変更前に必ず管理者権限でログインしていることを確認してください。』というコールアウトブロックを追加し、手順の文末を丁寧な『〜します。』調に統一してください。",
        "current_content": gen_content,
        "model_name": target_model,
    }
    t1 = time.time()
    st_ref, _, b_ref = http_request(
        f"/api/manuals/{manual_id_1}/refine",
        method="POST",
        data=json.dumps(refine_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        timeout=180,
    )
    elapsed_ref = time.time() - t1
    if st_ref == 200:
        ref_data = json.loads(b_ref.decode())
        refined_text = ref_data.get("refined_content", "")
        preserved_all_images = all(p in refined_text for p in orig_image_paths)
        record(
            "TC-06-10",
            len(refined_text) > 100
            and preserved_all_images
            and contains_japanese(refined_text)
            and ref_data.get("revision_id") is not None,
            f"実Gemini APIによる本文ブラッシュアップ成功 ({elapsed_ref:.1f}秒, 既存画像タグ全{len(orig_image_paths)}件完全保持={preserved_all_images}, revision_id={ref_data.get('revision_id')})",
        )
    else:
        record("TC-06-10", False, f"status={st_ref}, body={b_ref.decode('utf-8', errors='replace')}")

    # 4. TC-03-07: 手動モード (skip_ai=true) 作成後の「既存動画からAI自動生成」
    print("POST /api/manuals/upload (skip_ai=true) -> POST /generate-from-video 実行中...")
    ct_m2, body_m2 = make_multipart(
        {
            "title": "手動作成からAI生成テスト",
            "model_name": target_model,
            "skip_ai": "true",
            "template_type": "checklist",
            "detail_level": "concise",
        },
        [("file", "manual_to_ai.mp4", "video/mp4", mp4_bytes)],
    )
    st_m2, _, b_m2 = http_request(
        "/api/manuals/upload",
        method="POST",
        data=body_m2,
        headers={"Content-Type": ct_m2},
    )
    m2_obj = json.loads(b_m2.decode())
    manual_id_2 = m2_obj["id"]

    gen_existing_payload = {
        "model_name": target_model,
        "template_type": "checklist",
        "detail_level": "concise",
        "prompt_instruction": "現場確認用のチェックリスト形式で簡潔に出力してください。",
    }
    t2 = time.time()
    st_ge, _, b_ge = http_request(
        f"/api/manuals/{manual_id_2}/generate-from-video",
        method="POST",
        data=json.dumps(gen_existing_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        timeout=300,
    )
    elapsed_ge = time.time() - t2
    if st_ge == 200:
        ge_obj = json.loads(b_ge.decode())
        ge_content = ge_obj.get("content", "")
        ge_images = ge_obj.get("images", [])
        ge_revs = ge_obj.get("revision_count", 0)
        record(
            "TC-03-07",
            len(ge_content) > 80 and len(ge_images) >= 1 and ge_revs >= 2 and contains_japanese(ge_content),
            f"手動モード作成後の既存動画からのAI自動生成成功 ({elapsed_ge:.1f}秒, id={manual_id_2}, 抽出画像={len(ge_images)}枚, revision_count={ge_revs})",
        )
    else:
        record("TC-03-07", False, f"status={st_ge}, body={b_ge.decode('utf-8', errors='replace')}")

    # クリーンアップ: テスト作成した手順書2件を削除
    http_request(f"/api/manuals/{manual_id_1}", method="DELETE")
    http_request(f"/api/manuals/{manual_id_2}", method="DELETE")

    total = len(results)
    passed = sum(1 for v in results.values() if v["status"] == "PASS")
    failed = total - passed
    print("\n============================================================")
    print(f"Phase 2 (実Gemini API検証) 結果: 全 {total} 項目中 PASS={passed}, FAIL={failed}")
    print("============================================================")
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
