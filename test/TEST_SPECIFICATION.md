# ManualAI v3 (Argon Edition) 総合テスト仕様書

* **作成日**: 2026-11-13
* **対象システム**: ManualAI v3 (Argon Edition)
* **対象環境**:
  * Frontend (Angular 18): `http://localhost:4204` (`manual_creator_v3_frontend`)
  * Backend (FastAPI / Python 3.11): `http://localhost:3004` (`manual_creator_v3_backend`)
  * Database (PostgreSQL 16): `localhost:5436` (`manual_creator_v3_db`)

---

## 1. テスト方針・目的

本テスト仕様書は、以下の2つの主目的を達成するために策定された網羅的な検証項目定義書である。

1. **v1 全改訂履歴（v1.0.0 〜 v1.10.0）における過去の不具合・改修ポイントの回帰テスト（デグレ防止検証）**
   * 過去に発生・修正された不具合（動画シークバー引き戻し、HTTP 206 Range配信、画像切り抜き破線の焼き込み、キャッシュ未更新、カーソル位置挿入時のスクロール飛び、PDF/HTMLとプレビューの表示乖離、CORS + Credentials競合、バックアップのJST時刻表記など）が v3 において一切再発していないことを検証する。
2. **v3 新機能および多角的観点（機能・UI/UX・データ整合性・異常系・セキュリティ・境界値・実機Gemini API動画解析）からの総合品質検証**
   * 過去の不具合だけに囚われず、実際の Gemini API を用いたマルチモーダル動画解析 E2E フロー、Pro Canvas エディタ、リビジョン管理、バックアップ互換性、セキュリティ耐性、境界値・エラーハンドリングを包括的にテストする。

---

## 2. テストカテゴリ一覧

| カテゴリID | カテゴリ名称 | 検証対象範囲 | 項目数 |
| :--- | :--- | :--- | :---:: |
| **CAT-01** | インフラ・ネットワーク・CORS・DBマイグレーション検証 | Docker, Port, CORS, PostgreSQL, Migration | 8 |
| **CAT-02** | APIキー管理・暗号化Cookie・Geminiモデル動的制御検証 | `/api/settings/*`, `/api/models`, Header, Modal | 8 |
| **CAT-03** | 動画アップロード・手動作成モード (`skip_ai`)・実Gemini API動画解析検証 | `/api/manuals/upload`, `GeminiService`, `VideoService` | 12 |
| **CAT-04** | 動画ストリーミング (HTTP 206)・シーク制御・静止画切り出し検証 | `/api/media/videos/*`, Video Player, Keyframe Marker | 10 |
| **CAT-05** | 画像管理・超拡大ホバー・Pro Canvas アノテーション編集・即時キャッシュ反映検証 | `ManualEditorComponent` (Canvas), `/api/manuals/{id}/images/*` | 13 |
| **CAT-06** | Markdownエディタ・書式ツールバー・カーソル挿入・AI補正・リビジョン履歴検証 | Editor, TOC, Callouts, `/refine`, `/revisions` | 13 |
| **CAT-07** | PDF / HTML / Markdown エクスポート・プレビュー完全一致・改ページ制御検証 | `PdfService`, `/pdf`, `/html`, `/markdown` | 10 |
| **CAT-08** | ダッシュボード・KPI統計・検索/フィルタ・お気に入り・複製機能検証 | `DashboardComponent`, `/api/stats/summary`, `/duplicate` | 8 |
| **CAT-09** | バックアップ・リストア（Web UI & CLIスクリプト）・JST時刻・上位互換検証 | `BackupService`, `backup.sh`, `restore.sh` | 9 |
| **CAT-10** | UI/UX・テーマ切替・レスポンシブ・文言規約・セキュリティ・境界値/異常系検証 | Global UI, Security, Error Handling, Edge Cases | 11 |
| **合計** | | | **102項目** |

---

## 3. 詳細テスト項目

### CAT-01: インフラ・ネットワーク・CORS・DBマイグレーション検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-01-01** | v1.0.0 (`a0755d6`) | コンテナ稼働・0.0.0.0ポートバインド確認 | `docker compose ps` およびポートリスニング状態を確認する | `4204->4200`, `3004->8000`, `5436->5432` が `0.0.0.0` でバインドされ、v1 (`4202`) / v2 (`4203`) と競合せず正常稼働していること | | [x] PASS |
| **TC-01-02** | v1.0.0 (`3baac90`) | 動的ホスト名によるバックエンドURL解決 | `api.service.ts` の `baseUrl` ロジックおよびメディアURL生成を確認する | `localhost` 固定ではなく `window.location.hostname:3004` を動的に参照し、外部IPアクセス時にも通信が成立する実装であること | | [x] PASS |
| **TC-01-03** | v1.7.1 (`24caafa`) | CORS + `withCredentials: true` 共存検証 | `Origin: http://localhost:4204` や別オリジンヘッダーを付与して API に `OPTIONS` / `GET` リクエストを送信する | `access-control-allow-credentials: true` とともにリクエスト元 `Origin` がエコーバックされ、ワイルドカード `*` との競合エラーが起きないこと | | [x] PASS |
| **TC-01-04** | v1.7.1 (`24caafa`) | 設定デフォルト値 (`DATABASE_URL`, `SECRET_KEY`) | `.env` 未設定または最小構成での `config.py` の読み込み動作を確認する | デフォルト接続先や `SECRET_KEY` が安全にフォールバック設定され、起動時クラッシュが発生しないこと | | [x] PASS |
| **TC-01-05** | v1.5.0 (`1e29fa1`) | DB自動マイグレーション (`run_migrations`) の冪等性 | バックエンド再起動時に `run_migrations()` が実行された際のDBスキーマ・ログを確認する | `manuals`（`category`, `tags`, `status`, `is_favorite`, `template_type`）、`manual_images`（`image_type`, `sort_order`, `timestamp NULL許容`）、`manual_revisions` テーブルがエラーなく維持・構成されること | | [x] PASS |
| **TC-01-06** | v1.5.0 (`1e29fa1`) | 旧v1テーブル構造からの自動カラム追加検証 | v3新カラムが存在しない状態を想定した `ALTER TABLE` 分岐ロジックの健全性を確認する | 既存レコードを保持したまま不足カラムにデフォルト値が設定され、データ欠損が発生しないこと | | [x] PASS |
| **TC-01-07** | v1.0.0 (`a185f18`) | フロントエンド TypeScript / Angular ビルド検証 | コンテナ内の Angular コンパイラ出力ログを検査する | `TS2532` 等の型エラーやテンプレートバインディングエラーが 0 件でバンドル生成が完了していること | | [x] PASS |
| **TC-01-08** | v3.0.0 | バックエンド起動時のエラー・非推奨ログ検査 | `manual_creator_v3_backend` の起動ログを検査する | Traceback や致命的エラーが存在せず、`Application startup complete.` が記録されていること | | [x] PASS |

