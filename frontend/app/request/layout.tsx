import type { Metadata } from "next";
export const metadata: Metadata = { title: "장비 설치·AS 신청", description: "장비 설치·AS 방문 신청", robots: { index: false, follow: false } };
export default function RequestLayout({ children }: { children: React.ReactNode }) { return children; }
