"use client";
/** 장비 비교검사 상관성 그래프(Owner 2026-12-14 — 장비업체 'Reagent analysis performance' 형식).
 *  항목마다 1장: X=기준(병원 원본) · Y=비교 장비, 파란 점=검체, 빨간 선=회귀직선 y=ax+b, R². 값·회귀는 서버 계산값 그대로. */

type Pt = { x: number; y: number; sample?: string };
export type CorrChart = {
  analyte: string; unit?: string | null; customer?: string | null; ref_label: string; comp_label: string; study_date?: string | null;
  points: Pt[]; fit?: { slope: number; intercept: number; r2: number | null; n: number };
};

function niceMax(v: number) {
  if (!(v > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}
const fmt = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1).replace(/\.0$/, "") : v.toFixed(2).replace(/\.?0+$/, ""));

export function CorrelationChart({ c }: { c: CorrChart }) {
  const W = 340, H = 260, L = 46, R = 12, T = 28, B = 44;
  const pw = W - L - R, ph = H - T - B;
  const mx = niceMax(Math.max(...c.points.map((p) => Math.max(p.x, p.y)), 0) * 1.05);
  const sx = (v: number) => L + (v / mx) * pw, sy = (v: number) => T + ph - (v / mx) * ph;
  const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1].map((t) => t * mx);
  const f = c.fit;
  // 회귀직선을 그림 영역(0~mx) 안에서만: y=0·y=mx 경계와 만나는 점으로 자른다
  let line: { x: number; y: number }[] | null = null;
  if (f && f.slope > 0) {
    const x0 = f.intercept < 0 ? -f.intercept / f.slope : 0, x1 = f.slope * mx + f.intercept > mx ? (mx - f.intercept) / f.slope : mx;
    if (x1 > x0) line = [x0, x1].map((x) => ({ x, y: f.slope * x + f.intercept }));
  }
  const unit = c.unit ? `(${c.unit})` : "";
  const eq = f ? `y=${f.slope}x${f.intercept >= 0 ? "+" : ""}${f.intercept}` : "";
  return (
    <figure className="corr-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${c.analyte} 상관성 그래프 ${eq} R²=${f?.r2 ?? "-"}`}>
        <text x={W / 2} y={16} textAnchor="middle" className="corr-title">{c.analyte}</text>
        <rect x={L} y={T} width={pw} height={ph} className="corr-frame" />
        {ticks.map((t, i) => <g key={i}>
          <text x={sx(t)} y={T + ph + 14} textAnchor="middle" className="corr-tick">{fmt(t)}</text>
          <text x={L - 5} y={sy(t) + 3} textAnchor="end" className="corr-tick">{fmt(t)}</text>
        </g>)}
        {line && <line x1={sx(line[0].x)} y1={sy(line[0].y)} x2={sx(line[1].x)} y2={sy(line[1].y)} className="corr-fit" />}
        {c.points.map((p, i) => <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={3.6} className="corr-pt"><title>{`${p.sample ?? ""} X=${p.x} Y=${p.y}`}</title></circle>)}
        {f && <><text x={L + pw - 6} y={T + ph * 0.55} textAnchor="end" className="corr-eq">{eq}</text>
          <text x={L + pw - 6} y={T + ph * 0.55 + 15} textAnchor="end" className="corr-eq">R²={f.r2 ?? "-"} · n={f.n}</text></>}
        <text x={L + pw / 2} y={H - 8} textAnchor="middle" className="corr-axis">{c.ref_label}{unit}</text>
        <text transform={`translate(12 ${T + ph / 2}) rotate(-90)`} textAnchor="middle" className="corr-axis">{c.comp_label}{unit}</text>
      </svg>
    </figure>
  );
}

export function CorrelationCharts({ charts }: { charts: CorrChart[] }) {
  if (!charts?.length) return null;
  const head = charts[0];
  return (
    <div className="corr-wrap">
      <div className="note">{head.customer ? `${head.customer} · ` : ""}비교검사 상관성 · X={head.ref_label} · Y={head.comp_label}{head.study_date ? ` · ${head.study_date}` : ""}</div>
      <div className="corr-grid">{charts.map((c, i) => <CorrelationChart key={i} c={c} />)}</div>
    </div>
  );
}
