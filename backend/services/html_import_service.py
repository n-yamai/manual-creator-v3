import base64
import os
import re
import uuid
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple


@dataclass
class ExtractedEmbeddedImage:
    """HTML内のBase64埋め込み画像から抽出したバイナリとメタ情報。"""
    placeholder: str
    alt: str
    ext: str
    data: bytes


@dataclass
class HtmlImportResult:
    """HTML手順書の逆変換結果（タイトル・メタ情報・Markdown本文・抽出画像リスト）。"""
    title: str
    content: str
    category: str = "業務手順"
    tags: str = ""
    embedded_images: List[ExtractedEmbeddedImage] = field(default_factory=list)


class _ManualHtmlToMarkdownParser(HTMLParser):
    """
    ManualAI が出力した単一 HTML 手順書および一般的な HTML 手順書を
    エディタ編集可能な Markdown テキストへ逆変換する軽量パーサー。
    外部HTMLパーサへの依存を増やさず安全に解析するため標準ライブラリの HTMLParser を使用する。
    """

    CALLOUT_CLASS_MAP = {
        "callout-note": "NOTE",
        "callout-tip": "TIP",
        "callout-important": "IMPORTANT",
        "callout-warning": "WARNING",
        "callout-caution": "CAUTION",
    }

    SKIP_TAGS = {"script", "style", "noscript", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        # メタ情報
        self.doc_title: Optional[str] = None
        self.html_title: Optional[str] = None
        self.first_h1: Optional[str] = None
        self.category: Optional[str] = None
        self.tags: List[str] = []

        # メタ情報収集状態
        self._in_title_tag = False
        self._in_doc_title = False
        self._in_category_badge = False
        self._in_tag_badge = False
        self._meta_buf: List[str] = []

        # 本文領域の検出（ManualAI出力の .manual-content があればその中身のみを対象にする）
        self.has_manual_content_root = False
        self._in_manual_content = False
        self._manual_content_depth = 0
        self._in_body = False

        # スキップ領域（script/style/doc-header/toc-outline-box等）
        self._skip_depth = 0
        self._skip_tags_stack: List[str] = []

        # Markdown出力バッファ
        self._out: List[str] = []
        self.embedded_images: List[ExtractedEmbeddedImage] = []

        # ブロック・インライン状態スタック
        self._in_pre = False
        self._pre_buf: List[str] = []
        self._in_code = False
        self._in_heading: Optional[int] = None
        self._heading_buf: List[str] = []
        self._link_href_stack: List[Optional[str]] = []
        self._list_stack: List[Dict[str, int]] = []  # {"type": "ul"|"ol", "counter": int}
        self._in_li = False
        self._li_is_checklist = False
        self._li_checked = False
        self._li_prefix_emitted = False

        # コールアウト / 引用
        self._callout_type: Optional[str] = None
        self._callout_depth = 0
        self._callout_buf: List[str] = []
        self._in_callout_title = False
        self._blockquote_depth = 0
        self._blockquote_buf: List[str] = []

        # テーブル
        self._in_table = False
        self._table_rows: List[List[str]] = []
        self._current_row: List[str] = []
        self._in_cell = False
        self._cell_buf: List[str] = []

    def _target_buffer(self) -> List[str]:
        if self._in_pre:
            return self._pre_buf
        if self._in_cell:
            return self._cell_buf
        if self._in_heading is not None:
            return self._heading_buf
        if self._callout_type is not None:
            return self._callout_buf
        if self._blockquote_depth > 0:
            return self._blockquote_buf
        return self._out

    def _emit(self, text: str) -> None:
        if not text:
            return
        self._target_buffer().append(text)

    def _should_capture_body(self) -> bool:
        if self._skip_depth > 0:
            return False
        if self.has_manual_content_root:
            return self._in_manual_content
        return self._in_body

    @staticmethod
    def _parse_classes(attrs_dict: Dict[str, Optional[str]]) -> List[str]:
        raw = attrs_dict.get("class") or ""
        return [c.strip() for c in raw.split() if c.strip()]

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        attrs_dict = {k.lower(): v for k, v in attrs}
        classes = self._parse_classes(attrs_dict)

        # <title> の抽出（<head>内であっても取得する）
        if tag == "title":
            self._in_title_tag = True
            self._meta_buf = []
            return

        # <body> の開始
        if tag == "body":
            self._in_body = True
            return

        # ManualAI 出力ヘッダー内のメタ情報抽出
        if tag == "h1" and "doc-title" in classes:
            self._in_doc_title = True
            self._meta_buf = []
        elif tag == "span" and "badge-category" in classes:
            self._in_category_badge = True
            self._meta_buf = []
        elif tag == "span" and "badge-tag" in classes:
            self._in_tag_badge = True
            self._meta_buf = []

        # スキップ対象ブロックの開始（script/style/doc-header/toc-outline-box）
        if tag in self.SKIP_TAGS or "doc-header" in classes or "toc-outline-box" in classes:
            self._skip_depth += 1
            self._skip_tags_stack.append(tag)
            return

        if self._skip_depth > 0:
            if tag not in ("br", "hr", "img", "input", "meta", "link"):
                self._skip_depth += 1
                self._skip_tags_stack.append(tag)
            return

        # ManualAI 出力の .manual-content を検出したら本文ルートとして優先
        if tag == "div" and "manual-content" in classes and not self._in_manual_content:
            self.has_manual_content_root = True
            self._in_manual_content = True
            self._manual_content_depth = 1
            self._out = []
            return

        if self._in_manual_content and tag == "div":
            self._manual_content_depth += 1

        if not self._should_capture_body():
            return

        # 改ページ要素の逆変換
        if tag == "div" and "page-break" in classes:
            self._emit("\n\n<!-- pagebreak -->\n\n")
            return

        # コールアウトボックスの開始
        if tag == "div" and ("callout" in classes or "callout-box" in classes) and self._callout_type is None:
            detected_type = "NOTE"
            for cls_name, ctype in self.CALLOUT_CLASS_MAP.items():
                if cls_name in classes:
                    detected_type = ctype
                    break
            self._callout_type = detected_type
            self._callout_depth = 1
            self._callout_buf = []
            return

        if self._callout_type is not None:
            if tag == "div":
                self._callout_depth += 1
            if "callout-title" in classes:
                self._in_callout_title = True
                return

        if self._in_callout_title:
            return

        # チェックリストのチェックボックス span / input 検出
        if self._in_li:
            if tag == "span" and "checkbox-box" in classes:
                self._li_is_checklist = True
                if "checked" in classes:
                    self._li_checked = True
                self._skip_depth += 1
                self._skip_tags_stack.append(tag)
                return
            if tag == "input" and (attrs_dict.get("type") or "").lower() == "checkbox":
                self._li_is_checklist = True
                if "checked" in attrs_dict:
                    self._li_checked = True
                return

        # コードブロック
        if tag == "pre":
            self._in_pre = True
            self._pre_buf = []
            return

        if tag == "code":
            if not self._in_pre:
                self._in_code = True
                self._emit("`")
            return

        # 見出し (h1〜h4)
        if tag in ("h1", "h2", "h3", "h4"):
            self._in_heading = int(tag[1])
            self._heading_buf = []
            return

        # 段落
        if tag == "p":
            if not self._in_cell and not self._in_li:
                self._emit("\n\n")
            return

        # 改行・水平線
        if tag == "br":
            if self._in_cell:
                self._emit("<br>")
            else:
                self._emit("<br>\n")
            return

        if tag == "hr":
            self._emit("\n\n---\n\n")
            return

        # 文字装飾
        if tag in ("strong", "b"):
            self._emit("**")
            return
        if tag in ("em", "i"):
            self._emit("*")
            return
        if tag in ("s", "del"):
            self._emit("<s>")
            return

        # リンク
        if tag == "a":
            href = attrs_dict.get("href")
            self._link_href_stack.append(href)
            if href and not href.startswith("#"):
                self._emit("[")
            return

        # リスト
        if tag in ("ul", "ol"):
            if not self._list_stack:
                self._emit("\n")
            self._list_stack.append({"type": tag, "counter": 0})
            return

        if tag == "li":
            self._in_li = True
            self._li_is_checklist = "checklist-item" in classes
            self._li_checked = False
            self._li_prefix_emitted = False
            if self._list_stack:
                self._list_stack[-1]["counter"] += 1
            return

        # 引用
        if tag == "blockquote":
            if self._blockquote_depth == 0:
                self._blockquote_buf = []
            self._blockquote_depth += 1
            return

        # テーブル
        if tag == "table":
            self._in_table = True
            self._table_rows = []
            return
        if tag == "tr" and self._in_table:
            self._current_row = []
            return
        if tag in ("th", "td") and self._in_table:
            self._in_cell = True
            self._cell_buf = []
            return

        # 画像
        if tag == "img":
            self._handle_image_tag(attrs_dict)
            return

    def _emit_li_prefix_if_needed(self) -> None:
        if not self._in_li or self._li_prefix_emitted:
            return
        self._li_prefix_emitted = True
        indent = "  " * max(0, len(self._list_stack) - 1)
        if self._li_is_checklist:
            mark = "x" if self._li_checked else " "
            self._emit(f"\n{indent}- [{mark}] ")
        elif self._list_stack and self._list_stack[-1]["type"] == "ol":
            num = self._list_stack[-1]["counter"]
            self._emit(f"\n{indent}{num}. ")
        else:
            self._emit(f"\n{indent}- ")

    def _handle_image_tag(self, attrs_dict: Dict[str, Optional[str]]) -> None:
        src = (attrs_dict.get("src") or "").strip()
        alt = (attrs_dict.get("alt") or "画像").strip() or "画像"
        if not src:
            return

        # Base64 Data URI 埋め込み画像を抽出してプレースホルダーに置換する
        data_uri_match = re.match(
            r'^data:image/([a-zA-Z0-9.+-]+);base64,(.+)$',
            src,
            flags=re.IGNORECASE | re.DOTALL
        )
        if data_uri_match:
            raw_subtype = data_uri_match.group(1).lower()
            b64_payload = re.sub(r'\s+', '', data_uri_match.group(2))
            ext_map = {
                "png": ".png",
                "jpeg": ".jpg",
                "jpg": ".jpg",
                "webp": ".webp",
                "gif": ".gif",
                "svg+xml": ".svg",
            }
            ext = ext_map.get(raw_subtype, ".png")
            try:
                img_bytes = base64.b64decode(b64_payload)
                placeholder = f"__IMPORTED_IMG_{len(self.embedded_images)}__"
                self.embedded_images.append(
                    ExtractedEmbeddedImage(
                        placeholder=placeholder,
                        alt=alt,
                        ext=ext,
                        data=img_bytes,
                    )
                )
                self._emit(f"\n\n![{alt}]({placeholder})\n\n")
                return
            except Exception:
                return

        # 外部URLや既存パスはそのままMarkdown画像として保持する
        self._emit(f"\n\n![{alt}]({src})\n\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()

        if tag == "title" and self._in_title_tag:
            self._in_title_tag = False
            text = "".join(self._meta_buf).strip()
            if text:
                self.html_title = text
            self._meta_buf = []
            return

        if tag == "h1" and self._in_doc_title:
            self._in_doc_title = False
            text = "".join(self._meta_buf).strip()
            if text:
                self.doc_title = text
            self._meta_buf = []
        elif tag == "span" and self._in_category_badge:
            self._in_category_badge = False
            text = "".join(self._meta_buf).strip()
            if text:
                self.category = text
            self._meta_buf = []
        elif tag == "span" and self._in_tag_badge:
            self._in_tag_badge = False
            text = "".join(self._meta_buf).strip().lstrip("#").strip()
            if text:
                self.tags.append(text)
            self._meta_buf = []

        if self._skip_depth > 0:
            if self._skip_tags_stack and self._skip_tags_stack[-1] == tag:
                self._skip_tags_stack.pop()
                self._skip_depth -= 1
            elif tag in self.SKIP_TAGS:
                self._skip_depth = max(0, self._skip_depth - 1)
            return

        if self._in_manual_content and tag == "div":
            self._manual_content_depth -= 1
            if self._manual_content_depth <= 0:
                self._in_manual_content = False
                return

        if not self._should_capture_body():
            return

        if self._in_callout_title and tag in ("span", "div"):
            self._in_callout_title = False
            return

        if self._callout_type is not None and tag == "div":
            self._callout_depth -= 1
            if self._callout_depth <= 0:
                ctype = self._callout_type
                body_text = "".join(self._callout_buf).strip()
                self._callout_type = None
                self._callout_buf = []
                if body_text:
                    quoted_lines = [f"> {line}" if line.strip() else ">" for line in body_text.splitlines()]
                    self._emit(f"\n\n> [!{ctype}]\n" + "\n".join(quoted_lines) + "\n\n")
                return

        if tag == "pre" and self._in_pre:
            self._in_pre = False
            code_text = "".join(self._pre_buf).strip("\n")
            self._pre_buf = []
            fence = "````" if "```" in code_text else "```"
            self._emit(f"\n\n{fence}\n{code_text}\n{fence}\n\n")
            return

        if tag == "code" and not self._in_pre and self._in_code:
            self._in_code = False
            self._emit("`")
            return

        if tag in ("h1", "h2", "h3", "h4") and self._in_heading is not None:
            level = self._in_heading
            heading_text = "".join(self._heading_buf).strip()
            self._in_heading = None
            self._heading_buf = []
            if heading_text:
                if level == 1 and not self.first_h1:
                    self.first_h1 = heading_text
                hashes = "#" * level
                self._emit(f"\n\n{hashes} {heading_text}\n\n")
            return

        if tag in ("strong", "b"):
            self._emit("**")
            return
        if tag in ("em", "i"):
            self._emit("*")
            return
        if tag in ("s", "del"):
            self._emit("</s>")
            return

        if tag == "a" and self._link_href_stack:
            href = self._link_href_stack.pop()
            if href and not href.startswith("#"):
                self._emit(f"]({href})")
            return

        if tag == "li":
            self._emit_li_prefix_if_needed()
            self._in_li = False
            self._li_is_checklist = False
            self._li_checked = False
            self._li_prefix_emitted = False
            return

        if tag in ("ul", "ol") and self._list_stack:
            self._list_stack.pop()
            if not self._list_stack:
                self._emit("\n\n")
            return

        if tag == "blockquote" and self._blockquote_depth > 0:
            self._blockquote_depth -= 1
            if self._blockquote_depth == 0:
                bq_text = "".join(self._blockquote_buf).strip()
                self._blockquote_buf = []
                if bq_text:
                    quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in bq_text.splitlines())
                    self._emit(f"\n\n{quoted}\n\n")
            return

        if tag in ("th", "td") and self._in_cell:
            self._in_cell = False
            cell_text = "".join(self._cell_buf).strip().replace("\n", "<br>")
            cell_text = re.sub(r'\s+', ' ', cell_text)
            self._current_row.append(cell_text)
            self._cell_buf = []
            return

        if tag == "tr" and self._in_table:
            if self._current_row:
                self._table_rows.append(self._current_row)
            self._current_row = []
            return

        if tag == "table" and self._in_table:
            self._in_table = False
            if self._table_rows:
                col_count = max(len(r) for r in self._table_rows)
                lines = []
                for idx, row in enumerate(self._table_rows):
                    padded = row + [""] * (col_count - len(row))
                    escaped = [c.replace("|", "\\|") for c in padded]
                    lines.append("| " + " | ".join(escaped) + " |")
                    if idx == 0:
                        lines.append("| " + " | ".join(["---"] * col_count) + " |")
                self._emit("\n\n" + "\n".join(lines) + "\n\n")
            self._table_rows = []
            return

    def handle_data(self, data: str) -> None:
        if self._in_title_tag or self._in_doc_title or self._in_category_badge or self._in_tag_badge:
            self._meta_buf.append(data)

        if not self._should_capture_body() or self._in_callout_title:
            return

        if self._in_pre:
            self._pre_buf.append(data)
            return

        # 通常のHTMLインデント改行・連続空白を適切に整理する
        cleaned = re.sub(r'[\r\n\t]+', ' ', data)
        if not cleaned.strip():
            # テキスト間の単一スペースのみ残し、ブロック境界の余分な空白を落とす
            if self._in_cell or self._in_heading is not None or self._in_code:
                self._emit(" ")
            return

        if self._in_li:
            self._emit_li_prefix_if_needed()
            cleaned = cleaned.lstrip() if self._target_buffer() and self._target_buffer()[-1].endswith(" ") else cleaned

        self._emit(cleaned)

    def get_markdown(self) -> str:
        raw = "".join(self._out)
        # 3行以上の連続空行を2行に圧縮し、行末の余計な空白を除去して読みやすく整形する
        lines = [line.rstrip() for line in raw.splitlines()]
        normalized = "\n".join(lines)
        normalized = re.sub(r'\n{3,}', '\n\n', normalized)
        return normalized.strip()


class HtmlImportService:
    """HTML形式の手順書を解析し、ManualAIのMarkdown本文と画像群へ逆変換するサービス。"""

    @staticmethod
    def parse_html_manual(html_bytes: bytes, filename: str) -> HtmlImportResult:
        # UTF-8 を優先し、Shift_JIS / CP932 等の日本語HTMLも安全にデコードする
        html_text = ""
        for encoding in ("utf-8-sig", "utf-8", "cp932", "shift_jis"):
            try:
                html_text = html_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            html_text = html_bytes.decode("utf-8", errors="replace")

        parser = _ManualHtmlToMarkdownParser()
        parser.feed(html_text)
        parser.close()

        fallback_title = os.path.splitext(os.path.basename(filename or "インポート手順書"))[0] or "インポート手順書"
        title = parser.doc_title or parser.html_title or parser.first_h1 or fallback_title
        category = parser.category or "業務手順"
        tags = ", ".join(parser.tags)
        content = parser.get_markdown()

        return HtmlImportResult(
            title=title.strip(),
            content=content,
            category=category.strip(),
            tags=tags,
            embedded_images=parser.embedded_images,
        )

    @staticmethod
    def save_extracted_images(
        manual_id: int,
        embedded_images: List[ExtractedEmbeddedImage],
        media_dir: str,
    ) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
        """
        抽出した埋め込み画像を media/images/ へ保存し、
        プレースホルダー -> 保存URL の対応表と DB登録用レコード情報リストを返す。
        """
        images_dir = os.path.join(media_dir, "images")
        os.makedirs(images_dir, exist_ok=True)

        placeholder_map: Dict[str, str] = {}
        image_records: List[Dict[str, str]] = []

        for idx, item in enumerate(embedded_images):
            unique_id = str(uuid.uuid4())[:8]
            img_filename = f"manual_{manual_id}_imported_{unique_id}{item.ext}"
            rel_path = f"images/{img_filename}"
            abs_path = os.path.join(images_dir, img_filename)

            with open(abs_path, "wb") as f:
                f.write(item.data)

            placeholder_map[item.placeholder] = f"/api/media/{rel_path}"
            image_records.append({
                "image_path": rel_path,
                "description": item.alt or f"インポート画像 #{idx + 1}",
            })

        return placeholder_map, image_records
