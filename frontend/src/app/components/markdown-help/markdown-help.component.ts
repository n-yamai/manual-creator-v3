import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { MarkdownModule } from 'ngx-markdown';
import { ApiService, Manual } from '../../services/api.service';
import { UiService } from '../../services/ui.service';
import { formatMarkdownDecorations } from '../../utils/markdown-formatter';
import {
  LucideAngularModule,
  ArrowLeft,
  BookOpen,
  Sparkles,
  LayoutDashboard,
  Plus,
  Settings,
  FileText,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  Copy,
  Check,
  AlertTriangle,
  CheckCircle2,
  Info,
  HelpCircle,
  Code,
  ShieldAlert
} from 'lucide-angular';

export type HelpTab = 'all' | 'syntax' | 'limitations';

export interface MarkdownSyntaxExample {
  id: string;
  title: string;
  category: string;
  description: string;
  previewSupport: 'full' | 'partial';
  pdfSupport: 'full' | 'partial';
  note?: string;
  markdown: string;
  renderedMarkdown: string;
}

export interface MarkdownLimitationItem {
  title: string;
  severity: 'warning' | 'info' | 'caution';
  summary: string;
  detail: string;
  workaround?: string;
  example?: string;
}

@Component({
  selector: 'app-markdown-help',
  standalone: true,
  imports: [CommonModule, RouterModule, MarkdownModule, LucideAngularModule],
  templateUrl: './markdown-help.component.html',
  styleUrls: ['./markdown-help.component.css']
})
export class MarkdownHelpComponent implements OnInit {
  activeTab: HelpTab = 'all';
  recentManuals: Manual[] = [];
  copiedExampleId: string | null = null;

  // Icons
  ArrowLeftIcon = ArrowLeft;
  BookOpenIcon = BookOpen;
  SparklesIcon = Sparkles;
  DashboardIcon = LayoutDashboard;
  PlusIcon = Plus;
  SettingsIcon = Settings;
  FileTextIcon = FileText;
  SunIcon = Sun;
  MoonIcon = Moon;
  ChevronLeftIcon = ChevronLeft;
  ChevronRightIcon = ChevronRight;
  CopyIcon = Copy;
  CheckIcon = Check;
  AlertTriangleIcon = AlertTriangle;
  CheckCircleIcon = CheckCircle2;
  InfoIcon = Info;
  HelpCircleIcon = HelpCircle;
  CodeIcon = Code;
  ShieldAlertIcon = ShieldAlert;

  /**
   * 記載する全サンプルをエディタと同一の formatMarkdownDecorations() を通して
   * <markdown> でライブ描画することで、記載内容が100%再現されることを保証する。
   */
  syntaxExamples: MarkdownSyntaxExample[] = [];

