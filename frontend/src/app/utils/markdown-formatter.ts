/**
 * エディタ画面のリアルタイムプレビューおよびMarkdownヘルプページで
 * 完全に同一のレンダリング結果を保証するための共通Markdown前処理ユーティリティ。
 */
export function formatMarkdownDecorations(rawContent: string): string {
  if (!rawContent) {
    return '';
  }

  let content = rawContent;

  // 1. 改ページコメントをプレビュー用視覚要素に変換
  content = content.replace(/<!--\s*pagebreak\s*-->/gi, '\n\n<div class="page-break"></div>\n\n');

  // 2. breaks: true 環境で <br>\n が二重改行にならないよう正規化する（PDF出力のnl2brと挙動を統一）
  content = content.replace(/<br\s*\/?>\r?\n/gi, '<br>');

  // 3. GitHub風コールアウト (> [!NOTE], > [!TIP], > [!IMPORTANT], > [!WARNING], > [!CAUTION]) をプレビュー用HTMLに変換
  const calloutMeta: Record<string, { label: string; cls: string }> = {
    NOTE: { label: 'ℹ️ 補足 (NOTE)', cls: 'callout-note' },
    TIP: { label: '💡 ヒント (TIP)', cls: 'callout-tip' },
    IMPORTANT: { label: '📌 重要 (IMPORTANT)', cls: 'callout-important' },
    WARNING: { label: '⚠️ 注意 (WARNING)', cls: 'callout-warning' },
    CAUTION: { label: '🚨 警告 (CAUTION)', cls: 'callout-caution' }
  };

  content = content.replace(
    /^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*\r?\n((?:>.*(?:\r?\n|$))+)/gm,
    (match, type, bodyLines) => {
      const meta = calloutMeta[type] || calloutMeta['NOTE'];
      const cleanedBody = bodyLines
        .split(/\r?\n/)
        .map((l: string) => l.replace(/^>\s?/, ''))
        .join('\n')
        .trim();
      // CommonMark仕様上、HTMLタグ直後に空行(\n\n)を入れないと内部のMarkdown（太字・箇条書き等）がパースされないため空行で囲む
      return `\n\n<div class="callout-box ${meta.cls}">\n<div class="callout-title">${meta.label}</div>\n<div class="callout-body">\n\n${cleanedBody}\n\n</div>\n</div>\n\n`;
    }
  );

  // 4. AI出力等で「**テキスト **」のように閉じ**直前に半角スペースが入った場合でも太字装飾が反映されるよう補正する
  content = content.replace(/\*\*([^\s*][^*\n]*?)\s+\*\*/g, '**$1**');

  return content;
}