---

### CAT-02: APIキー管理・暗号化Cookie・Geminiモデル動的制御検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-02-01** | v1.7.0 (`dd63563`) | APIキー初期ステータス取得 | `GET /api/settings/api-keys` および `GET /api/settings/api-key` を呼び出す | 環境変数フォールバック状態（`using_fallback`）、マスク済みキー（`AIza...`）、登録キー一覧が正常に返却されること | | [x] PASS |
| **TC-02-02** | v1.7.0 (`dd63563`) | 複数APIキーのラベル付き登録 & 暗号化HttpOnly Cookie保存 | `POST /api/settings/api-keys` で複数のキー（例:「検証用キー1」「検証用キー2」）を登録し、`Set-Cookie` ヘッダーを確認する | レスポンスの `Set-Cookie: gemini_api_keys_v2=...` が `HttpOnly` かつ Fernet (AES-128) 暗号化トークンとなっており、平文のAPIキーがCookieやレスポンスに含まれないこと | | [x] PASS |
| **TC-02-03** | v1.7.0 (`dd63563`) | アクティブAPIキーのワンクリック切り替え | `PUT /api/settings/api-keys/active` でアクティブキーIDを切り替える | 指定したIDのキーが `is_active: true` になり、`active_label` が即座に更新されること | | [x] PASS |
| **TC-02-04** | v1.7.0 (`dd63563`) | 登録済みAPIキーの個別削除とフォールバック遷移 | `DELETE /api/settings/api-keys/{id}` でキーを削除する | 対象キーが削除され、全キー削除時には環境変数キー（存在する場合）へ安全にフォールバックすること | | [x] PASS |
| **TC-02-05** | v1.9.0 (`813f37b`) | AIモデル一覧取得と無料/有料プラン属性の確認 | `GET /api/models` を呼び出し、返却されるモデル定義を検証する | `gemini-3.8-flash`, `gemini-4-argon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite`, `gemini-3.1-pro-preview`, `gemini-2.5-flash`, `gemini-2.5-pro` が返却され、`free_tier` / `paid_tier` / `speed_rating` / `quality_rating` が含まれること | | [x] PASS |
| **TC-02-06** | v1.7.0 (`dd63563`) | `ListModels` 連携によるモデル利用可否 (`available`) 動的判定 | 有効なAPIキー設定状態で `GET /api/models` を呼び出す | Gemini `models.list()` と突合され、利用可能なモデルが `available: true`、利用不可モデルが `available: false` として正確に判定されること | | [x] PASS |
| **TC-02-07** | v1.7.0 (`dd63563`) | 無効なAPIキー設定時の `GET /api/models` の安全な挙動 | ダミーの無効なAPIキーをアクティブにして `GET /api/models` を呼び出す | サーバーが 500 クラッシュせず、全モデル `available: false` のリストを正常に 200 OK で返却すること | | [x] PASS |
| **TC-02-08** | v1.9.0 (`813f37b`) | UI上のモデル選択カード・コンボボックスのプラン表記と非活性制御 | 新規作成画面および編集画面のモデル選択UIを確認する | 「無料版: ◯/✕」「有料版: ◯/✕」が表示され、`available: false` のモデルは選択不可（disabled）になり、利用可能なモデルへ自動フォールバックすること | | [x] PASS |

---

### CAT-03: 動画アップロード・手動作成モード (`skip_ai`)・実Gemini API動画解析検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-03-01** | v3.0.0 | アップロード前のローカル動画プレビュー表示 | 新規作成画面で動画ファイルを選択した際の `URL.createObjectURL` プレビュー動作を確認する | サーバー送信前にブラウザ上で即座に動画プレビューと再生時間（秒数）が表示されること | | [x] PASS |
| **TC-03-02** | v1.8.0 (`f5df1ae`) | AIを使わない手動作成モード (`skip_ai=true`) | `POST /api/manuals/upload` に `skip_ai=true` を指定して動画をアップロードする | Gemini API を呼び出さず即座に動画保存と初期テンプレート手順書がDB作成され、リビジョン `#1` が記録されてレスポンスが返ること | | [x] PASS |
| **TC-03-03** | v1.0.0 / v3.0.0 | **【実API検証】** 動画アップロードからのGemini AI手順書自動生成 | テスト用操作動画（MP4）を用いて `POST /api/manuals/upload`（`skip_ai=false`）を実行し、実際に Gemini API で解析を行う | 動画が Gemini Files API にアップロード・解析され、手順書タイトル・構造化Markdown本文・キーフレーム静止画（OpenCV抽出）が自動生成されること | | [x] PASS |
| **TC-03-04** | v1.4.1 (`7a30bbb`) | **【実API検証】** 日本語出力強制プロンプトの検証 | 音声なし動画または英語UIを含む動画を解析させた際の生成結果を確認する | タイトル・見出し・手順解説・画像の説明文（description）がすべて自然な日本語で出力されること | | [x] PASS |
| **TC-03-05** | v3.0.0 | 構成テンプレート別（`standard` / `beginner` / `checklist` / `sop`）生成検証 | テンプレート種別および詳細度（`concise` / `normal` / `detailed`）を指定して生成プロンプト構築・API実行を検証する | 指定したテンプレート（例: `checklist` なら `- [ ]` 記法、`sop` なら目的・適用範囲・手順構成）と詳細度が反映され、`template_type` がDBに保存されること | | [x] PASS |
| **TC-03-06** | v3.0.0 | カテゴリ・タグのAI自動推論と手動指定優先制御 | カテゴリ未指定（`未分類`）時と手動指定時のアップロード動作を比較する | 未指定時はAI推論された `suggested_category` / `suggested_tags` が自動適用され、手動指定時はユーザー指定値が優先されること | | [x] PASS |
| **TC-03-07** | v3.0.0 | **【実API検証】** 手動モード作成後の「既存動画からAI自動生成」 | `skip_ai=true` で作成した手順書に対し、`POST /api/manuals/{id}/generate-from-video` を実行する | 紐付け済み動画からGemini AI解析が実行され、変更前の本文がリビジョン履歴に退避された上で、新しいAI生成本文と抽出静止画が反映されること | | [x] PASS |
| **TC-03-08** | v1.4.1 (`c826661`) | Gemini API 認証エラー (401/403) 時の日本語詳細エラーメッセージ | 無効なAPIキーを用いて動画解析またはAI補正を実行する | 汎用エラーではなく「APIキーが無効、またはアクセス権限がありません...」という具体的な日本語メッセージが返却されること | | [x] PASS |
| **TC-03-09** | v1.4.1 (`c826661`) | Gemini API クォータ制限 (429)・サーバーエラー (500/503)・タイムアウト変換検証 | `GeminiService._translate_gemini_error` に各種例外パターン（429 ResourceExhausted, 503 Unavailable, Timeout, 404 NotFound）を入力して検証する | 全てのエラー種別に対して原因と対処法を明示した日本語メッセージが生成されること | | [x] PASS |
| **TC-03-10** | v1.0.0 | OpenCV キーフレーム自動抽出と画像プレースホルダー置換 | AIが返却した `timestamps` から静止画が抽出され、本文中の `![alt](0)` 等のプレースホルダーが実ファイルパスへ置換されるか確認する | `/app/media/images/` に `.jpg` 画像が生成され、本文中のプレースホルダーが `/api/media/images/manual_{id}_step_{idx}_*.jpg` に正しく置換されること | | [x] PASS |
| **TC-03-11** | v1.0.0 | OpenCV タイムスタンプ境界値クランプ検証（動画尺超過時） | 動画の総再生時間（例: 5.0秒）を超えるタイムスタンプ（例: 99.0秒）や負数（-2.0秒）を指定してフレーム抽出を行う | エラーにならず、動画終端直前または 0.0 秒に自動クランプ補正されて正常にフレーム画像が保存されること | | [x] PASS |
| **TC-03-12** | v3.0.0 | Gemini Files API アップロード一時ファイルの確実なクリーンアップ | 動画解析完了後（成功時および例外発生時）の処理を確認する | `client.files.delete()` が `finally` ブロックで確実に呼び出され、クラウド上に不要な一時動画が残らない設計であること | | [x] PASS |