  limitations: MarkdownLimitationItem[] = [
    {
      title: 'コードブロック内でのバッククォート3連 (```) の記述',
      severity: 'warning',
      summary: 'コードブロックの中に ``` をそのまま書くと、そこでブロックが途中で閉じてしまいます。',
      detail: 'Markdownのフェンス記法（```）の仕様上、内側に同じ長さのバッククォート行があると終了タグと判定されます。',
      workaround: 'コードブロック内に ``` を含めたい場合は、外側をバッククォート4連（````）で囲んでください。インラインコード内に ` を含める場合は二重バッククォート（`` `文字` ``）で囲みます。',
      example: '````markdown\n```bash\necho "ネストされたコードブロック"\n```\n````'
    },
    {
      title: 'コードブロック内での特殊記法（改ページ・コールアウト・画像URL）の干渉',
      severity: 'caution',
      summary: 'コードブロックの中に <!-- pagebreak --> や > [!NOTE] ブロック、画像URL記法を書くと、コードではなく装飾要素として変換される場合があります。',
      detail: '本アプリのプレビュー前処理は本文全体に対して正規表現でコールアウト・改ページ・画像パスを変換しているため、フェンス記法の内側であっても一致するパターンが置換対象になります。',
      workaround: '手順書内でこれらを説明用の文字列として記載したい場合は、タグ内の記号の間にスペースを入れるか、HTMLエンティティ（&lt;!-- pagebreak --&gt; 等）で記述してください。'
    },
    {
      title: '取り消し線 (~~テキスト~~) のプレビューと PDF/HTML 出力の差異',
      severity: 'warning',
      summary: '~~取り消し線~~ は画面プレビューでは反映されますが、PDF / HTML 書き出しでは「~~」がそのまま文字として出力されます。',
      detail: '画面プレビューは GFM（GitHub Flavored Markdown）対応の marked.js を使用していますが、バックエンドの PDF / HTML 書き出しは Python-Markdown（extra 拡張）を使用しているため仕様差があります。',
      workaround: 'PDF / HTML 書き出しでも確実に取り消し線を表示したい場合は、HTMLタグの <s>取り消し線</s> または <del>取り消し線</del> を使用してください。',
      example: '<s>PDFでも有効な取り消し線</s>'
    },
    {
      title: 'コードブロックの言語別シンタックスハイライト',
      severity: 'info',
      summary: '```python のように言語名を指定しても、画面プレビューでは色分け（シンタックスハイライト）は行われません。',
      detail: 'コードブロック自体は等幅フォント・背景枠付きで綺麗に整形表示されますが、画面プレビューには外部ハイライトライブラリ（Prism.js 等）を組み込んでいません。',
      workaround: 'コマンド例や設定ファイルの抜粋はそのままコードブロックで視認性高く表示されます。強調したい行はコメント等で補足してください。'
    },
    {
      title: '未対応の拡張記法（Mermaid 図表・LaTeX 数式・脚注・折りたたみ）',
      severity: 'caution',
      summary: '以下の拡張 Markdown 記法は本アプリではレンダリング非対応です。',
      detail: '・Mermaid 図表（```mermaid）：図にならず通常のコードブロックとして表示されます。\n・LaTeX 数式（$x^2$ / $$...$$）：数式として変換されずそのまま表示されます。\n・脚注（[^1]）：リンク付きの脚注にはなりません。\n・折りたたみ（<details>/<summary>）：PDF出力（静止ドキュメント）では開閉できないため非推奨です。',
      workaround: 'フロー図や構成図を載せたい場合は、画像として保存して左パネルの「画像を追加」から挿入してください。'
    },
    {
      title: 'セキュリティ制限による HTML タグの除去',
      severity: 'info',
      summary: '<script>、<iframe>、<style> や onclick 等のイベント属性は安全のため自動的に除去されます。',
      detail: 'Angular の組み込みサニタイザーおよび WeasyPrint の仕様により、スクリプト実行や外部埋め込みを伴う HTML タグは無効化されます。',
      workaround: '改行の <br> や取り消し線の <s> / <del> など、安全な書式タグのみを使用してください。'
    },
    {
      title: 'コールアウトの入れ子（ネスト）と自動目次の見出しレベル制限',
      severity: 'info',
      summary: 'コールアウトの中に別のコールアウトを入れ子にすることはできません。また、自動目次は H1〜H3 までが対象です。',
      detail: '・> > [!TIP] のようなネスト記法は想定どおりに描画されません。\n・プレビュー上部の「目次構成（アウトライン）」に自動抽出される見出しは #、##、###（H1〜H3）までで、####（H4）以下は含まれません。',
      workaround: 'コールアウトは1階層で使用し、目次に出したいセクションには ## または ### を使用してください。'
    },
    {
      title: 'リスト・表・見出しの前後の空行と太字のスペース',
      severity: 'info',
      summary: '段落の直後に空行なしで箇条書きや表を始めると、PDF出力時に正しくブロック認識されない場合があります。',
      detail: 'Markdown パーサの仕様上、段落テキストとリスト・テーブルの間に空行（1行あけ）がないと同一段落として扱われることがあります。また、**太字** は内側にスペースを入れない記述が最も確実です。',
      workaround: '見出し・箇条書き・チェックリスト・表・コードブロック・コールアウトの前後には空行を1行入れることを推奨します。'
    }
  ];

  constructor(
    private apiService: ApiService,
    public uiService: UiService
  ) {
    this.syntaxExamples = this.buildSyntaxExamples();
  }

  ngOnInit(): void {
    this.apiService.getManuals().subscribe({
      next: (data) => {
        this.recentManuals = (data || []).slice(0, 5);
      },
      error: () => {}
    });
  }

