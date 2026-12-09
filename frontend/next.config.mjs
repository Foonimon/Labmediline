/** API 는 동일 출처 프록시(rewrites)로 FastAPI 에 전달 — 브라우저에 DB/키 노출 없음, 쿠키 인증 유지 */
const api = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";
export default {
  reactStrictMode: true,
  output: "standalone",
  // 프록시 대기 상한(기본 30초). Hermes 지시·대용량 압축 업로드 등 30초를 넘는 요청이 'socket hang up' → 500 으로 끊기던 문제(Owner 2026-12-09)
  experimental: { proxyTimeout: 900_000 },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};
