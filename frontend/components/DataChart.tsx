"use client";
// 지시서 §20: 서버가 DB 로 계산한 업무 그래프를 코드로 그린다(이미지 생성 아님). 조건·기간·단위·표본 수·근거를 함께 보여 준다.
import { useState } from "react";

type Pt = [string, number];
type Spec = { type: "line" | "bar"; title: string; x: string; y: string; unit?: string | null; series: { name: string; points: Pt[] }[];
  band?: { low: number; high: number } | null; n: number; conditions?: Record<string, string>; source?: string };

const COLORS = ["#2f6fdd", "#d9822b", "#2e9d6a", "#b5476f", "#7b5fd0", "#5f7a8a", "#c2a12c", "#3aa6b9"];
const W = 640, H = 260, L = 52, R = 12, T = 14, B = 46;

export function DataChart({ c }: { c: Spec }) {
  const [table, setTable] = useState(false);
  const xs = Array.from(new Set(c.series.flatMap((s) => s.points.map((p) => p[0])))).sort();
  const vals = c.series.flatMap((s) => s.points.map((p) => p[1])).concat(c.band ? [c.band.low, c.band.high] : []);
  let lo = Math.min(0, ...vals), hi = Math.max(...vals, 1);
  if (c.type === "line") { lo = Math.min(...vals); hi = Math.max(...vals); const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.1 || 1; lo -= pad; hi += pad; }
  const pw = W - L - R, ph = H - T - B;
  const yOf = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  const xi = (x: string) => xs.indexOf(x);
  const step = pw / Math.max(1, xs.length);
  const xOf = (x: string) => L + (c.type === "bar" ? step * xi(x) + step / 2 : (xs.length > 1 ? (pw * xi(x)) / (xs.length - 1) : pw / 2));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => lo + (hi - lo) * f);
  const every = Math.ceil(xs.length / 8);
  const bw = Math.max(2, (step * 0.8) / Math.max(1, c.series.length));
  const fmt = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
  return <figure className="dchart" onClick={(e) => e.stopPropagation()}>
    <figcaption><b>{c.title}</b> <span className="note">표본 {c.n}건 · 서버가 DB 값으로 계산</span></figcaption>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${c.title} 그래프`} style={{ width: "100%", height: "auto" }}>
      {ticks.map((t, i) => <g key={i}><line x1={L} x2={W - R} y1={yOf(t)} y2={yOf(t)} stroke="currentColor" opacity={0.12} />
        <text x={L - 6} y={yOf(t) + 4} fontSize={10} textAnchor="end" fill="currentColor" opacity={0.7}>{fmt(t)}</text></g>)}
      {c.band && <rect x={L} width={pw} y={yOf(c.band.high)} height={Math.max(0, yOf(c.band.low) - yOf(c.band.high))} fill="#2e9d6a" opacity={0.08} />}
      {xs.map((x, i) => i % every === 0 && <text key={x} x={xOf(x)} y={H - B + 16} fontSize={10} textAnchor="middle" fill="currentColor" opacity={0.7}>{x.length > 10 ? x.slice(0, 10) + "…" : x}</text>)}
      <text x={L + pw / 2} y={H - 6} fontSize={11} textAnchor="middle" fill="currentColor" opacity={0.8}>{c.x}</text>
      <text x={12} y={T + ph / 2} fontSize={11} textAnchor="middle" fill="currentColor" opacity={0.8} transform={`rotate(-90 12 ${T + ph / 2})`}>{c.y}</text>
      {c.series.map((s, si) => c.type === "line"
        ? <g key={s.name}><polyline fill="none" stroke={COLORS[si % COLORS.length]} strokeWidth={1.6}
            points={s.points.map((p) => `${xOf(p[0])},${yOf(p[1])}`).join(" ")} />
          {s.points.map((p, k) => <circle key={k} cx={xOf(p[0])} cy={yOf(p[1])} r={2.6} fill={COLORS[si % COLORS.length]}><title>{`${s.name} · ${p[0]} · ${p[1]}${c.unit ? " " + c.unit : ""}`}</title></circle>)}</g>
        : <g key={s.name}>{s.points.map((p, k) => { const x = L + step * xi(p[0]) + step * 0.1 + bw * si; return <rect key={k} x={x} width={bw} y={yOf(Math.max(p[1], 0))} height={Math.abs(yOf(p[1]) - yOf(0))} fill={COLORS[si % COLORS.length]}>
            <title>{`${s.name} · ${p[0]} · ${p[1]}${c.unit ? " " + c.unit : ""}`}</title></rect>; })}</g>)}
    </svg>
    {c.series.length > 1 && <div className="dchart-legend">{c.series.map((s, i) => <span key={s.name}><i style={{ background: COLORS[i % COLORS.length] }} />{s.name}</span>)}</div>}
    <div className="note">{Object.entries(c.conditions || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")}{c.unit ? ` · 단위 ${c.unit}` : ""}{c.band ? ` · 기준 범위 ${c.band.low}~${c.band.high}` : ""} · 근거: {c.source}</div>
    <button type="button" className="md-copy" onClick={() => setTable(!table)}>{table ? "표 닫기" : "데이터 표 보기"}</button>
    {table && <div className="tbl"><table><thead><tr><th>{c.x}</th>{c.series.map((s) => <th key={s.name}>{s.name}</th>)}</tr></thead>
      <tbody>{xs.map((x) => <tr key={x}><td>{x}</td>{c.series.map((s) => <td key={s.name}>{s.points.filter((p) => p[0] === x).map((p) => p[1]).join(", ")}</td>)}</tr>)}</tbody></table></div>}
  </figure>;
}

export function FileCards({ files }: { files: { file_id: string; filename: string; format: string; size: number; url: string; db_registered?: boolean }[] }) {
  return <div className="row" style={{ flexWrap: "wrap", gap: 6, marginTop: 6 }} onClick={(e) => e.stopPropagation()}>
    {files.map((f) => <a key={f.file_id} className="file-card" href={f.url} download={f.filename}>
      <b>📄 {f.filename}</b><span className="note">{f.format} · {(f.size / 1024).toFixed(0)}KB · 생성 완료 · 내려받기 가능 · {f.db_registered ? "DB 등록됨" : "회사 DB 등록 아님"}</span></a>)}
  </div>;
}