---

### CAT-04: 動画ストリーミング (HTTP 206)・シーク制御・静止画切り出し検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-04-01** | v1.6.0 (`8552478`) | 動画配信の HTTP Range Requests (`206 Partial Content`) 検証 | `GET /api/media/videos/{filename}` に `Range: bytes=0-1023` ヘッダーを付与してリクエストする | ステータス `206 Partial Content`、`Accept-Ranges: bytes`、`Content-Range: bytes 0-1023/{total}`、`Content-Length: 1024` が正確に返却されること | | [x] PASS |
| **TC-04-02** | v1.6.0 (`8552478`) | Rangeヘッダーなし時の通常動画配信 (`200 OK`) | `Range` ヘッダーなしで `GET /api/media/videos/{filename}` をリクエストする | ステータス `200 OK` および `Accept-Ranges: bytes` ヘッダー付きで全ストリームが返却されること | | [x] PASS |
| **TC-04-03** | v1.6.0 (`0f41798`, `23d27a0`) | シークバー操作時の引き戻し防止ガード検証 | `ManualEditorComponent` の `isUserSeeking` / `isSeekingVideo` / `seekerValue` の状態遷移を検証する | スライダードラッグ中および動画デコード中（`seeking`〜`seeked`）は `timeupdate` による `seekerValue` 上書きがブロックされ、元の再生位置へ引き戻されないこと | | [x] PASS |
| **TC-04-04** | v1.6.0 (`f950d89`) | 動画プレイヤーの二重コントロール解消・見切れ防止 | `manual-editor.component.html` の `<video>` タグおよびカスタムコントロールパネルを確認する | `<video>` タグにネイティブ `controls` 属性を付与せずカスタムコントロールに一本化されており、カード下部のボタン見切れがないこと | | [x] PASS |
| **TC-04-05** | v3.0.0 | 再生速度切替 (`0.5x` 〜 `2.0x`) と精密コマ送り (`±0.2s`, `±1s`, `±5s`) | 編集画面の倍速セレクトおよび精密シークチップの動作を確認する | `playbackRate` が即座に反映され、`skipSeconds(±0.2 / ±1 / ±5)` で動画尺の範囲内（`0` 〜 `videoDuration`）にクランプされて正確にシークすること | | [x] PASS |
| **TC-04-06** | v3.0.0 | タイムライン上の切り出し画像ピンマーカー表示・クリックシーク | 切り出し画像の `timestamp` から算出されるマーカー位置（`getMarkerPositionPercent`）とクリック動作を確認する | `0%`〜`100%` の正確な位置にピンが表示され、クリックすると該当秒数へ即座にシークすること | | [x] PASS |
| **TC-04-07** | v1.0.0 | 任意秒数での手動静止画切り出し (`POST /api/manuals/{id}/extract-frame`) | 指定した秒数（例: `2.5` 秒）で静止画切り出しAPIを呼び出す | 指定秒数のフレームが `.jpg` として抽出・DB保存（`image_type="extracted"`）され、レスポンスとして新しい `ManualImage` が返ること | | [x] PASS |
| **TC-04-08** | v3.0.0 | 「切り出して本文へ挿入」ワンクリック連動 (`extractCurrentFrame(true)`) | `extractCurrentFrame(true)` の動作を確認する | 静止画が一覧に追加されると同時に、Markdownエディタの現在のカーソル位置に `![操作画面 (X.Xs)](url)` が自動挿入されること | | [x] PASS |
| **TC-04-09** | v1.0.0 | 画像サムネイルクリック時の動画タイムスタンプ連動シーク | 切り出し画像（`timestamp` あり）とアップロード画像（`timestamp === null`）をクリックした際の挙動を確認する | 切り出し画像クリック時のみ動画が該当秒数へシークし、アップロード画像クリック時は誤動作しないこと | | [x] PASS |
| **TC-04-10** | v3.0.0 | 動画が存在しない手順書に対するフレーム抽出エラーハンドリング | `video_path` が空または存在しない場合、フレーム抽出APIを呼び出す | サーバークラッシュせず、`400 Bad Request`（動画ファイルが見つかりません）が適切に返却されること | | [x] PASS |

---

