"use client";
// 지시서 §17.1: AI 답변 Markdown 표시(직원 AI 채팅·개인 에이전트·Hermes 공통).
// 안전: 원문 HTML 은 렌더링하지 않음(skipHtml), 링크는 http(s)·mailto·사이트 내부 경로만, 외부 이미지는 불러오지 않음(사이트 /api 이미지 만),
// 모델 출력 안의 지시문은 화면 글자일 뿐 실행하지 않는다.
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import { isValidElement, ReactNode, useMemo, useRef, useState } from "react";
import { Diagram } from "@/components/Diagram";

const SAFE_LINK = /^(https?:\/\/|mailto:|\/(?!\/)|#)/i;
export const safeUrl = (u: string) => (SAFE_LINK.test((u || "").trim()) ? u : "");
const SAFE_IMG = /^\/api\//;

function plain(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(plain).join("");
  if (isValidElement(node)) return plain((node.props as { children?: ReactNode }).children);
  return "";
}

const slug = (s: string) => s.trim().toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").slice(0, 60) || "h";

async function copyText(t: string) {
  try { await navigator.clipboard.writeText(t); return true; } catch { return false; }
}

function CopyBtn({ get, label = "복사" }: { get: () => string; label?: string }) {
  const [done, setDone] = useState(false);
  return <button type="button" className="md-copy" onClick={async (e) => { e.stopPropagation(); if (await copyText(get())) { setDone(true); setTimeout(() => setDone(false), 1200); } }}>
    {done ? "복사됨" : label}</button>;
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const code = plain(children).replace(/\n$/, "");
  const lang = isValidElement(children) ? String((children.props as { className?: string }).className || "") : "";
  if (/\blanguage-mermaid\b/.test(lang)) return <Diagram code={code} />;
  if (/\blanguage-svg\b/.test(lang)) return <Diagram code={code} svg />;
  return <div className="md-code"><CopyBtn get={() => code} label="코드 복사" /><pre><code>{code}</code></pre></div>;
}

function Table({ children }: { children?: ReactNode }) {
  const ref = useRef<HTMLTableElement>(null);
  const tsv = () => Array.from(ref.current?.rows || []).map((r) => Array.from(r.cells).map((c) => c.innerText.replace(/\s+/g, " ").trim()).join("\t")).join("\n");
  return <div className="md-table"><CopyBtn get={tsv} label="표 복사" /><div className="tbl"><table ref={ref}>{children}</table></div></div>;
}

/** 목차용 제목(코드 블록 밖 #·##·###) — id 는 제목 글자에서(화면 제목과 같은 규칙) */
function headings(src: string): { level: number; text: string; id: string }[] {
  const out: { level: number; text: string; id: string }[] = [];
  let inCode = false;
  for (const line of src.split("\n")) {
    if (/^\s*```/.test(line)) { inCode = !inCode; continue; }
    const m = !inCode && /^(#{1,3})\s+(.+?)\s*#*\s*$/.exec(line);
    if (m) {
      const text = m[2].replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[*_`~]/g, "");
      out.push({ level: m[1].length, text, id: slug(text) });
    }
  }
  return out;
}

function mkHeading(Tag: "h1" | "h2" | "h3", prefix: string) {
  return function Heading({ children }: { children?: ReactNode }) {
    return <Tag id={`${prefix}-${slug(plain(children))}`}>{children}</Tag>;
  };
}

const PLUGINS = [remarkGfm, remarkBreaks];
// 고정 객체: 렌더마다 새로 만들면 도식·표가 매번 다시 그려진다(화면 3초 갱신)
const BASE: Components = {
  a: ({ href, children }) => href ? <a href={href} target={href.startsWith("/") || href.startsWith("#") ? undefined : "_blank"} rel="noopener noreferrer nofollow">{children}</a> : <span>{children}</span>,
  img: ({ src: s, alt }) => typeof s === "string" && SAFE_IMG.test(s)
    ? <a href={s} target="_blank" rel="noopener noreferrer"><img src={s} alt={alt || "이미지"} className="md-img" /></a>
    : <span className="note">[외부 이미지는 표시하지 않음{alt ? `: ${alt}` : ""}]</span>,
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
  table: ({ children }) => <Table>{children}</Table>,
};

export function Markdown({ text, idPrefix = "md", actions = false, filename = "답변" }: { text: string; idPrefix?: string; actions?: boolean; filename?: string }) {
  const src = text || "";
  const hs = useMemo(() => headings(src), [src]);
  const long = src.length > 6000;
  const [open, setOpen] = useState(!long);
  const comps = useMemo(() => ({ h1: mkHeading("h1", idPrefix), h2: mkHeading("h2", idPrefix), h3: mkHeading("h3", idPrefix), ...BASE }), [idPrefix]);
  const download = () => {
    const url = URL.createObjectURL(new Blob([src], { type: "text/markdown;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url; a.download = `${filename}.md`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return <div className="md">
    {hs.length >= 3 && src.length > 1200 && <nav className="md-toc" aria-label="답변 목차">
      <strong>목차</strong>{hs.map((h, i) => <a key={i} href={`#${idPrefix}-${h.id}`} style={{ paddingLeft: (h.level - 1) * 12 }}
        onClick={(e) => { e.preventDefault(); setOpen(true); setTimeout(() => document.getElementById(`${idPrefix}-${h.id}`)?.scrollIntoView({ block: "start", behavior: "smooth" }), 0); }}>{h.text}</a>)}
    </nav>}
    <div className={`md-body${open ? "" : " md-clamp"}`}>
      <ReactMarkdown remarkPlugins={PLUGINS} skipHtml urlTransform={(u) => safeUrl(u)}
        components={comps}>{src}</ReactMarkdown>
    </div>
    {long && <button type="button" className="btn sm" onClick={(e) => { e.stopPropagation(); setOpen(!open); }}>{open ? "접기" : `전체 보기 (${src.length.toLocaleString()}자)`}</button>}
    {actions && <div className="md-actions">
      <CopyBtn get={() => src} label="답변 복사" />
      <button type="button" className="md-copy" onClick={(e) => { e.stopPropagation(); download(); }}>문서로 받기(.md)</button>
    </div>}
  </div>;
}
