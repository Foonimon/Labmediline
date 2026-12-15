"use client";
/** 사내 DB 지식 그래프(Owner 2026-12-15) — 병원·장비 모델·증상 분류·증상 핵심어·서비스리포트를 그물로.
 *  같은 증상·같은 장비끼리 모이고, 노드를 누르면 연결된 것과 유사 리포트가 보인다. 값은 서버 계산(권한 범위 안). */
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Guard, useApi } from "@/components/ui";

type N = { id: string; type: string; label: string; weight: number; [k: string]: any };
type E = { source: string; target: string; weight: number };
const COLOR: Record<string, string> = { customer: "#3b82f6", model: "#10b981", symptom: "#ef4444", keyword: "#f59e0b", report: "#8b5cf6" };
const NAME: Record<string, string> = { customer: "병원", model: "장비 모델", symptom: "증상 분류", keyword: "증상 핵심어", report: "서비스리포트" };

export default function GraphPage() {
  const q = useApi<any>("/api/graph");
  return <div className="page">
    <div className="head"><div><h1>지식 그래프</h1>
      <p>병원 · 장비 모델 · 증상 · 서비스리포트의 연결입니다. 같은 증상(분류·핵심어)과 같은 장비를 쓰는 리포트끼리 모입니다. 노드를 누르면 연결된 것과 유사 리포트가 오른쪽에 나옵니다. 직원 AI(Gemini)·Hermes 도 같은 그래프로 유사 사례를 찾습니다.</p></div></div>
    <Guard q={q} what="그래프 계산 중">{(g: any) => <Graph g={g} />}</Guard>
  </div>;
}