### CAT-05: 画像管理・超拡大ホバー・Pro Canvas アノテーション編集・即時キャッシュ反映検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-05-01** | v1.5.0 (`1e29fa1`) | 任意ローカル画像のアップロード追加 (`POST /api/manuals/{id}/upload-image`) | PNG / JPG / WebP 等の画像ファイルをアップロードする | `image_type="uploaded"`, `timestamp=null` で保存され、UI上で「アップロード」バッジ付きで表示されること | | [x] PASS |
| **TC-05-02** | v3.0.0 | 画像の「✓ 本文使用中 / 未使用」バッジ自動判定 | 画像ファイル名が `manual.content` 内に含まれる場合と含まれない場合の `isImageUsedInContent(img)` を確認する | 本文中で参照されている画像は緑色の「✓ 本文使用中」、未参照の画像は「未使用」と正確に表示されること | | [x] PASS |
| **TC-05-03** | v3.0.0 | 画像キャプション（説明文）のインライン編集・保存 | `PATCH /api/manuals/{id}/images/{image_id}` を呼び出して `description` と `sort_order` を更新する | DB上の画像メタ情報が更新され、再読み込み後も変更したキャプションが保持されていること | | [x] PASS |
| **TC-05-04** | v1.6.0 (`b184077`, `c62e88e`) | サムネイル右上アイコン (🔍) ホバー時の 90vw/88vh 超拡大プレビュー | サムネイル右上の `.hover-preview-trigger` と `.image-hover-popover` の構成・CSSを検証する | サムネイル全体ではなく右上マークのホバー時のみ起動し、`width: 90vw; height: 88vh` のポップオーバー内で画像が `width: 100%; height: 100%; object-fit: contain` で超拡大表示され、`pointer-events: none` によりちらつかないこと | | [x] PASS |
| **TC-05-05** | v1.1.0 (`80502c3`) | Canvas 基本図形描画（四角 `rect`・丸枠 `circle`・矢印 `arrow`）とカラー/線幅変更 | 画像編集モーダルで四角・丸・矢印の描画ロジックを確認する | 選択したカラー（7色）と線幅（2px/4px/8px/12px）で図形が正確に描画され、`historyStack` に記録されること | | [x] PASS |
| **TC-05-06** | v3.0.0 | Pro Canvas 新ツール①：連番スタンプ (`badge`) の自動カウントアップ描画 | `badge` ツール選択時にキャンバスをクリックした際の動作を確認する | クリック位置に白縁付きの丸番号スタンプ（`#1`）が描画され、`badgeNumber` が自動的に `2`, `3` へとインクリメントされること | | [x] PASS |
| **TC-05-07** | v3.0.0 | Pro Canvas 新ツール②：背景付きテキスト注釈 (`text`) の描画 | `text` ツール選択時に任意の文字列を入力してキャンバスをクリックする | どんな背景画像上でも視認できる角丸背景ボックス＋白縁付きのテキスト注釈ラベルがクリック位置に描画されること | | [x] PASS |
| **TC-05-08** | v3.0.0 | Pro Canvas 新ツール③：蛍光ペン (`highlight`) & モザイク処理 (`mosaic`) | `highlight`（半透明矩形）および `mosaic`（10pxブロックピクセル化）のドラッグ描画ロジックを確認する | 蛍光ペンは `globalAlpha = 0.32` で下地を透かして強調し、モザイクは指定領域のピクセルデータをブロック平均化して機密情報を隠蔽できること | | [x] PASS |
| **TC-05-09** | v1.1.0 (`3482c02`) | 画像切り抜き (`crop`) 時のプレビュー青破線焼き込み防止検証 | `crop` ツールで範囲選択後、「選択範囲で切り抜き実行」を押した場合、および押さずにそのまま「画像を保存」または別ツールへ切り替えた場合の動作を確認する | いずれのケースでも、切り抜き前に `historyStack` の直前状態（破線なしクリーン画像）が復元されてから処理されるため、青い破線が保存画像に焼き込まれないこと | | [x] PASS |
| **TC-05-10** | v1.4.0 (`1582a6c`) / v1.4.1 (`8b3a782`) | 画像リサイズ機能（`100%` 元サイズ復元 / `75%` / `50%` 縮小） | `resizeImage(75)`, `resizeImage(50)`, `resizeImage(100)` の動作を確認する | 75%・50%への高品質縮小（`imageSmoothingQuality = 'high'`）ができ、`100%` ボタンで初期解像度（`initialCanvasWidth`/`Height`）へ正確に復元できること | | [x] PASS |
| **TC-05-11** | v3.0.0 | Canvas の Undo（元に戻す）/ Redo（やり直す）/ 初期化リセット | `undoCanvas()`, `redoCanvas()`, `resetCanvas()` のスタック遷移を確認する | Undo で `redoStack` に退避され、Redo で再適用でき、初期化で元画像にリセットされること | | [x] PASS |
| **TC-05-12** | v1.6.0 (`4b3da9d`) | 編集済み画像の上書き保存と 0秒即時キャッシュ更新 (`imageCacheBuster`) | `POST /api/manuals/{id}/images/{image_id}/update` で編集画像を保存した直後のUI状態を確認する | サーバー上の画像ファイルが上書き保存され、`imageCacheBuster` の更新と本文内 `?v=...` クエリの自動置換により、ページリロードなしで0秒でサムネイルとプレビュー画像が最新化されること | | [x] PASS |
| **TC-05-13** | v1.0.0 | 画像の個別削除 (`DELETE /api/manuals/{id}/images/{image_id}`) | 画像を削除し、DBレコードおよびディスク上の画像ファイルを確認する | DBから該当レコードが削除されると同時に、`/app/media/images/` 上の実ファイルも削除されること | | [x] PASS |

---

### CAT-06: Markdownエディタ・書式ツールバー・カーソル挿入・AI補正・リビジョン履歴検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-06-01** | v1.6.0 (`5cad19d`) | 画像・改ページ・書式タグの「現在のカーソル位置」へのピンポイント挿入 | `insertTextAtCursor()` のロジックを検証する | 本文末尾への単純追記ではなく、`textarea.selectionStart` / `selectionEnd` の位置に正確に挿入されること | | [x] PASS |
| **TC-06-02** | v1.6.0 (`750a1c0`) | カーソル位置挿入時のエディタ自動スクロール飛び防止 | `insertTextAtCursor()` 実行前後の `scrollTop` / `scrollLeft` 制御を検証する | `textarea.focus({ preventScroll: true })` と `savedScrollTop` の復元により、長文編集中でもスクロール位置が一切飛ばないこと | | [x] PASS |
| **TC-06-03** | v3.0.0 | クイック書式ツールバー（見出し・太字・箇条書き・チェックリスト・表・コード・コールアウト） | 各書式ボタン（`h2`, `h3`, `bold`, `list`, `checklist`, `table`, `code`, `tip`, `note`, `warning`, `caution`, `pagebreak`）の挿入結果を確認する | 正しいMarkdown記法およびGitHub風コールアウト記法（`> [!TIP]` 等）が挿入されること | | [x] PASS |
| **TC-06-04** | v3.0.0 | リアルタイムプレビューにおけるコールアウトボックス変換表示 | 本文に `> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`, `> [!CAUTION]` を記述した際の `getFormattedContent()` 出力を確認する | 各コールアウトが対応する `.callout-box` HTML構造に変換され、アイコンと色分け付きでプレビュー表示されること | | [x] PASS |
| **TC-06-05** | v1.0.0 (`20427e6`) / v3.0.0 | プレビュー内の画像パス正規化（旧ポート番号・相対パスの自動吸収） | 本文内に `http://localhost:3002/api/media/images/xxx.jpg`（v1ポート）や `/api/media/images/xxx.jpg`、`images/xxx.jpg` が含まれる場合の `getFormattedContent()` を確認する | すべて現在の v3 バックエンドURL（`http://{host}:3004/api/media/images/xxx.jpg?v=...`）へ正規化され、リンク切れなく表示されること | | [x] PASS |
| **TC-06-06** | v3.0.0 | 自動目次アウトライン (`tocItems`) の抽出（コードブロック内コメント除外） | 本文に `# H1`, `## H2`, `### H3`、およびコードブロック ` ``` 
 # コメント 
 ``` ` を含めた際の `tocItems` を検証する | コードブロック内の `#` は誤抽出されず、本文の見出しのみが階層レベル（1〜3）付きで目次リストに抽出されること | | [x] PASS |
