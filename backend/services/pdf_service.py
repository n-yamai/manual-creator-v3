import os
import markdown
import re
import base64
import mimetypes
from typing import Optional, List, Dict, Tuple, Any
from jinja2 import Template
from weasyprint import HTML
from config import settings


class PDFService:
    """
    Markdown手順書から印刷・配布に最適化されたPDFおよびスタンドアロンHTMLを生成するサービス。
    v3ではGitHub風コールアウト（NOTE/TIP/IMPORTANT/WARNING/CAUTION）やチェックリスト、
    カテゴリ・タグ等のメタデータ表示に対応している。
    """
    HTML_TEMPLATE = """
    <!DOCTYPE html>
    <html lang="ja">
    <head>
        <meta charset="utf-8">
        <title>{{ title }}</title>
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Noto+Sans+JP:wght@300;400;500;700&display=swap');
            
            @page {
                size: A4;
                margin: 18mm 18mm 20mm 18mm;
                @bottom-right {
                    content: counter(page) " / " counter(pages);
                    font-family: 'Inter', 'Noto Sans JP', sans-serif;
                    font-size: 8.5pt;
                    color: #64748B;
                }
                @bottom-left {
                    content: "{{ title }}";
                    font-family: 'Inter', 'Noto Sans JP', sans-serif;
                    font-size: 8.5pt;
                    color: #64748B;
                }
            }

            body {
                font-family: 'Noto Sans JP', 'Inter', 'Helvetica Neue', Arial, sans-serif;
                color: #1E293B;
                line-height: 1.65;
                font-size: 10.5pt;
                max-width: 900px;
                margin: 0 auto;
            }

            .doc-header {
                border-bottom: 3px solid #0050CB;
                padding-bottom: 14px;
                margin-bottom: 24px;
            }

            .doc-badges {
                margin-bottom: 8px;
            }

            .badge-category {
                display: inline-block;
                background-color: #DBEAFE;
                color: #1D4ED8;
                font-size: 8.5pt;
                font-weight: 700;
                padding: 2px 10px;
                border-radius: 9999px;
                margin-right: 6px;
            }

            .badge-tag {
                display: inline-block;
                background-color: #F1F5F9;
                color: #475569;
                font-size: 8pt;
                font-weight: 500;
                padding: 2px 8px;
                border-radius: 6px;
                margin-right: 4px;
            }

            h1.doc-title {
                font-size: 22pt;
                color: #0F172A;
                font-weight: 700;
                margin: 4px 0 10px 0;
                line-height: 1.3;
                border: none;
                padding: 0;
            }

            .manual-meta {
                font-size: 8.5pt;
                color: #64748B;
            }

            h1, h2, h3, h4 {
                color: #0F172A;
                font-weight: 700;
                margin-top: 1.4em;
                margin-bottom: 0.5em;
                page-break-after: avoid;
                break-after: avoid;
            }

            h1 {
                font-size: 18pt;
                border-bottom: 2px solid #0050CB;
                padding-bottom: 6px;
            }

            h2 {
                font-size: 14.5pt;
                border-bottom: 1px solid #CBD5E1;
                padding-bottom: 5px;
                color: #1E3A8A;
            }

            h3 {
                font-size: 12pt;
                color: #1E293B;
            }

            p {
                margin-top: 0;
                margin-bottom: 0.9em;
            }

            ol, ul {
                margin-top: 0;
                margin-bottom: 1em;
                padding-left: 22px;
            }

            li {
                margin-bottom: 0.4em;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            /* チェックリストスタイル */
            .checklist-item {
                list-style-type: none;
                margin-left: -18px;
            }
            .checkbox-box {
                display: inline-block;
                width: 13px;
                height: 13px;
                border: 1.5px solid #0050CB;
                border-radius: 3px;
                margin-right: 6px;
                vertical-align: middle;
                text-align: center;
                line-height: 11px;
                font-size: 9pt;
                font-weight: bold;
                color: #ffffff;
            }
            .checkbox-box.checked {
                background-color: #0050CB;
            }

            /* コードブロック */
            code {
                font-family: 'Fira Code', Consolas, monospace;
                background-color: #F1F5F9;
                color: #0F172A;
                padding: 2px 5px;
                border-radius: 4px;
                font-size: 9pt;
            }

            pre {
                background-color: #0F172A;
                color: #F8FAFC;
                border: 1px solid #1E293B;
                padding: 12px 14px;
                border-radius: 8px;
                overflow: auto;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            pre code {
                background-color: transparent;
                color: inherit;
                padding: 0;
            }

            /* コールアウト / 引用ブロック */
            blockquote {
                margin: 0 0 1em 0;
                padding: 10px 16px;
                background-color: #F8FAFC;
                border-left: 4px solid #64748B;
                border-radius: 0 8px 8px 0;
                color: #334155;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            .callout {
                margin: 12px 0;
                padding: 12px 16px;
                border-radius: 8px;
                border-left: 4px solid #0050CB;
                background-color: #EFF6FF;
                page-break-inside: avoid;
                break-inside: avoid;
            }
            .callout-title {
                font-weight: 700;
                font-size: 9.5pt;
                margin-bottom: 4px;
                display: block;
            }
            .callout-note {
                border-left-color: #0284C7;
                background-color: #F0F9FF;
                color: #0C4A6E;
            }
            .callout-tip {
                border-left-color: #059669;
                background-color: #ECFDF5;
                color: #064E3B;
            }
            .callout-important {
                border-left-color: #7C3AED;
                background-color: #F5F3FF;
                color: #4C1D95;
            }
            .callout-warning {
                border-left-color: #D97706;
                background-color: #FFFBEB;
                color: #78350F;
            }
            .callout-caution {
                border-left-color: #DC2626;
                background-color: #FEF2F2;
                color: #7F1D1D;
            }

            /* 画像の自動スケーリングと改ページ保護 */
            .image-container {
                text-align: left;
                margin: 12px 0 16px 0;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            img {
                display: block;
                margin: 16px auto 16px 0;
                max-width: 100%;
                max-height: 105mm;
                object-fit: contain;
                height: auto;
                border-radius: 8px;
                box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
                border: 1px solid #CBD5E1;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            /* 明示的改ページ */
            .page-break {
                page-break-before: always !important;
                break-before: page !important;
                height: 0;
                margin: 0;
                border: none;
                clear: both;
            }

            /* テーブル */
            table {
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 1.4em;
                font-size: 9.5pt;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            tr {
                page-break-inside: avoid;
                break-inside: avoid;
            }

            th, td {
                border: 1px solid #CBD5E1;
                padding: 8px 12px;
                text-align: left;
            }

            th {
                background-color: #F1F5F9;
                color: #0F172A;
                font-weight: 700;
            }

            tr:nth-child(even) {
                background-color: #F8FAFC;
            }

            /* 目次構成 (アウトライン) ボックス — プレビュー互換スタイル */
            .toc-outline-box {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-left: 4px solid #0050CB;
                border-radius: 8px;
                padding: 12px 16px;
                margin: 0 0 22px 0;
                page-break-inside: avoid;
                break-inside: avoid;
            }

            .toc-header {
                font-size: 10pt;
                font-weight: 700;
                color: #0F172A;
                margin-bottom: 8px;
            }

            .toc-list {
                list-style: none;
                padding: 0;
                margin: 0;
            }

            .toc-list li {
                font-size: 9.2pt;
                color: #475569;
                line-height: 1.5;
                margin: 2px 0;
            }

            .toc-list li a {
                color: inherit;
                text-decoration: none;
            }

            .toc-list li a:hover {
                color: #0050CB;
                text-decoration: underline;
            }

            .toc-lv1 {
                font-weight: 700;
                color: #0F172A;
            }

            .toc-lv2 {
                padding-left: 14px;
                font-weight: 600;
            }

            .toc-lv3 {
                padding-left: 28px;
                font-size: 8.6pt;
            }

            /* HTML専用：左サイドバー追従目次レイアウト (toc_style=sidebar) */
            html {
                scroll-behavior: smooth;
            }

            body.layout-sidebar-toc {
                background-color: #F4F7FB;
                max-width: 1180px;
                margin: 0 auto;
                padding: 24px 24px 48px 24px;
                box-sizing: border-box;
            }

            body.layout-sidebar-toc .doc-header {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-bottom: 3px solid #0050CB;
                border-radius: 12px;
                padding: 22px 28px;
                margin-bottom: 20px;
                box-shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
            }

            .doc-layout-grid {
                display: flex;
                align-items: flex-start;
                gap: 20px;
            }

            .toc-sidebar-col {
                flex: 0 0 260px;
                position: sticky;
                top: 20px;
                max-height: calc(100vh - 40px);
                overflow-y: auto;
            }

            .toc-outline-box.toc-sidebar {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-left: 1px solid #E2E8F0;
                border-radius: 12px;
                padding: 16px 18px;
                margin: 0;
                box-shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
            }

            .toc-sidebar .toc-header {
                display: flex;
                align-items: center;
                gap: 7px;
                font-size: 9.5pt;
                font-weight: 700;
                color: #0F172A;
                padding-bottom: 10px;
                margin-bottom: 10px;
                border-bottom: 1px solid #E2E8F0;
            }

            .toc-sidebar .toc-list li {
                margin: 5px 0;
                line-height: 1.45;
            }

            .toc-sidebar .toc-lv1,
            .toc-sidebar .toc-lv2 {
                padding-left: 0;
                font-size: 8.8pt;
                font-weight: 700;
                color: #1D4ED8;
                margin-top: 8px;
            }

            .toc-sidebar .toc-lv3 {
                padding-left: 10px;
                font-size: 8.3pt;
                font-weight: 400;
                color: #475569;
            }

            .toc-sidebar .toc-list li a {
                display: block;
                padding: 2px 4px;
                border-radius: 5px;
                transition: background-color 0.15s ease, color 0.15s ease;
            }

            .toc-sidebar .toc-list li a:hover {
                background-color: #EFF6FF;
                color: #0050CB;
                text-decoration: none;
            }

            .toc-back-top {
                margin-top: 12px;
                padding-top: 10px;
                border-top: 1px solid #E2E8F0;
                font-size: 8.2pt;
            }

            .toc-back-top a {
                color: #64748B;
                text-decoration: none;
                display: inline-flex;
                align-items: center;
                gap: 4px;
            }

            .toc-back-top a:hover {
                color: #0050CB;
            }

            body.layout-sidebar-toc .manual-content {
                flex: 1 1 0;
                min-width: 0;
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
                padding: 28px 36px;
                box-shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
            }

            body.layout-sidebar-toc .manual-content > :first-child {
                margin-top: 0;
            }

            @media (max-width: 860px) {
                body.layout-sidebar-toc {
                    padding: 14px;
                }
                .doc-layout-grid {
                    flex-direction: column;
                }
                .toc-sidebar-col {
                    flex: 0 0 auto;
                    width: 100%;
                    position: static;
                    max-height: none;
                }
                body.layout-sidebar-toc .manual-content {
                    width: 100%;
                    padding: 20px;
                    box-sizing: border-box;
                }
            }

            @media print {
                body.layout-sidebar-toc {
                    background-color: #FFFFFF;
                    padding: 0;
                }
                .doc-layout-grid {
                    display: block;
                }
                .toc-sidebar-col {
                    position: static;
                    max-height: none;
                    margin-bottom: 18px;
                }
                .toc-back-top {
                    display: none;
                }
            }
        </style>
    </head>
    <body id="doc-top" class="{% if use_sidebar_toc %}layout-sidebar-toc{% endif %}">
        <div class="doc-header">
            {% if category or tags_list %}
            <div class="doc-badges">
                {% if category %}
                <span class="badge-category">{{ category }}</span>
                {% endif %}
                {% for tag in tags_list %}
                <span class="badge-tag">#{{ tag }}</span>
                {% endfor %}
            </div>
            {% endif %}
            <h1 class="doc-title">{{ title }}</h1>
            <div class="manual-meta">
                作成・出力日時: {{ created_at }}
            </div>
        </div>
        {% if use_sidebar_toc %}
        <div class="doc-layout-grid">
            <aside class="toc-sidebar-col">
                <nav class="toc-outline-box toc-sidebar">
                    <div class="toc-header">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#0050CB" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line></svg>
                        <span>目次構成（アウトライン）</span>
                    </div>
                    <ul class="toc-list">
                        {% for item in toc_items %}
                        <li class="toc-lv{{ item.level }}"><a href="#{{ item.anchor }}">{{ item.text }}</a></li>
                        {% endfor %}
                    </ul>
                    <div class="toc-back-top">
                        <a href="#doc-top">↑ ページ先頭へ</a>
                    </div>
                </nav>
            </aside>
            <div class="manual-content">
                {{ content }}
            </div>
        </div>
        {% else %}
        {% if include_toc and toc_items %}
        <nav class="toc-outline-box">
            <div class="toc-header">📋 目次構成 (アウトライン)</div>
            <ul class="toc-list">
                {% for item in toc_items %}
                <li class="toc-lv{{ item.level }}"><a href="#{{ item.anchor }}">{{ item.text }}</a></li>
                {% endfor %}
            </ul>
        </nav>
        {% endif %}
        <div class="manual-content">
            {{ content }}
        </div>
        {% endif %}
    </body>
    </html>
    """

    @staticmethod
    def _clean_markdown(markdown_content: str) -> str:
        if not markdown_content:
            return ""

        content = markdown_content.replace('\r\n', '\n').replace('\r', '\n')
        content = re.sub(r'!\s*\[([^\]]*)\]\s*\(\s*([^)]+)\s*\)', r'![\1](\2)', content)
        # AI出力等で閉じ**の直前に余分なスペースが入った場合でも太字装飾が反映されるよう補正する
        content = re.sub(r'\*\*([^\s*][^*\n]*?)\s+\*\*', r'**\1**', content)
        return content

    @staticmethod
    def _transform_callouts_and_checklists(html_body: str) -> str:
        """
        GitHub風コールアウト（[!NOTE], [!TIP], [!IMPORTANT], [!WARNING], [!CAUTION]）および
        Markdownチェックリスト（[ ], [x]）を視認性の高いHTML要素へ変換する。
        """
        callout_map = {
            "NOTE": ("callout-note", "ℹ️ 補足 (Note)"),
            "TIP": ("callout-tip", "💡 ヒント (Tip)"),
            "IMPORTANT": ("callout-important", "📌 重要 (Important)"),
            "WARNING": ("callout-warning", "⚠️ 注意 (Warning)"),
            "CAUTION": ("callout-caution", "🚨 警告 (Caution)"),
        }

        def replace_blockquote(match):
            inner = match.group(1).strip()
            for key, (css_class, label) in callout_map.items():
                pattern = rf'^<p>\s*\[!{key}\]\s*(?:<br\s*/?>|\n)?(.*)'
                m = re.match(pattern, inner, flags=re.IGNORECASE | re.DOTALL)
                if m:
                    rest_html = "<p>" + m.group(1)
                    return (
                        f'<div class="callout {css_class}">'
                        f'<span class="callout-title">{label}</span>'
                        f'{rest_html}</div>'
                    )
            return match.group(0)

        html_body = re.sub(
            r'<blockquote>\s*(.*?)\s*</blockquote>',
            replace_blockquote,
            html_body,
            flags=re.DOTALL
        )

        # チェックリスト記法 <li>[ ] ...</li> / <li>[x] ...</li> の変換
        html_body = re.sub(
            r'<li>\s*\[\s*\]\s*',
            '<li class="checklist-item"><span class="checkbox-box"></span>',
            html_body
        )
        html_body = re.sub(
            r'<li>\s*\[[xX]\]\s*',
            '<li class="checklist-item"><span class="checkbox-box checked">✓</span>',
            html_body
        )

        return html_body

    @staticmethod
    def _convert_image_paths_to_absolute(markdown_content: str) -> str:
        """WeasyPrint がローカル画像を確実に解決できるよう file:/// 絶対パスへ変換する。"""
        def replace_path(match):
            img_alt = match.group(1)
            img_path = match.group(2).strip()

            clean_path = img_path.split('?')[0].split('#')[0]
            filename = os.path.basename(clean_path)

            media_dir_clean = os.path.abspath(settings.MEDIA_DIR).replace('\\', '/')
            if not media_dir_clean.startswith('/'):
                media_dir_clean = '/' + media_dir_clean

            absolute_path = f"file://{media_dir_clean}/images/{filename}"
            return f"![{img_alt}]({absolute_path})"

        pattern = r'!\[([^\]]*)\]\(([^)]+)\)'
        return re.sub(pattern, replace_path, markdown_content)

    @staticmethod
    def _embed_images_as_base64(markdown_content: str) -> str:
        """HTML単体で画像を表示できるようローカル画像をBase64 Data URIとして埋め込む。"""
        def replace_to_base64(match):
            img_alt = match.group(1)
            img_path = match.group(2).strip()

            clean_path = img_path.split('?')[0].split('#')[0]
            filename = os.path.basename(clean_path)
            abs_path = os.path.join(settings.MEDIA_DIR, "images", filename)

            if os.path.exists(abs_path):
                try:
                    mime_type, _ = mimetypes.guess_type(abs_path)
                    if not mime_type:
                        mime_type = "image/png"
                    with open(abs_path, "rb") as image_file:
                        encoded_string = base64.b64encode(image_file.read()).decode("utf-8")
                    base64_url = f"data:{mime_type};base64,{encoded_string}"
                    return f"![{img_alt}]({base64_url})"
                except Exception as e:
                    print(f"Error encoding image to base64: {e}")

            return match.group(0)

        pattern = r'!\[([^\]]*)\]\(([^)]+)\)'
        return re.sub(pattern, replace_to_base64, markdown_content)

    @staticmethod
    def _extract_toc_and_inject_anchors(html_body: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        HTML本文の h1〜h3 見出しへ日本語でも衝突しない一意なアンカーIDを付与し、
        プレビューと同等の目次アウトライン（レベル・見出しテキスト・アンカー）を抽出する。
        """
        toc_items: List[Dict[str, Any]] = []
        counter = 0

        def replace_heading(match):
            nonlocal counter
            level = int(match.group(1))
            attrs = match.group(2) or ""
            inner_html = match.group(3)
            plain_text = re.sub(r'<[^>]+>', '', inner_html).strip()
            if not plain_text:
                return match.group(0)

            counter += 1
            anchor = f"toc-heading-{counter}"
            toc_items.append({
                "level": level,
                "text": plain_text,
                "anchor": anchor,
            })

            # 既存の id 属性があれば上書きし、なければ付与する
            cleaned_attrs = re.sub(r'\s+id="[^"]*"', '', attrs)
            return f'<h{level}{cleaned_attrs} id="{anchor}">{inner_html}</h{level}>'

        updated_html = re.sub(
            r'<h([1-3])([^>]*)>(.*?)</h\1>',
            replace_heading,
            html_body,
            flags=re.IGNORECASE | re.DOTALL
        )
        return updated_html, toc_items

    @classmethod
    def generate_html(
        cls,
        title: str,
        markdown_content: str,
        created_at_str: str,
        embed_base64: bool = True,
        category: Optional[str] = None,
        tags: Optional[str] = None,
        include_toc: bool = True,
        toc_style: str = "top"
    ) -> str:
        markdown_content = cls._clean_markdown(markdown_content)

        if embed_base64:
            markdown_content = cls._embed_images_as_base64(markdown_content)

        markdown_content = re.sub(
            r'<!--\s*pagebreak\s*-->|\[pagebreak\]',
            '\n\n<div class="page-break"></div>\n\n',
            markdown_content,
            flags=re.IGNORECASE
        )

        # nl2br拡張と<br>タグ直後の改行が重複して二重改行になるのを防ぐため正規化する
        markdown_content = re.sub(r'<br\s*/?>\n', '<br>', markdown_content, flags=re.IGNORECASE)

        html_body = markdown.markdown(
            markdown_content,
            extensions=['extra', 'codehilite', 'toc', 'sane_lists', 'nl2br']
        )

        html_body = cls._transform_callouts_and_checklists(html_body)

        html_body = re.sub(
            r'<img ([^>]+)>',
            r'<div class="image-container"><img \1></div>',
            html_body
        )

        html_body, toc_items = cls._extract_toc_and_inject_anchors(html_body)

        tags_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
        normalized_toc_style = "sidebar" if (toc_style or "").lower() == "sidebar" else "top"
        use_sidebar_toc = bool(include_toc and toc_items and normalized_toc_style == "sidebar")

        template = Template(cls.HTML_TEMPLATE)
        return template.render(
            title=title,
            content=html_body,
            created_at=created_at_str,
            category=category,
            tags_list=tags_list,
            include_toc=include_toc,
            toc_items=toc_items,
            use_sidebar_toc=use_sidebar_toc
        )

    @classmethod
    def generate_pdf(
        cls,
        title: str,
        markdown_content: str,
        created_at_str: str,
        output_path: str,
        category: Optional[str] = None,
        tags: Optional[str] = None,
        include_toc: bool = True
    ):
        markdown_content = cls._clean_markdown(markdown_content)
        processed_markdown = cls._convert_image_paths_to_absolute(markdown_content)
        html_content = cls.generate_html(
            title=title,
            markdown_content=processed_markdown,
            created_at_str=created_at_str,
            embed_base64=False,
            category=category,
            tags=tags,
            include_toc=include_toc
        )
        HTML(string=html_content).write_pdf(output_path)
