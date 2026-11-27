/** API 는 동일 출처 프록시(rewrites)로 FastAPI 에 전달 — 브라우저에 DB/키 노출 없음, 쿠키 인증 유지 */
const api = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";
export default {
  reactStrictMode: true,
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};
