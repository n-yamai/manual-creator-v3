/**
 * Angular Dev Server リバースプロキシ設定
 * 外部サーバ実行時にクライアントブラウザからバックエンド専用ポート(3004)への直接通信が
 * ファイアウォール等で遮断される問題（ERR_CONNECTION_REFUSED）やクロスオリジン制約を回避するため、
 * フロントエンド同一オリジン(:4204/api)へのリクエストをDocker内部ネットワークのバックエンドへ転送する。
 */
const target = process.env.BACKEND_PROXY_TARGET || 'http://backend:8000';

module.exports = {
  '/api': {
    target,
    secure: false,
    changeOrigin: true,
    timeout: 600000,
    proxyTimeout: 600000,
  },
};
