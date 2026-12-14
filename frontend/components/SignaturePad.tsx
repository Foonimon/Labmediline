"use client";
/** 고객 서명 패드(Owner 2026-12-09 휴대폰 터치 · 12-14 노트북 '그림판처럼' 마우스·터치패드·펜).
 * 획(stroke) 목록으로 그려 되돌리기·굵기 변경·화면 크기 변경 시 다시 그리기가 정확하다. PNG data URL 로 돌려준다(서버 저장은 서명본 저장 시에만). */
import { useEffect, useRef, useState } from "react";

type Pt = [number, number];
type Stroke = { w: number; pts: Pt[] };
const WIDTHS: [string, number][] = [["가늘게", 1.8], ["보통", 2.8], ["굵게", 4.2]];

export function SignaturePad({ onChange, height }: { onChange: (dataUrl: string | null) => void; height?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const strokes = useRef<Stroke[]>([]);
  const cur = useRef<Stroke | null>(null);
  const [count, setCount] = useState(0);            // 획 수(빈 상태·되돌리기 버튼 표시용)
  const [pen, setPen] = useState(2.8);
  // 노트북·PC(넓은 화면)는 큰 서명 칸, 휴대폰은 180px
  const [h, setH] = useState(height ?? 180);
  useEffect(() => { if (!height) setH(window.innerWidth >= 900 ? 280 : 180); }, [height]);

  const paint = (g: CanvasRenderingContext2D, s: Stroke) => {
    g.lineWidth = s.w; g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = "#111"; g.fillStyle = "#111";
    const p = s.pts;
    if (p.length === 1) { g.beginPath(); g.arc(p[0][0], p[0][1], s.w / 2, 0, Math.PI * 2); g.fill(); return; }
    g.beginPath(); g.moveTo(p[0][0], p[0][1]);
    for (let i = 1; i < p.length - 1; i++) {   // 중간점 곡선으로 부드럽게(마우스 각진 선 완화)
      const mx = (p[i][0] + p[i + 1][0]) / 2, my = (p[i][1] + p[i + 1][1]) / 2;
      g.quadraticCurveTo(p[i][0], p[i][1], mx, my);
    }
    g.lineTo(p[p.length - 1][0], p[p.length - 1][1]); g.stroke();
  };
  const redraw = () => {
    const c = ref.current; if (!c) return;
    const g = c.getContext("2d")!;
    g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height); g.restore();
    strokes.current.forEach((s) => paint(g, s));
  };
  const emit = () => onChange(strokes.current.length ? ref.current!.toDataURL("image/png") : null);

  useEffect(() => {
    // 휴대폰 흔들림 방지: 폭이 바뀔 때만 캔버스를 다시 만들고(주소창 높이 변화 무시) 획을 다시 그린다. 캔버스 위 터치는 스크롤로 전달하지 않음.
    const c = ref.current!;
    let lastW = 0;
    const fit = () => {
      const w = Math.round(c.clientWidth);
      if (!w || w === lastW) return;
      const sx = lastW ? w / lastW : 1;
      if (lastW && sx !== 1) strokes.current = strokes.current.map((s) => ({ ...s, pts: s.pts.map(([x, y]) => [x * sx, y] as Pt) }));
      lastW = w;
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
      c.getContext("2d")!.setTransform(dpr, 0, 0, dpr, 0, 0);
      redraw();
    };
    fit();
    const ro = new ResizeObserver(() => fit());
    ro.observe(c);
    const stop = (e: TouchEvent) => { if (e.cancelable) e.preventDefault(); };
    c.addEventListener("touchstart", stop, { passive: false });
    c.addEventListener("touchmove", stop, { passive: false });
    return () => { ro.disconnect(); c.removeEventListener("touchstart", stop); c.removeEventListener("touchmove", stop); };
  }, [h]);  // eslint-disable-line react-hooks/exhaustive-deps

  const pt = (e: React.PointerEvent): Pt => { const r = ref.current!.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const down = (e: React.PointerEvent) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;   // 마우스 왼쪽 버튼만
    e.preventDefault(); ref.current!.setPointerCapture(e.pointerId); ref.current!.focus();
    cur.current = { w: e.pointerType === "pen" && e.pressure ? pen * (0.6 + e.pressure) : pen, pts: [pt(e)] };
    paint(ref.current!.getContext("2d")!, cur.current);
  };
  const move = (e: React.PointerEvent) => {
    if (!cur.current) return;
    e.preventDefault();
    const evs = (e.nativeEvent as PointerEvent).getCoalescedEvents?.() || [];   // 빠른 마우스 이동도 끊기지 않게
    const r = ref.current!.getBoundingClientRect();
    const add: Pt[] = evs.length ? evs.map((x) => [x.clientX - r.left, x.clientY - r.top] as Pt) : [pt(e)];
    const g = ref.current!.getContext("2d")!;
    const s = cur.current; const prev = s.pts[s.pts.length - 1];
    g.lineWidth = s.w; g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = "#111";
    g.beginPath(); g.moveTo(prev[0], prev[1]); add.forEach(([x, y]) => g.lineTo(x, y)); g.stroke();
    s.pts.push(...add);
  };
  const up = () => {
    if (!cur.current) return;
    strokes.current.push(cur.current); cur.current = null;
    redraw(); setCount(strokes.current.length); emit();
  };
  const undo = () => { strokes.current.pop(); redraw(); setCount(strokes.current.length); emit(); };
  const clear = () => { strokes.current = []; redraw(); setCount(0); emit(); };
  const key = (e: React.KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); } };

  return (
    <div>
      <div style={{ position: "relative", border: "1px dashed var(--line-2)", borderRadius: 12, background: "#fff", overscrollBehavior: "contain", touchAction: "none", userSelect: "none", WebkitUserSelect: "none" }}>
        <canvas ref={ref} tabIndex={0} onKeyDown={key} aria-label="고객 서명 입력(마우스·터치패드·손가락·펜)" style={{ width: "100%", height: h, display: "block", touchAction: "none", borderRadius: 12, cursor: "crosshair", outline: "none", WebkitTouchCallout: "none" } as React.CSSProperties}
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} />
        {count === 0 && <span style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#999", pointerEvents: "none", fontSize: ".9rem", textAlign: "center", padding: 8 }}>
          여기에 서명하세요 — 휴대폰은 손가락, 노트북은 마우스·터치패드를 누른 채로 그리기</span>}
      </div>
      <div className="row" style={{ marginTop: 6, flexWrap: "wrap", gap: 6 }}>
        <button type="button" className="btn sm" onClick={undo} disabled={count === 0} title="마지막 획 지우기(Ctrl+Z)">되돌리기</button>
        <button type="button" className="btn sm" onClick={clear} disabled={count === 0}>모두 지우기</button>
        <span className="note">펜 굵기</span>
        {WIDTHS.map(([lb, w]) => <button key={lb} type="button" className={pen === w ? "btn sm pri" : "btn sm"} onClick={() => setPen(w)}>{lb}</button>)}
      </div>
    </div>
  );
}