| **TC-06-07** | v3.0.0 | リアルタイム文書統計（文字数・ステップ数・画像数・読了目安時間） | 本文編集時の統計バーおよびAPIの算出値を確認する | 文字数、見出しベースのステップ数、登録画像枚数、読了目安時間（分）がリアルタイムに更新されること | | [x] PASS |
| **TC-06-08** | v1.7.0 (`dd63563`) / v3.0.0 | 作業領域拡張トグル & 3つのワークスペースレイアウトモード | `3列標準` (`standard`)、`執筆集中` (`focus-write`)、`メディア集中` (`focus-media`)、および個別パネル開閉ボタンを確認する | 各カラム（メディア・AI補正・プレビュー）の表示/非表示が切り替わり、エディタ領域がフレキシブルに拡張されること | | [x] PASS |
| **TC-06-09** | v3.0.0 | ショートカット保存 (`Cmd/Ctrl + S`) と未保存インジケータ (`isDirty`) | タイトルや本文変更時の `isDirty` 状態と保存完了時の遷移を確認する | 編集時に「● 未保存」バッジが表示され、保存完了時に消灯しトースト通知が表示されること | | [x] PASS |
| **TC-06-10** | v1.3.0 (`b680f0d`) | **【実API検証】** AIアシスタントによる本文ブラッシュアップ (`POST /api/manuals/{id}/refine`) | 既存手順書の本文と画像タグを含む状態で、指示プロンプト（例:「注意点をコールアウトで追加して」）を送信し実Gemini APIで補正を行う | 既存の画像Markdownタグ（`![...](...)`）を一切破損・消失させることなく、指示通りに本文がブラッシュアップされ、自動リビジョンも保存されること | | [x] PASS |
| **TC-06-11** | v3.0.0 | 手順書保存時の自動リビジョンスナップショット作成 | `PUT /api/manuals/{id}` で本文を更新した前後で `GET /api/manuals/{id}/revisions` を確認する | 本文変更時に自動で新しい `ManualRevision` レコードが作成され、変更要約（`change_summary`）と日時が記録されること | | [x] PASS |
| **TC-06-12** | v3.0.0 | バージョン履歴からのワンクリックロールバック (`POST /api/manuals/{id}/revisions/{rev_id}/restore`) | 過去のリビジョンIDを指定して復元APIを実行する | 復元直前の状態も履歴に自動バックアップされた上で、指定した過去バージョンのタイトルと本文へ正確に復元されること | | [x] PASS |
| **TC-06-13** | v3.0.0 | 存在しないリビジョンIDまたは別マニュアルのリビジョン指定時のエラー防御 | 無効な `revision_id` で復元APIを呼び出す | `404 Not Found` が返却され、対象手順書のデータが破壊されないこと | | [x] PASS |

---

### CAT-07: PDF / HTML / Markdown エクスポート・プレビュー完全一致・改ページ制御検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-07-01** | v1.3.0 (`67b889c`) | 書き出しドロップダウンのクリック開閉・外側クリック閉じ・ホバーブリッジ検証 | `.export-dropdown` のクリックトグル、`@HostListener('document:click')`、および `.dropdown-menu::before` のCSSを確認する | ボタンとメニューの隙間でマウスが外れてもメニューが消えず、外側クリックで確実に閉じること | | [x] PASS |
| **TC-07-02** | v1.7.2 (`ab6468b`) | Markdown整形処理 (`_clean_markdown`) と `nl2br` / `sane_lists` 変換検証 | `\r
` 改行、`![alt] (url)` の空白混入、連続改行、ネストリストを含む本文をエクスポート変換する | 改行やリスト構造が崩れず、リアルタイムプレビューと同一のHTML構造に変換されること | | [x] PASS |
| **TC-07-03** | v1.7.2 (`ab6468b`) | 画像パス内のキャッシュクエリ (`?v=...`)・アンカー (`#...`) 除去による確実なファイル解決 | 本文内の画像URLに `?v=1731470000` が付与された状態で PDF / HTML エクスポートを実行する | クエリパラメータがトリム除去されてローカルの `/app/media/images/...` ファイルが正しく特定され、画像欠落が発生しないこと | | [x] PASS |
| **TC-07-04** | v1.6.0 (`799ccc6`) / v1.7.2 (`ab6468b`) | 明示的改ページタグ（`<!-- pagebreak -->` / `[pagebreak]`）のPDF変換検証 | 本文中に `<!-- pagebreak -->` および `[pagebreak]` を挿入して HTML / PDF 生成を行う | 前後に空行を伴う `<div class="page-break"></div>`（CSS `page-break-before: always; break-before: page;`）へ変換され、後続のMarkdownブロック要素を破壊しないこと | | [x] PASS |
| **TC-07-05** | v1.1.0 (`3482c02`) / v1.4.0 (`1582a6c`) | PDF/HTML の画像左寄せ配置 & A4縦幅自動スケーリング (`max-height: 105mm`) | エクスポートされた HTML / PDF の画像スタイルを検査する | `display: block; margin: 16px auto 16px 0;`（左寄せ）かつ `max-height: 105mm; width: auto; object-fit: contain;` が適用されていること | | [x] PASS |
| **TC-07-06** | v3.0.0 | PDF / HTML エクスポートにおけるコールアウトボックス & チェックリスト描画 | `[!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`, `[!CAUTION]` および `- [ ]`, `- [x]` を含む手順書を HTML / PDF 出力する | 5種類のコールアウトが色分けボックスとして出力され、チェックリストが `☐` / `☑` アイコン付きで整形出力されること | | [x] PASS |
| **TC-07-07** | v3.0.0 | PDF / HTML ヘッダーへのカテゴリ・タグバッジ出力 | カテゴリとタグを設定した手順書を HTML / PDF 出力する | ドキュメントヘッダー部にカテゴリバッジと `#タグ` が出力されること | | [x] PASS |
| **TC-07-08** | v1.0.0 (`20427e6`) | スタンドアロン HTML エクスポート (`GET /api/manuals/{id}/html`) の Base64 画像埋め込み | HTML エクスポートを実行し、出力された HTML 内の `<img>` タグを検査する | 全てのローカル画像が `data:image/jpeg;base64,...` (または `image/png`) の Data URI として完全埋め込みされ、単一HTMLファイルのみでオフライン表示できること | | [x] PASS |
| **TC-07-09** | v1.0.0 | WeasyPrint による PDF 生成・配信 (`GET /api/manuals/{id}/pdf`) | PDF エクスポートAPIを呼び出し、レスポンスヘッダーとバイナリ先頭バイトを確認する | `Content-Type: application/pdf` かつ先頭バイトが `%PDF-1.` で始まる有効なPDFファイルが生成・返却されること | | [x] PASS |
| **TC-07-10** | v1.0.0 | Markdown 生データエクスポート (`GET /api/manuals/{id}/markdown`) と日本語ファイル名 (`filename*=UTF-8''`) | 日本語タイトルの手順書で Markdown / HTML / PDF エクスポートを実行する | RFC 5987 準拠の `Content-Disposition: attachment; filename*=UTF-8''...` ヘッダーにより、日本語ファイル名が文字化けせずダウンロードできること | | [x] PASS |

