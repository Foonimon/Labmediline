"use client";
/** 휴대폰 터치 서명(Owner 2026-12-09): 손가락·펜·마우스로 그린 서명을 PNG data URL 로 돌려준다. 서버에는 저장하지 않고 PDF 에만 넣는다. */
import { useEffect, useRef, useState } from "react";

export function SignaturePad({ onChange, height = 180 }: { onChange: (dataUrl: string | null) => void; height?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  const last = useRef<[number, number] | null>(null);
  const [empty, _setEmpty] = useState(true);
  const emptyRef = useRef(true);
  const setEmpty = (v: boolean) => { emptyRef.current = v; _setEmpty(v); };

  useEffect(() => {
    // 휴대폰 흔들림 방지(Owner 2026-12-09): ① 주소창이 접히며 생기는 높이 변화(resize)에는 캔버스를 다시 만들지 않고 폭이 바뀔 때만,
    // 다시 만들 때도 그린 서명을 보존 ② 캔버스 위 터치는 화면·모달 스크롤로 전달하지 않음(passive:false preventDefault)
    const c = ref.current!;
    let lastW = 0;
    const fit = () => {
      const w = Math.round(c.clientWidth);
      if (!w || w === lastW) return;
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      const keep = lastW ? c.toDataURL("image/png") : null;
      lastW = w;
      c.width = Math.round(w * dpr); c.height = Math.round(height * dpr);
      const g = c.getContext("2d")!;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.lineWidth = 2.6; g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = "#111";
      if (keep && !emptyRef.current) { const im = new Image(); im.onload = () => g.drawImage(im, 0, 0, w, height); im.src = keep; }
    };
    fit();
    const ro = new ResizeObserver(() => fit());
    ro.observe(c);
    const stop = (e: TouchEvent) => { if (e.cancelable) e.preventDefault(); };
    c.addEventListener("touchstart", stop, { passive: false });
    c.addEventListener("touchmove", stop, { passive: false });
    return () => { ro.disconnect(); c.removeEventListener("touchstart", stop); c.removeEventListener("touchmove", stop); };
  }, [height]);  // eslint-disable-line react-hooks/exhaustive-deps

  const pt = (e: React.PointerEvent): [number, number] => { const r = ref.current!.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const down = (e: React.PointerEvent) => {
    e.preventDefault(); ref.current!.setPointerCapture(e.pointerId);
    drawing.current = true; last.current = pt(e);
    const g = ref.current!.getContext("2d")!; const [x, y] = last.current;
    g.beginPath(); g.arc(x, y, 1.2, 0, Math.PI * 2); g.fillStyle = "#111"; g.fill();
  };
  const move = (e: React.PointerEvent) => {
    if (!drawing.current || !last.current) return;
    e.preventDefault();
    const g = ref.current!.getContext("2d")!; const p = pt(e);
    g.beginPath(); g.moveTo(last.current[0], last.current[1]); g.lineTo(p[0], p[1]); g.stroke();
    last.current = p; if (empty) setEmpty(false);
  };
  const up = () => {
    if (!drawing.current) return;
    drawing.current = false; last.current = null; setEmpty(false);
    onChange(ref.current!.toDataURL("image/png"));
  };
  const clear = () => {
    const c = ref.current!; const g = c.getContext("2d")!;
    g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height); g.restore();
    setEmpty(true); onChange(null);
  };
  return (
    <div>
      <div style={{ position: "relative", border: "1px dashed var(--line-2)", borderRadius: 12, background: "#fff", overscrollBehavior: "contain", touchAction: "none", userSelect: "none", WebkitUserSelect: "none" }}>
        <canvas ref={ref} aria-label="고객 서명 입력" style={{ width: "100%", height, display: "block", touchAction: "none", borderRadius: 12, cursor: "crosshair", WebkitTouchCallout: "none" } as React.CSSProperties}
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={up} />
        {empty && <span style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#999", pointerEvents: "none", fontSize: ".9rem" }}>여기에 손가락으로 서명하세요</span>}
      </div>
      <div className="row" style={{ marginTop: 6 }}><button type="button" className="btn sm" onClick={clear}>지우기</button></div>
    </div>
  );
}
