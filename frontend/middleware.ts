import { NextResponse } from "next/server";

/** 내부 전용 API 는 웹(인터넷)으로 내보내지 않는다.
 *  - /api/hermes/mcp : Hermes → api 내부망 호출 전용(Bearer 토큰). 브라우저 용도 없음.
 *  - /api/ops/readonly : 운영 읽기 조회 토큰 경로. 웹에서는 관리자 로그인 경로(/api/admin/ops-readonly)를 쓴다.
 *  rewrites 보다 먼저 실행되어 api 로 전달되지 않는다. */
export function middleware() {
  return new NextResponse(JSON.stringify({ detail: { code: "NOT_FOUND", message: "없음" } }), {
    status: 404,
    headers: { "content-type": "application/json" },
  });
}

export const config = { matcher: ["/api/hermes/mcp", "/api/hermes/mcp/:path*", "/api/ops/readonly", "/api/ops/readonly/:path*"] };
