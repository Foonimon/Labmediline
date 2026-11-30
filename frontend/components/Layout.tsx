"use client";
import { PointerEvent as RPE, useCallback, useEffect } from "react";

/**
 * A33 §10 화면 영역 크기 조절 — PC(≥992px) 전용. 모바일은 기존 반응형 유지.
 * 크기는 CSS 변수(--side-w, --rpanel-w, --composer-h)로 적용하고 사용자 ID별로 브라우저에 저장한다.
 * 저장소가 막혀 있어도(사생활 모드 등) 기본 레이아웃으로 정상 동작한다.
 */
export type LayoutKey = "side-w" | "rpanel-w" | "composer-h" | "slot-h";
const LIMITS: Record<LayoutKey, [number, number]> = { "side-w": [200, 420], "rpanel-w": [280, 720], "composer-h": [26, 360], "slot-h": [100, 720] };
const COLLAPSE: LayoutKey[] = ["side-w", "rpanel-w"];
let uid = "anon";
const storeKey = () => `lml.layout.v1.${uid}`;

function read(): Record<string, number | "collapsed"> {
  try { return JSON.parse(localStorage.getItem(storeKey()) || "{}"); } catch { return {}; }
}
function write(v: Record<string, number | "collapsed">) {
  try { localStorage.setItem(storeKey(), JSON.stringify(v)); } catch { /* 저장 불가 시 현재 화면에만 적용 */ }
}
function apply(v: Record<string, number | "collapsed">) {
  const root = document.documentElement;
  (Object.keys(LIMITS) as LayoutKey[]).forEach((k) => {
    const x = v[k];
    root.toggleAttribute(`data-collapsed-${k}`, x === "collapsed");
    if (typeof x === "number") root.style.setProperty(`--${k}`, `${x}px`); else root.style.removeProperty(`--${k}`);
  });
}

export function useLayoutPrefs(userId?: string) {
  useEffect(() => { uid = userId || "anon"; apply(read()); }, [userId]);
}

export function setLayout(k: LayoutKey, v: number | "collapsed" | null) {
  const cur = read();
  if (v === null) delete cur[k]; else cur[k] = typeof v === "number" ? Math.round(Math.min(LIMITS[k][1], Math.max(LIMITS[k][0], v))) : v;
  write(cur); apply(cur);
}
export function toggleCollapse(k: LayoutKey) { setLayout(k, read()[k] === "collapsed" ? null : "collapsed"); }
export function resetLayout() { write({}); apply({}); }

/** 드래그 핸들. axis=x 는 좌우 너비, y 는 높이. invert=true 면 오른쪽/아래 기준(끌수록 줄어듦). 키보드 화살표도 지원. */
export function Splitter({ k, axis, invert = false, label, className = "" }: { k: LayoutKey; axis: "x" | "y"; invert?: boolean; label: string; className?: string }) {
  const current = useCallback(() => {
    const raw = getComputedStyle(document.documentElement).getPropertyValue(`--${k}`).trim();
    const n = parseFloat(raw);
    if (!isNaN(n) && n > 0) return n;
    const el = document.querySelector(`[data-size="${k}"]`) as HTMLElement | null;
    return el ? (axis === "x" ? el.getBoundingClientRect().width : el.getBoundingClientRect().height) : LIMITS[k][0];
  }, [k, axis]);
  const onDown = (e: RPE<HTMLDivElement>) => {
    e.preventDefault();
    const start = axis === "x" ? e.clientX : e.clientY;
    const base = current();
    const move = (ev: PointerEvent) => {
      const d = (axis === "x" ? ev.clientX : ev.clientY) - start;
      setLayout(k, base + (invert ? -d : d));
    };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); document.body.classList.remove("resizing"); };
    document.body.classList.add("resizing");
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const onKey = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? 48 : 16;
    const grow = axis === "x" ? (invert ? "ArrowLeft" : "ArrowRight") : (invert ? "ArrowUp" : "ArrowDown");
    const shrink = axis === "x" ? (invert ? "ArrowRight" : "ArrowLeft") : (invert ? "ArrowDown" : "ArrowUp");
    if (e.key === grow) { e.preventDefault(); setLayout(k, current() + step); }
    if (e.key === shrink) { e.preventDefault(); setLayout(k, current() - step); }
  };
  return (
    <div className={`splitter ${axis} ${className}`.trim()} role="separator" aria-orientation={axis === "x" ? "vertical" : "horizontal"} aria-label={label}
      tabIndex={0} onPointerDown={onDown} onKeyDown={onKey} onDoubleClick={() => setLayout(k, null)} title={`${label} (더블클릭: 기본값)`} />
  );
}

export function LayoutControls() {
  return (
    <div className="layout-ctl" role="group" aria-label="화면 배치">
      <button className="btn sm ghost" onClick={() => toggleCollapse("side-w")} title="좌측 메뉴 접기/펼치기">◧ 메뉴</button>
      <button className="btn sm ghost" onClick={() => toggleCollapse("rpanel-w")} title="우측 패널 접기/펼치기">◨ 패널</button>
      <button className="btn sm ghost" onClick={resetLayout} title="기본 배치로 되돌리기">기본 배치</button>
    </div>
  );
}
export const COLLAPSIBLE = COLLAPSE;
