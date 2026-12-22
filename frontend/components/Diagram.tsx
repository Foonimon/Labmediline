"use client";
// Owner 2026-12-22: 답변 안 도식(```mermaid)을 그림으로 표시. 라이브러리는 도식이 있을 때만 불러온다.
// 안전: securityLevel strict(스크립트·클릭 금지), 외부 주소·이미지가 든 도식은 그리지 않고 글자로 보여 준다. 그릴 수 없는 문법도 원문을 그대로 표시.
import { useEffect, useState } from "react";

const UNSAFE = /https?:|url\(|\bimg\s*:|<\s*img|@import/i;
let seq = 0;

const dark = () => {
  const m = getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g)?.map(Number) || [255, 255, 255];
  return (m[0] * 299 + m[1] * 587 + m[2] * 114) / 1000 < 128;
};

export function Diagram({ code }: { code: string }) {
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [big, setBig] = useState(false);
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        if (UNSAFE.test(code)) throw new Error("unsafe");
        const mermaid = (await import("mermaid")).default;
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", suppressErrorRendering: true, theme: dark() ? "dark" : "default", fontFamily: "inherit" });
        const r = await mermaid.render(`lml-dg-${++seq}`, code.replace(/%%\{[\s\S]*?\}%%/g, "").trim());
        if (live) { setSvg(r.svg); setFailed(false); }
      } catch { if (live) { setSvg(null); setFailed(true); } }
    })();
    return () => { live = false; };
  }, [code]);
  useEffect(() => {
    if (!big) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setBig(false); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [big]);
  if (!svg) return <div className="md-code"><pre><code>{code}</code></pre>{failed && <span className="note">도식을 그릴 수 없어 원문을 표시합니다.</span>}</div>;
  return <>
    <div className="md-diagram"><button type="button" className="md-copy" onClick={(e) => { e.stopPropagation(); setBig(true); }}>크게 보기</button>
      <div role="img" aria-label="도식" dangerouslySetInnerHTML={{ __html: svg }} /></div>
    {big && <div className="md-diagram-big" role="dialog" aria-label="도식 크게 보기" onClick={(e) => { e.stopPropagation(); setBig(false); }}>
      <div dangerouslySetInnerHTML={{ __html: svg }} /></div>}
  </>;
}