---

### CAT-08: ダッシュボード・KPI統計・検索/フィルタ・お気に入り・複製機能検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-08-01** | v3.0.0 | ダッシュボードKPI統計API (`GET /api/stats/summary`) の正確性 | 手順書の作成・公開ステータス変更・お気に入り変更・画像追加後に `/api/stats/summary` を呼び出す | `total_manuals`, `published_count`, `draft_count`, `review_count`, `favorite_count`, `with_video_count`, `total_images`, `categories` 内訳が実DB状態と完全一致すること | | [x] PASS |
| **TC-08-02** | v3.0.0 | 手順書一覧API (`GET /api/manuals`) の算出メトリクス検証 | 一覧取得時の各要素のフィールドを確認する | `thumbnail_path`（先頭画像）、`image_count`, `step_count`, `reading_time_minutes`, `revision_count` が正確に付与されていること | | [x] PASS |
| **TC-08-03** | v3.0.0 | お気に入りピン留めトグル (`PATCH /api/manuals/{id}/favorite`) とソート優先表示 | お気に入りトグルAPIを実行し、一覧取得順を確認する | `is_favorite` が反転し、一覧取得時にピン留めされた手順書が最上位にソートされること | | [x] PASS |
| **TC-08-04** | v3.0.0 | 手順書のワンクリック複製 (`POST /api/manuals/{id}/duplicate`) | 画像付きの既存手順書に対して複製APIを実行する | タイトルに `(コピー)` が付与された新規手順書が `status="draft"` で作成され、元手順書の全画像ファイルが別ファイルとして物理コピーされて紐付けられること（複製先の画像を編集・削除しても元手順書の画像に影響しないこと） | | [x] PASS |
| **TC-08-05** | v3.0.0 | ダッシュボードの複合フィルタリング（キーワード・カテゴリ・ステータス・タグ・お気に入り） | `DashboardComponent` の `applyFilter()` ロジックを検証する | タイトル/本文/タグ検索、カテゴリ絞り込み、ステータス絞り込み、お気に入りのみ表示、ソート（更新日・作成日・タイトル・読了時間）が正しく機能すること | | [x] PASS |
| **TC-08-06** | v3.0.0 | グリッド表示 / リスト表示の切り替えと状態保持 | ダッシュボードの表示モード切替（`viewMode: 'grid' | 'list'`）を確認する | カード型のグリッド表示と一覧テーブル型のリスト表示を切り替えでき、`localStorage` に設定が保持されること | | [x] PASS |
| **TC-08-07** | v1.1.0 (`2bca076`) | サイドバーの「最近の手順書（最大5件）」クイックアクセス | サイドバー内の `recentManuals` 表示を確認する | 直近作成・更新された最大5件の手順書が表示され、ピン留めアイコンやクリック遷移が機能すること | | [x] PASS |
| **TC-08-08** | v1.0.0 | 手順書の削除と関連メディア・リビジョンのカスケード削除 (`DELETE /api/manuals/{id}`) | 手順書を削除し、DB（`manuals`, `manual_images`, `manual_revisions`）およびディスク上のファイルを確認する | 関連するDBレコードがすべてカスケード削除され、他手順書で共有されていない画像・動画・PDFファイルがクリーンアップされること | | [x] PASS |

---

### CAT-09: バックアップ・リストア（Web UI & CLIスクリプト）・JST時刻・上位互換検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-09-01** | v1.10.0 (`f622e90`, `6324c29`) | Web API からの新規バックアップ作成 (`POST /api/backups`) と日本標準時 (JST) ファイル名検証 | `POST /api/backups` を呼び出し、生成された `.tar.gz` ファイル名と `backup_meta.json` を確認する | ファイル名 `backup_YYYYMMDD_HHMMSS.tar.gz` の日時が UTC ではなく **日本標準時 (JST, UTC+9)** になっており、`manual_count`, `video_count`, `image_count`, `source="web"` が正確に記録されていること | | [x] PASS |
| **TC-09-02** | v1.10.0 (`f622e90`) | アーカイブ内部構造の検証（`backup_meta.json`, `db_dump.sql`, `media/`） | 生成された `.tar.gz` のエントリ順と内容を展開確認する | 先頭エントリに `backup_meta.json` が配置され、`db_dump.sql`（PostgreSQL論理ダンプ）および `media/videos/`, `media/images/` が完全に格納されていること | | [x] PASS |
| **TC-09-03** | v1.10.0 (`f622e90`) | バックアップ一覧取得 (`GET /api/backups`) とアーカイブダウンロード (`GET /api/backups/{filename}/download`) | 一覧APIおよびダウンロードAPIを呼び出す | メタ情報が高速に取得でき、`.tar.gz` アーカイブが `application/gzip` として破損なくダウンロードできること | | [x] PASS |
| **TC-09-04** | v1.10.0 (`f622e90`) | Web API からのサーバー上バックアップ復元 (`POST /api/backups/{filename}/restore`) | バックアップ作成後に手順書を変更・削除し、その後 `/restore` API を実行する | DBデータ（手順書・画像・リビジョン）および `media/videos/`, `media/images/` がバックアップ取得時点の状態へ完全に復元されること | | [x] PASS |
| **TC-09-05** | v1.10.0 (`f622e90`) | アップロードされた `.tar.gz` ファイルからの復元 (`POST /api/backups/restore-upload`) | 手元の `.tar.gz` バックアップファイルを multipart アップロードして復元APIを実行する | アップロードされたアーカイブからDBとメディアが一括復元され、一時ファイルが確実に削除されること | | [x] PASS |
| **TC-09-06** | v1.10.0 (`f622e90`) | CLI シェルスクリプト (`./scripts/backup.sh`) の実行検証 | ホストターミナルから `./scripts/backup.sh` を実行する | `manual_creator_v3_db` / `manual_creator_v3_backend` コンテナと連携して `.tar.gz` アーカイブが `./backups/` に正常作成され、Web UIの一覧にも `source="cli"` として表示されること | | [x] PASS |
| **TC-09-07** | v1.10.0 (`f622e90`) | CLI シェルスクリプト (`./scripts/restore.sh -y <file>`) の実行検証 | ホストターミナルから `./scripts/restore.sh`（一覧表示）および `./scripts/restore.sh -y <archive>`（リストア）を実行する | アクティブDB接続の安全な切断後にリストアとマイグレーション補正が実行され、全データとメディアファイルが正常に復元されること | | [x] PASS |
| **TC-09-08** | v1.10.0 (`f622e90`) | バックアップの削除 (`DELETE /api/backups/{filename}`) | 指定したバックアップファイルをAPI経由で削除する | `./backups/` から対象ファイルが削除されること | | [x] PASS |
| **TC-09-09** | v1.10.0 (`f622e90`) | バックアップAPIのパストラバーサル & Tar Slip 脆弱性防御検証 | 不正なファイル名（`../../etc/passwd` や `invalid.txt`）でのダウンロード/削除/復元、および `../` を含む不正tarアーカイブのアップロードを試みる | `400 Bad Request` で即座に拒否され、ディレクトリ外のファイルアクセスや展開が完全に防止されること | | [x] PASS |

