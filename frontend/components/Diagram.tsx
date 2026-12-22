"use client";
// Owner 2026-12-22: 답변 안 도식(```mermaid)·그림(```svg)을 이미지로 표시. mermaid 는 도식이 있을 때만 불러온다.
// 안전: mermaid 는 strict(스크립트·클릭 금지)이고 외부 주소가 든 도식은 그리지 않는다. svg 는 <img> 로만 띄워 스크립트·외부 불러오기가 실행되지 않는다.
// 그릴 수 없는 문법은 원문 글자를 그대로 표시한다.
import { useEffect, useState } from "react";

const UNSAFE = /https?:|url\(|\bimg\s*:|<\s*img|@import/i;
let seq = 0;

const dark = () => {
  const m = getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g)?.map(Number) || [255, 255, 255];
  return (m[0] * 299 + m[1] * 587 + m[2] * 114) / 1000 < 128;
};
const dataUrl = (s: string) => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s);
const loadImg = (u: string) => new Promise<HTMLImageElement>((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = u; });

/** 크기·이름공간을 채워 단독 이미지로 쓸 수 있는 SVG 로 정리. SVG 가 아니면 null. */
function standalone(src: string): { text: string; w: number; h: number } | null {
  const el = new DOMParser().parseFromString(/xmlns=/.test(src) ? src : src.replace(/<svg/i, '<svg xmlns="http://www.w3.org/2000/svg"'), "image/svg+xml").documentElement;
  if (el.nodeName.toLowerCase() !== "svg" || el.querySelector("parsererror")) return null;
  const vb = (el.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
  const num = (k: string) => { const v = el.getAttribute(k) || ""; return /%/.test(v) ? 0 : parseFloat(v) || 0; };
  const w = vb.length === 4 && vb[2] > 0 ? vb[2] : num("width") || 800, h = vb.length === 4 && vb[3] > 0 ? vb[3] : num("height") || 600;
  if (vb.length !== 4) el.setAttribute("viewBox", `0 0 ${w} ${h}`);
  el.setAttribute("width", String(w)); el.setAttribute("height", String(h)); el.removeAttribute("style");
  return { text: new XMLSerializer().serializeToString(el), w, h };
}

async function savePng(svg: string, white: boolean) {
  const s = standalone(svg);
  if (!s) return;
  const img = await loadImg(dataUrl(s.text));
  const k = Math.min(3, 4000 / Math.max(s.w, s.h), Math.max(1, 1600 / s.w)), c = document.createElement("canvas");
  c.width = Math.round(s.w * k); c.height = Math.round(s.h * k);
  const g = c.getContext("2d")!;
  g.fillStyle = white ? "#fff" : getComputedStyle(document.body).backgroundColor; g.fillRect(0, 0, c.width, c.height);
  g.drawImage(img, 0, 0, c.width, c.height);
  const a = document.createElement("a");
  a.href = c.toDataURL("image/png"); a.download = "도식.png"; a.click();
}

export function Diagram({ code, svg: raw = false }: { code: string; svg?: boolean }) {
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [big, setBig] = useState(false);
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        let out: string;
        if (raw) {
          const s = standalone(code);
          if (!s) throw new Error("not svg");
          await loadImg(dataUrl(s.text));
          out = s.text;
        } else {
          if (UNSAFE.test(code)) throw new Error("unsafe");
          const mermaid = (await import("mermaid")).default;
          mermaid.initialize({ startOnLoad: false, securityLevel: "strict", suppressErrorRendering: true, theme: dark() ? "dark" : "default", htmlLabels: false, fontFamily: "sans-serif" });
          out = (await mermaid.render(`lml-dg-${++seq}`, code.replace(/%%\{[\s\S]*?\}%%/g, "").trim())).svg;
        }
        if (live) { setSvg(out); setFailed(false); }
      } catch { if (live) { setSvg(null); setFailed(true); } }
    })();
    return () => { live = false; };
  }, [code, raw]);
  useEffect(() => {
    if (!big) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setBig(false); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [big]);
  if (!svg) return <div className="md-code"><pre><code>{code}</code></pre>{failed && <span className="note">그림으로 그릴 수 없어 원문을 표시합니다.</span>}</div>;
  const pic = raw ? <img src={dataUrl(svg)} alt="AI가 그린 그림" /> : <div role="img" aria-label="도식" dangerouslySetInnerHTML={{ __html: svg }} />;
  return <>
    <div className={`md-diagram${raw ? " raw" : ""}`}><span className="md-diagram-acts">
      <button type="button" className="md-copy" onClick={(e) => { e.stopPropagation(); setBig(true); }}>크게 보기</button>
      <button type="button" className="md-copy" onClick={(e) => { e.stopPropagation(); savePng(svg, raw).catch(() => {}); }}>이미지 저장</button></span>{pic}</div>
    {big && <div className="md-diagram-big" role="dialog" aria-label="도식 크게 보기" onClick={(e) => { e.stopPropagation(); setBig(false); }}>{pic}</div>}
  </>;
}
