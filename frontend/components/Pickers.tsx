"use client";
import { KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { api, qs } from "@/lib/api";

/**
 * A33 §15 검색형 선택(자동완성). 서버 검색(/api/lookup/*)만 사용하고 전체 목록을 내려받지 않는다.
 * 키보드(↑↓ Enter Esc)·마우스 선택, 초기화 버튼. 거래처·장비 이력, 일정, 업무 기록, 직접 등록 화면에서 재사용한다.
 */
type Opt = { id: string; label: string; sub?: string; raw: any };

function Combo({ label, placeholder, value, onChange, fetcher, deps = [] }: {
  label: string; placeholder: string; value: Opt | null; onChange: (o: Opt | null) => void;
  fetcher: (q: string) => Promise<{ opts: Opt[]; more: boolean }>; deps?: unknown[];
}) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [opts, setOpts] = useState<Opt[]>([]);
  const [more, setMore] = useState(false);
  const [hi, setHi] = useState(0);
  const [busy, setBusy] = useState(false);
  const lid = useId();
  const seq = useRef(0);
  useEffect(() => {
    if (!open) return;
    const n = ++seq.current;
    setBusy(true);
    const t = setTimeout(() => {
      fetcher(q).then((r) => { if (n === seq.current) { setOpts(r.opts); setMore(r.more); setHi(0); } })
        .catch(() => { if (n === seq.current) setOpts([]); }).finally(() => n === seq.current && setBusy(false));
    }, 200);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, open, ...deps]);
  const pick = (o: Opt) => { onChange(o); setOpen(false); setQ(""); };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setHi((h) => Math.min(h + 1, opts.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
    else if (e.key === "Enter" && open && opts[hi]) { e.preventDefault(); pick(opts[hi]); }
    else if (e.key === "Escape") { setOpen(false); }
  };
  return (
    <div className="combo">
      <input className="input" role="combobox" aria-label={label} aria-expanded={open} aria-controls={lid} aria-autocomplete="list"
        aria-activedescendant={open && opts[hi] ? `${lid}-${hi}` : undefined}
        placeholder={value ? "" : placeholder} value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setOpts([]); setBusy(true); }} onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)} onKeyDown={onKey} />
      {value && <button type="button" className="combo-clear" aria-label={`${label} 선택 초기화`} onClick={() => { onChange(null); setQ(""); }}>×</button>}
      {value && !q && <span className="combo-val" aria-hidden="true">{value.label}</span>}
      {open && (
        <ul id={lid} role="listbox" className="combo-list">
          {busy && opts.length === 0 && <li className="note">검색 중…</li>}
          {!busy && opts.length === 0 && <li className="note">결과 없음</li>}
          {opts.map((o, i) => (
            <li key={o.id} id={`${lid}-${i}`} role="option" aria-selected={i === hi} className={i === hi ? "on" : ""}
              onMouseDown={(e) => { e.preventDefault(); pick(o); }} onMouseEnter={() => setHi(i)}>
              <span>{o.label}</span>{o.sub && <small className="note">{o.sub}</small>}
            </li>
          ))}
          {more && <li className="note">더 있습니다 — 검색어를 더 입력하세요</li>}
        </ul>
      )}
    </div>
  );
}

export type CustomerSel = { customer_id: string; label: string } | null;
export type DeviceSel = { device_id: string; customer_id: string; label: string } | null;

export function CustomerPicker({ value, onChange, label = "거래처" }: { value: CustomerSel; onChange: (v: CustomerSel) => void; label?: string }) {
  return (
    <Combo label={label} placeholder="거래처 검색(이름·별칭·지역)" value={value ? { id: value.customer_id, label: value.label, raw: value } : null}
      onChange={(o) => onChange(o ? { customer_id: o.id, label: o.label } : null)}
      fetcher={async (q) => {
        const r = await api.get("/api/lookup/customers" + qs({ q, limit: 20 }));
        return { more: r.truncated, opts: r.items.map((c: any) => ({ id: c.customer_id, raw: c,
          label: c.canonical_name + (c.region ? ` (${c.region})` : ""),
          sub: `장비 ${c.device_count}대${c.same_name ? " · 동명 거래처 있음" : ""}` })) };
      }} />
  );
}

export function DevicePicker({ value, onChange, customerId, includeInactive = false, label = "장비" }: {
  value: DeviceSel; onChange: (v: DeviceSel) => void; customerId?: string | null; includeInactive?: boolean; label?: string;
}) {
  // 거래처가 바뀌면 그 거래처에 연결되지 않은 장비 선택은 초기화한다.
  useEffect(() => { if (value && customerId && value.customer_id !== customerId) onChange(null); }, [customerId, value, onChange]);
  return (
    <Combo label={label} placeholder="장비 검색(제조사·모델·종류·S/N)" deps={[customerId, includeInactive]}
      value={value ? { id: value.device_id, label: value.label, raw: value } : null}
      onChange={(o) => onChange(o ? { device_id: o.id, customer_id: o.raw.customer_id, label: o.label } : null)}
      fetcher={async (q) => {
        const r = await api.get("/api/lookup/devices" + qs({ q, customer_id: customerId || undefined, include_inactive: includeInactive || undefined, limit: 20 }));
        return { more: r.truncated, opts: r.items.map((d: any) => ({ id: d.device_id, raw: d,
          label: `${d.model} ${d.serial_no}`,
          sub: [d.manufacturer, d.category, d.customer_name, d.status !== "ACTIVE" ? `과거 장비(${d.status})` : null].filter(Boolean).join(" · ") })) };
      }} />
  );
}