function Graph({ g }: { g: { nodes: N[]; edges: E[]; counts: Record<string, number> } }) {
  const [on, setOn] = useState<Record<string, boolean>>({ customer: true, model: true, symptom: true, keyword: true, report: true });
  const [hideLonely, setHideLonely] = useState(true);
  const [sel, setSel] = useState<string | null>(null);
  const [term, setTerm] = useState("");
  const [info, setInfo] = useState<any>(null);
  const [sem, setSem] = useState<any>(null);   // v2.4 의미 기반 사례 검색 결과
  const findSimilar = () => { const t = term.trim(); if (!t) return; setSem({ loading: true, q: t });
    api.get<any>(`/api/graph/semantic?q=${encodeURIComponent(t)}`).then((r) => setSem({ ...r, q: t })).catch(() => setSem({ q: t, items: [], error: true })); };
  const cv = useRef<HTMLCanvasElement>(null);
  const view = useRef({ x: 0, y: 0, k: 1 });
  // 보이는 노드: 종류 필터 + (기본) 리포트·증상과 이어지지 않은 병원·모델은 숨김(1,800대 장비 그물 정리)
  const { nodes, edges } = useMemo(() => {
    const deg: Record<string, number> = {};
    const rel: Record<string, boolean> = {};
    for (const e of g.edges) {
      deg[e.source] = (deg[e.source] || 0) + 1; deg[e.target] = (deg[e.target] || 0) + 1;
      if (/^[rsk]:/.test(e.source) || /^[rsk]:/.test(e.target)) { rel[e.source] = true; rel[e.target] = true; }
    }
    const keep = new Set(g.nodes.filter((n) => on[n.type] && (!hideLonely || n.type === "report" || n.type === "symptom" || n.type === "keyword" || rel[n.id])).map((n) => n.id));
    // 숨김을 끈 경우 너무 많으면 큰 노드 위주
    const ns = g.nodes.filter((n) => keep.has(n.id)).map((n) => ({ ...n, deg: deg[n.id] || 0 }));
    return { nodes: ns, edges: g.edges.filter((e) => keep.has(e.source) && keep.has(e.target)) };
  }, [g, on, hideLonely]);
  const touched = useRef(false);
  const fit = () => {
    const c = cv.current, P = sim.current.p; if (!c || !nodes.length) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const n of nodes) { const p = P[n.id]; if (!p) continue; x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); }
    const k = Math.min(3, Math.max(0.15, Math.min((c.clientWidth - 60) / (x1 - x0 || 1), (c.clientHeight - 60) / (y1 - y0 || 1))));
    view.current = { x: -(x0 + x1) / 2, y: -(y0 + y1) / 2, k };
  };
  const sim = useRef<{ p: Record<string, { x: number; y: number; vx: number; vy: number }>; t: number }>({ p: {}, t: 0 });
  useEffect(() => {
    const P = sim.current.p;
    for (const n of nodes) if (!P[n.id]) P[n.id] = { x: (Math.random() - 0.5) * 600, y: (Math.random() - 0.5) * 600, vx: 0, vy: 0 };
    sim.current.t = 0;
    let raf = 0;
    const byId: Record<string, any> = Object.fromEntries(nodes.map((n) => [n.id, n]));
    const step = () => {
      const t = ++sim.current.t;
      if (t < 400) {
        const alpha = Math.max(0.02, 1 - t / 400);
        for (let i = 0; i < nodes.length; i++) {            // 반발(가까운 것만 강하게)
          const a = P[nodes[i].id];
          for (let j = i + 1; j < nodes.length; j++) {
            const b = P[nodes[j].id]; let dx = a.x - b.x, dy = a.y - b.y; let d2 = dx * dx + dy * dy || 0.01;
            if (d2 > 90000) continue;
            const f = (900 / d2) * alpha; a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
          }
        }
        for (const e of edges) {                              // 연결 끌림
          const a = P[e.source], b = P[e.target]; if (!a || !b) continue;
          const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) || 1, f = ((d - 40) / d) * 0.02 * alpha;
          a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
        }
        for (const n of nodes) { const p = P[n.id]; p.vx -= p.x * 0.002 * alpha; p.vy -= p.y * 0.002 * alpha; p.x += p.vx; p.y += p.vy; p.vx *= 0.6; p.vy *= 0.6; }
      }
      if ((t === 120 || t === 399) && !touched.current) fit();   // 손대기 전엔 전체가 화면에 들어오게
      drawRef.current(byId);   // 최신 선택·검색 강조를 쓰는 draw(클로저 고정 방지)
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [nodes, edges]);  // eslint-disable-line react-hooks/exhaustive-deps
  const radius = (n: any) => Math.min(18, 3 + Math.sqrt(n.deg || 1) * 1.6);
  const hl = useMemo(() => {
    if (!sel) return null;
    const s = new Set([sel]);
    for (const e of edges) { if (e.source === sel) s.add(e.target); if (e.target === sel) s.add(e.source); }
    return s;
  }, [sel, edges]);
  const termHit = useMemo(() => { const t = term.replace(/\s+/g, "").toLowerCase(); return t ? new Set(nodes.filter((n) => n.label.replace(/\s+/g, "").toLowerCase().includes(t)).map((n) => n.id)) : null; }, [term, nodes]);
  function draw(byId: Record<string, any>) {
    const c = cv.current; if (!c) return;
    const dpr = window.devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight;
    if (c.width !== W * dpr) { c.width = W * dpr; c.height = H * dpr; }
    const g2 = c.getContext("2d")!; g2.setTransform(dpr, 0, 0, dpr, 0, 0); g2.clearRect(0, 0, W, H);
    const v = view.current, P = sim.current.p;
    const X = (x: number) => W / 2 + (x + v.x) * v.k, Y = (y: number) => H / 2 + (y + v.y) * v.k;
    g2.lineWidth = 0.6;
    for (const e of edges) {
      const a = P[e.source], b = P[e.target]; if (!a || !b) continue;
      const lit = hl && hl.has(e.source) && hl.has(e.target) && (e.source === sel || e.target === sel);
      g2.strokeStyle = lit ? "rgba(239,68,68,.75)" : hl ? "rgba(140,150,160,.08)" : "rgba(140,150,160,.28)";
      g2.beginPath(); g2.moveTo(X(a.x), Y(a.y)); g2.lineTo(X(b.x), Y(b.y)); g2.stroke();
    }
    for (const n of nodes) {
      const p = P[n.id]; if (!p) continue;
      const dim = hl ? !hl.has(n.id) : !!(termHit && !termHit.has(n.id));   // 선택 중이면 연결 기준, 아니면 검색어 기준
      g2.globalAlpha = dim ? 0.15 : 1; g2.fillStyle = COLOR[n.type] || "#999";
      g2.beginPath(); g2.arc(X(p.x), Y(p.y), radius(n) * Math.sqrt(v.k), 0, Math.PI * 2); g2.fill();
      if (n.id === sel) { g2.strokeStyle = "#111"; g2.lineWidth = 2; g2.stroke(); g2.lineWidth = 0.6; }
      if (!dim && (radius(n) > 7 || v.k > 1.6 || (hl && hl.has(n.id)) || (termHit && termHit.has(n.id)))) {
        g2.fillStyle = getComputedStyle(document.body).color; g2.font = "11px sans-serif"; g2.fillText(n.label.slice(0, 18), X(p.x) + radius(n) + 2, Y(p.y) + 3);
      }
    }
    g2.globalAlpha = 1;
  }
  const drawRef = useRef(draw);
  drawRef.current = draw;
  const pick = (cx: number, cy: number, touch = false) => {
    const c = cv.current!, r = c.getBoundingClientRect(), v = view.current, P = sim.current.p;
    const mx = (cx - r.left - c.clientWidth / 2) / v.k - v.x, my = (cy - r.top - c.clientHeight / 2) / v.k - v.y;
    let best: any = null, bd = 1e9;
    for (const n of nodes) { const p = P[n.id]; if (!p) continue; const d = (p.x - mx) ** 2 + (p.y - my) ** 2; if (d < bd) { bd = d; best = n; } }
    const tol = touch ? 16 : 6;   // 손가락은 넉넉하게
    if (best && Math.sqrt(bd) * v.k < radius(best) * Math.sqrt(v.k) + tol) open(best.id); else { setSel(null); setInfo(null); }
  };
  // 화면 한 점(sx, sy: 캔버스 기준)을 고정한 채 확대·축소
  const zoomAt = (sx: number, sy: number, f: number) => {
    const c = cv.current!, v = view.current;
    const wx = (sx - c.clientWidth / 2) / v.k - v.x, wy = (sy - c.clientHeight / 2) / v.k - v.y;
    v.k = Math.min(6, Math.max(0.15, v.k * f));
    v.x = (sx - c.clientWidth / 2) / v.k - wx; v.y = (sy - c.clientHeight / 2) / v.k - wy;
  };
  // 포인터(마우스·손가락) — 한 손가락/마우스 끌기 = 이동, 두 손가락 = 벌리고 오므려 확대·축소 + 함께 끌어 이동
  const ptrs = useRef(new Map<number, { x: number; y: number }>());
  const gest = useRef<{ moved: boolean; dist: number; mx: number; my: number } | null>(null);
  const local = (x: number, y: number) => { const r = cv.current!.getBoundingClientRect(); return { x: x - r.left, y: y - r.top }; };
  const twoState = () => {
    const [a, b] = Array.from(ptrs.current.values());
    return { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2 };
  };
  const onDown = (e: React.PointerEvent) => {
    touched.current = true;
    (e.target as Element).setPointerCapture?.(e.pointerId);
    ptrs.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptrs.current.size === 2) gest.current = { moved: true, ...twoState() };   // 두 손가락이면 고르기 아님
    else if (ptrs.current.size === 1) gest.current = { moved: false, dist: 0, mx: e.clientX, my: e.clientY };
  };
  const onMove = (e: React.PointerEvent) => {
    const g = gest.current; if (!g || !ptrs.current.has(e.pointerId)) return;
    ptrs.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const v = view.current;
    if (ptrs.current.size >= 2) {
      const t = twoState(), m = local(t.mx, t.my);
      v.x += (t.mx - g.mx) / v.k; v.y += (t.my - g.my) / v.k;   // 두 손가락 함께 끌기
      zoomAt(m.x, m.y, t.dist / g.dist);                         // 벌리기·오므리기
      gest.current = { moved: true, ...t };
    } else {
      const dx = e.clientX - g.mx, dy = e.clientY - g.my;
      if (Math.abs(dx) + Math.abs(dy) > 3) g.moved = true;
      v.x += dx / v.k; v.y += dy / v.k; g.mx = e.clientX; g.my = e.clientY;
    }
  };
  const onUp = (e: React.PointerEvent) => {
    const g = gest.current, was = ptrs.current.size;
    ptrs.current.delete(e.pointerId);
    if (was === 1 && g && !g.moved && e.type === "pointerup") pick(e.clientX, e.clientY, e.pointerType !== "mouse");
    if (ptrs.current.size === 1) { const [p] = Array.from(ptrs.current.values()); gest.current = { moved: true, dist: 0, mx: p.x, my: p.y }; }   // 한 손가락 남으면 이어서 이동
    else if (ptrs.current.size === 0) gest.current = null;
  };
  const open = (id: string) => { setSel(id); api.get<any>(`/api/graph/neighbors?node=${encodeURIComponent(id)}`).then(setInfo).catch(() => setInfo(null)); };
  return <div className="kg-wrap">
    <div className="kg-tools">
      <input className="input" placeholder="찾기: 병원·모델·증상(예: R/O, CRP)" value={term} onChange={(e) => setTerm(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") { const t = term.replace(/\s+/g, "").toLowerCase(); const n = nodes.find((x) => x.label.replace(/\s+/g, "").toLowerCase().includes(t)); if (n) { touched.current = true; open(n.id); const p = sim.current.p[n.id]; if (p) view.current = { x: -p.x, y: -p.y, k: 1.1 }; } } }} />
      {Object.keys(NAME).map((k) => <label key={k} className="kg-chip"><input type="checkbox" checked={on[k]} onChange={(e) => setOn({ ...on, [k]: e.target.checked })} />
        <span className="kg-dot" style={{ background: COLOR[k] }} />{NAME[k]} {g.counts[k] ?? 0}</label>)}
      <label className="kg-chip"><input type="checkbox" checked={hideLonely} onChange={(e) => setHideLonely(e.target.checked)} />리포트 없는 병원·장비 숨기기</label>
      <button className="btn sm pri" onClick={findSimilar} disabled={!term.trim()} title="표현이 달라도 비슷한 과거 수리 사례(의미 기반)">비슷한 사례 찾기</button>
      <button className="btn sm" onClick={() => { touched.current = false; fit(); }}>전체 보기</button>
    </div>
    <div className="kg-main">
      <canvas ref={cv} className="kg-canvas"
        onWheel={(e) => { touched.current = true; const m = local(e.clientX, e.clientY); zoomAt(m.x, m.y, e.deltaY < 0 ? 1.15 : 0.87); }}
        onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp} />
      <aside className="kg-side">
        {sem && <div className="kg-sem">
          <div className="row" style={{ justifyContent: "space-between" }}><b>‘{sem.q}’ 비슷한 사례</b><button className="btn sm ghost" onClick={() => setSem(null)}>닫기</button></div>
          {sem.loading ? <div className="note">찾는 중…</div> : sem.error ? <div className="note">찾지 못했습니다(잠시 후 다시)</div> : !sem.items?.length ? <div className="note">비슷한 사례가 없습니다.</div> : <>
            <div className="note">{sem.method === "EMBEDDING" ? "의미 기반(AI 임베딩)" : "글자·증상 사전 유사도"} · 유사도는 계산값, 근거는 각 원본 리포트{sem.query_symptom_class?.length ? ` · 증상 분류: ${sem.query_symptom_class.join(", ")}` : ""}</div>
            {sem.items.map((r: any) => <div key={r.report_id} className="kg-row"><Link href={r.link}>{r.code}</Link> <span className="note">{r.date || ""} · {r.customer || ""}{r.model ? ` · ${r.model}` : ""} · 유사도 {r.similarity}</span>
              <div className="note">증상: {r.symptom}{r.action ? ` / 조치: ${r.action}` : ""}</div></div>)}</>}
        </div>}
        {!info ? <div className="note">노드를 누르면 연결된 병원·장비·증상과 <b>유사 서비스리포트</b>가 여기에 나옵니다. 휠·두 손가락 벌리기=확대, 끌기=이동.</div> : <>
          <div><span className="kg-dot" style={{ background: COLOR[info.node?.type] }} /> <b>{info.node?.label}</b> <span className="note">{NAME[info.node?.type]}</span></div>
          {info.node?.symptom && <div className="note">{info.node.symptom}</div>}
          {info.similar_reports?.length > 0 && <><h3>유사 서비스리포트</h3>{info.similar_reports.map((r: any) => <div key={r.id} className="kg-row">
            <Link href={`/reports/${r.id.slice(2)}`}>{r.label}</Link> <span className="note">{r.date || ""} · 공유: {(r.shared || []).join(", ") || "같은 장비"}</span>
            {r.symptom && <div className="note">{r.symptom}</div>}</div>)}</>}
          <h3>연결</h3>{info.neighbors?.map((n: any) => <div key={n.id} className="kg-row"><button className="linklike" onClick={() => open(n.id)}>
            <span className="kg-dot" style={{ background: COLOR[n.type] }} />{n.label}</button> <span className="note">{NAME[n.type]}{n.weight > 1 ? ` · ${n.weight}` : ""}</span></div>)}
        </>}
      </aside>
    </div>
  </div>;
}