---

### CAT-10: UI/UX・テーマ切替・レスポンシブ・文言規約・セキュリティ・境界値/異常系検証

| ID | 関連v1履歴 | テスト項目 | テスト手順 / 検証内容 | 期待される結果 | 結果 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-10-01** | ユーザー指示 | 「Precision Flow」文言の完全除去確認 | ソースコード・テンプレート・スタイルシート・ドキュメント全体を全文検索する | `Precision Flow` の文字列が 0 件であり、一般的な日本語表記（「AI手順書作成ツール」等）に統一されていること | | [x] PASS |
| **TC-10-02** | v1.1.0 (`2bca076`) | ページタイトル・ブランド表記確認 | `frontend/src/index.html` の `<title>` およびヘッダー/サイドバー表記を確認する | 旧初期状態の「Frontent」等の誤字がなく、`ManualAI v3 — Argon Edition | AI動画手順書作成スタジオ` と正しく表記されていること | | [x] PASS |
| **TC-10-03** | v3.0.0 | ライトモード / ダークモード切替と永続化 (`UiService`) | `uiService.toggleTheme()` の動作と `[data-theme="dark"]` CSS変数の適用を確認する | `<html data-theme="dark">` が切り替わり、`localStorage` (`manual_ai_v3_theme`) に保存されてリロード後も維持されること | | [x] PASS |
| **TC-10-04** | v3.0.0 | サイドバー折りたたみ状態切替と永続化 (`UiService`) | `uiService.toggleSidebar()` の動作を確認する | `.sidebar.collapsed` により幅が `68px` に縮小され、`localStorage` (`manual_ai_v3_sidebar_collapsed`) に保存されること | | [x] PASS |
| **TC-10-05** | v3.0.0 | ノンブロッキング・トースト通知 (`UiService.showToast`) | トースト通知の表示・自動消去・手動クローズ動作を確認する | `success` / `error` / `info` の各トーストが右下に表示され、指定ミリ秒後に自動消去されること | | [x] PASS |
| **TC-10-06** | セキュリティ | メディア配信エンドポイントのディレクトリトラバーサル防止検証 | `GET /api/media/../../backend/main.py` 等のパストラバーサルリクエストを送信する | URL正規化またはファイル不在判定により `404 Not Found` となり、`media/` ディレクトリ外のファイルが一切漏洩しないこと | | [x] PASS |
| **TC-10-07** | 異常系 | 存在しない手順書ID (`999999`) へのアクセス時のエラーハンドリング | `GET / PUT / DELETE / PATCH / POST /api/manuals/999999/*` を呼び出す | すべてのエンドポイントで `404 Not Found` と明確な日本語エラーメッセージが返却されること | | [x] PASS |
| **TC-10-08** | 異常系 | 空プロンプト・空本文でのAI補正 (`POST /api/manuals/{id}/refine`) バリデーション | `instruction=""` または空白のみで `/refine` API を呼び出す | `400 Bad Request`（「修正指示プロンプトを入力してください。」）が返却されること | | [x] PASS |
| **TC-10-09** | 境界値 | 特殊文字・絵文字・HTMLタグ・長文を含む手順書の保存・出力耐性 | タイトルや本文に絵文字（🚀💡⚠️）、HTML特殊文字（`<script>`, `&`, `"`）、テーブル、コードブロックを含めて保存・PDF/HTML出力する | 文字化けやレイアウト崩壊、サーバーエラーが発生せず正常に保存・出力されること | | [x] PASS |
| **TC-10-10** | レスポンシブ | モバイル・タブレット幅（`@media (max-width: 960px)`）でのタブ切替UI | 画面幅 960px 以下での `ManualEditorComponent` の `.mobile-tabs` 動作を確認する | 「編集・メディア」タブと「プレビュー」タブの切り替えボタンが表示され、モバイル幅でも破綻なく操作できること | | [x] PASS |
| **TC-10-11** | 印刷互換性 | ブラウザ印刷 (`@media print`) 時の不要UI非表示制御 | `styles.css` の `@media print` ルールを確認する | サイドバー、トップヘッダー、動画・エディタ列、モーダル、トースト通知（`.no-print`）が非表示となり、プレビュー用紙（`.preview-paper`）のみがクリーンに印刷されること | | [x] PASS |

---

## 4. テスト実施結果サマリー（全 102 / 102 項目 PASS）

### Phase 1: 現行環境における自動総合試験（97項目）
* **実施日**: 2026-11-13
* **検証スクリプト**: [`test/run_tests.py`](./run_tests.py)
* **結果**: **97 / 97 項目 PASS（FAIL: 0件）**