  private buildSyntaxExamples(): MarkdownSyntaxExample[] {
    const rawItems: Omit<MarkdownSyntaxExample, 'renderedMarkdown'>[] = [
      {
        id: 'headings',
        title: '見出し（H1〜H3）',
        category: '基本構造',
        description: 'セクションの区切りに使用します。#〜### はプレビューの「目次構成（アウトライン）」とステップ数に自動反映されます。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `## 1. 事前準備\n### 1-1. ログイン画面を開く\n### 1-2. 権限を確認する`
      },
      {
        id: 'text-styles',
        title: '文字装飾（太字・斜体・インラインコード・取り消し線）',
        category: '文字装飾',
        description: '操作対象のボタン名や入力値を強調します。PDF出力でも取り消し線を出したい場合は <s> タグを使用してください。',
        previewSupport: 'full',
        pdfSupport: 'partial',
        note: '※ ~~取り消し線~~ はプレビューのみ対応。PDF/HTML出力でも反映させるには <s>文字</s> を使用してください。',
        markdown: `**保存ボタン** をクリックします。\n*補足的な斜体テキスト* です。\nコマンド \`npm run build\` を実行します。\n~~旧手順（プレビューのみ）~~ / <s>旧手順（PDF対応）</s>`
      },
      {
        id: 'breaks-and-hr',
        title: '改行・段落・水平線',
        category: '基本構造',
        description: 'Enter による単一改行はそのまま改行表示されます。空行で段落分け、明示的な改行には <br>、区切り線には --- を使用します。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `1行目の文章です。\nEnterだけで2行目に改行されます。\n\n空行を入れると新しい段落になります。\n強制改行テスト<br>\n次の行に折り返されます。\n\n---`
      },
      {
        id: 'lists',
        title: '箇条書き・番号付きリスト（階層対応）',
        category: 'リスト',
        description: '操作項目や条件の列挙に使用します。半角スペース2〜4個でインデントすると階層リストになります。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `- 項目A\n  - サブ項目A-1\n  - サブ項目A-2\n- 項目B\n\n1. 管理画面へログインする\n2. 対象データを選択する\n3. **確定** を押す`
      },
      {
        id: 'checklist',
        title: '完了確認チェックリスト',
        category: 'リスト',
        description: '作業前の前提確認や完了チェックに便利です。プレビューと PDF / HTML 出力の双方でチェックボックスとして描画されます。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `- [ ] バックアップを取得した\n- [ ] 対象環境が本番であることを確認した\n- [x] 事前承認を取得済み`
      },
      {
        id: 'callouts',
        title: 'コールアウトボックス（5種類・内部装飾対応）',
        category: '強調枠',
        description: 'NOTE（補足）・TIP（ヒント）・IMPORTANT（重要）・WARNING（注意）・CAUTION（警告）の5種類が使えます。内部で太字や箇条書きもそのまま使えます。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `> [!NOTE]\n> **エクセル独自の管理項目について**\n> 以下の列は手動で管理します。\n> - **E列**：証憑確認済みチェック\n> - **F列**：分割残り回数\n\n> [!TIP]\n> \`Cmd + S\`（Windows は \`Ctrl + S\`）で素早く保存できます。\n\n> [!IMPORTANT]\n> 毎月25日までに申請を完了してください。\n\n> [!WARNING]\n> 入力途中で画面を閉じると内容が破棄されます。\n\n> [!CAUTION]\n> 削除したデータは元に戻せません。`
      },
      {
        id: 'blockquote',
        title: '通常の引用ブロック',
        category: '強調枠',
        description: '規定文の引用や画面メッセージの抜粋などに使用します。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `> 画面右上に「処理が正常に完了しました」と表示されれば完了です。`
      },
      {
        id: 'table',
        title: 'テーブル（表・セル内改行）',
        category: '表・コード',
        description: '設定値一覧や項目定義の整理に使用します。セル内で改行したい場合は <br> を挿入します。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `| 項目名 | 設定値 | 備考 |\n| :--- | :---: | ---: |\n| タイムアウト | 30秒 | 標準設定 |\n| リトライ回数 | 3回 | エラー時のみ<br>自動再試行 |`
      },
      {
        id: 'code-block',
        title: 'コードブロック（コマンド・設定例）',
        category: '表・コード',
        description: 'バッククォート3つ（```）で囲んでコマンドや設定ファイルを等幅表示します。',
        previewSupport: 'full',
        pdfSupport: 'full',
        note: '※ 画面プレビューでは言語別のカラーハイライトは適用されません（等幅・枠付きで表示されます）。',
        markdown: '```bash\n# コンテナの状態を確認する\ndocker compose ps\n```'
      },
      {
        id: 'link-and-pagebreak',
        title: 'リンクと PDF 用改ページタグ',
        category: 'その他',
        description: '外部ドキュメントへのリンクや、PDF / 印刷出力時の任意位置での強制改ページ（<!-- pagebreak -->）を指定できます。',
        previewSupport: 'full',
        pdfSupport: 'full',
        markdown: `詳細は [社内ポータル](https://example.com) を参照してください。\n\n<!-- pagebreak -->\n\nここから新しいページに印刷されます。`
      }
    ];

    return rawItems.map(item => ({
      ...item,
      renderedMarkdown: formatMarkdownDecorations(item.markdown)
    }));
  }

  copySnippet(item: MarkdownSyntaxExample): void {
    navigator.clipboard.writeText(item.markdown).then(() => {
      this.copiedExampleId = item.id;
      this.uiService.showToast(`「${item.title}」の記法をコピーしました`, 'success', 2000);
      setTimeout(() => {
        if (this.copiedExampleId === item.id) {
          this.copiedExampleId = null;
        }
      }, 2000);
    });
  }
}
