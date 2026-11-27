import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/Shell";

export const viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: [{ media: "(prefers-color-scheme: light)", color: "#faf9f5" }, { media: "(prefers-color-scheme: dark)", color: "#262624" }] };

export const metadata: Metadata = { title: "Labmediline 업무지원", description: "통합 AI 업무지원 시스템 MVP (로컬, 합성 데이터)" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&family=Noto+Serif+KR:wght@400;500&display=swap" />
      </head>
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