### Phase 2-A: 実Gemini API（無料枠用キー: `gemini-3.5-flash-lite`）を用いたマルチモーダル動画解析・AI補正試験（5項目）
* **実施日**: 2026-11-16
* **検証スクリプト**: [`test/run_live_gemini_tests.py`](./run_live_gemini_tests.py)
* **結果**: **5 / 5 項目 PASS（FAIL: 0件）**
  * **`TC-02-06` [PASS]**: `GET /api/models` にて実APIキーによる `ListModels` 連携および `available` / `free_tier` / `paid_tier` 属性の動的取得を確認。あわせて無料枠キーにおける有料専用モデル（`gemini-4-argon`, `gemini-3.1-pro-preview`）の `429 RESOURCE_EXHAUSTED` 判定と無料枠対応モデル（`gemini-3.5-flash-lite`）の正常稼働を確認。
  * **`TC-03-03` [PASS]**: `POST /api/manuals/upload`（`skip_ai=false`）にてテスト動画を Gemini Files API へアップロード・解析し、タイトル（『二要素認証(2FA)設定手順』）、構造化Markdown本文、推奨タグ（`セキュリティ,2FA,システム設定,二要素認証`）、および OpenCV による3枚のキーフレーム静止画自動抽出・リンク埋め込みが正常に完了することを確認（処理時間 13.3秒）。
  * **`TC-03-04` [PASS]**: 音声なし・英語UIテキストのみの動画（`STEP 1: Open System Settings` 等）を入力とした場合でも、プロンプトの言語制約によりタイトル・本文・全画像キャプション（3件）がすべて自然な日本語で出力されることを確認。
  * **`TC-03-07` [PASS]**: 手動作成モード（`skip_ai=true`）で作成した手順書に対し、`POST /api/manuals/{id}/generate-from-video`（`template_type=checklist`）を実行し、既存動画からのAI自動生成・静止画抽出（3枚）・リビジョン履歴の自動記録（`revision_count=2`）が正常に完了することを確認（処理時間 11.5秒）。
  * **`TC-06-10` [PASS]**: `POST /api/manuals/{id}/refine` にてコールアウト追加・文体統一指示を送信し、本文中に埋め込まれた既存の画像タグ（`/api/media/images/...`）を1件も破損・消失させることなく日本語でブラッシュアップされ、新規リビジョンとして保存されることを確認（処理時間 1.3秒）。

### Phase 2-B: 実Gemini API（有料枠用キー: `gemini-4-argon` v3フラッグシップモデル）を用いたマルチモーダル動画解析・AI補正試験（5項目）
* **実施日**: 2026-11-16
* **検証コマンド**: `python3 test/run_live_gemini_tests.py gemini-4-argon`
* **結果**: **5 / 5 項目 PASS（FAIL: 0件）**
  * **`TC-02-06` [PASS]**: 有料枠用キー（`AQ.Ab8...cjaQ`）での `ListModels` 連携および有料枠専用フラッグシップモデル `gemini-4-argon` のアクティブ利用を確認。
  * **`TC-03-03` [PASS]**: `gemini-4-argon` による動画解析・手順書自動生成（タイトル:『システム設定における二要素認証（2FA）の有効化と保存手順』、推論カテゴリ:『セキュリティ・管理』、推論タグ:『`二要素認証,2FA,セキュリティ設定,システム操作`』、抽出静止画: 3枚）が正常に完了することを確認（処理時間 31.4秒）。
  * **`TC-03-04` [PASS]**: 英語UI・音声なし動画からタイトル・本文・全画像キャプション（3件）が精緻な日本語で生成されることを確認。
  * **`TC-03-07` [PASS]**: 手動モード作成後の既存動画からの `gemini-4-argon` によるAI自動生成（抽出静止画: 3枚、`revision_count=2`）が正常に完了することを確認（処理時間 26.3秒）。
  * **`TC-06-10` [PASS]**: `gemini-4-argon` による `/refine` 本文ブラッシュアップ（既存画像タグ全3件の100%完全保持、`revision_id=35` 記録）が正常に完了することを確認（処理時間 15.6秒）。

---

## 5. 試験過程で検出・改修した不具合および品質改善事項（計6件）

1. **PostgreSQL クライアント/サーバー間のバージョン差異によるダンプ・リストア不整合の修正 (`TC-09-04`, `TC-09-05`, `TC-09-07`)**
   * **事象**: バックエンドコンテナ (`python:3.11-slim` / Debian Trixie) 内の `pg_dump` (v17.11) が生成する `db_dump.sql` に PostgreSQL 17 固有の `SET transaction_timeout = 0;` および `\restrict` / `\unrestrict` メタコマンドが含まれ、DBコンテナ (`postgres:16-alpine`) へのリストア時にエラー終了していた。
   * **対策**: `backend/services/backup_service.py` に `_sanitize_sql_dump_file()` を追加し、ダンプ生成時およびリストア実行時の双方で非互換行を自動除去するよう修正。あわせて `scripts/restore.sh` にも同様のフィルタ処理を実装。
2. **CLIリストア (`scripts/restore.sh`) によるDBセッション強制切断後のコネクションプール自動復旧 (`TC-09-07` → `TC-10-07`)**
   * **事象**: `scripts/restore.sh` 実行時に `pg_terminate_backend()` でDB接続を切断した直後、バックエンドの SQLAlchemy コネクションプール内に切断済みコネクションが残り、直後のAPIリクエストでエラーが発生するケースを確認。
   * **対策**: `backend/database.py` の `create_engine()` に `pool_pre_ping=True` を設定し、切断されたコネクションを自動検知・再接続するよう改善。
3. **AI補正エンドポイント (`POST /api/manuals/{id}/refine`) の空プロンプトバリデーション強化 (`TC-10-08`)**
   * **対策**: `backend/main.py` の `refine_manual()` 先頭にて `req.instruction` の空白チェックを行い、即座に `400 Bad Request` を返却するよう修正。
4. **手順書一覧API (`GET /api/manuals`) における `revision_count` 返却およびエクスポート画像CSS統一 (`TC-07-05`, `TC-08-02`)**
   * **対策**: `backend/schemas.py` (`ManualResponse`) および `backend/main.py` (`_compute_manual_metrics`) で常に `revision_count` を算出・返却するよう統一。また `backend/services/pdf_service.py` の画像スタイルに左寄せ (`margin: 16px auto 16px 0`) と A4 縦幅上限 (`max-height: 105mm`) を明示。
5. **Gemini API 特定モデルの一時的高負荷 (`503 UNAVAILABLE`)・モデル別クォータ制限 (`429`)・旧世代モデル廃止 (`404`) 時の自動フォールバック耐障害制御 (`TC-03-03`, `TC-03-07`, `TC-06-10`)**
   * **対策**: `backend/services/gemini_service.py` に `_generate_content_with_resilience()` を実装し、選択モデルがサーバー側の一時的高負荷（503）やモデル別制限となった際、自動的に代替の稼働モデルへフォールバックして処理を完遂する仕組みを導入。
6. **アップロード時のカテゴリ自動推論判定の改善 (`TC-03-03`, `TC-03-06`)**
   * **対策**: `backend/main.py` の `/api/manuals/upload` において、`category` に `"未分類"` または `"AUTO"` が指定された場合は Gemini が推論した `suggested_category` を自動採用するよう改善。
