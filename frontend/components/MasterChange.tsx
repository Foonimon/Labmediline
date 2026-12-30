"use client";
import { useEffect, useState } from "react";
import { api, kst, qs } from "@/lib/api";
import { errMsg, Pill, useToast } from "@/components/ui";
import { useMe } from "@/components/Shell";
import { ActivityCard } from "@/components/Activity";

export const MC_STATUS: Record<string, [string, string]> = {
  DRAFT: ["작성 중(미제출)", "p-gray"], PROPOSED: ["관리자 승인 대기", "p-warn"], APPLIED: ["승인·정본 반영", "p-ok"],
  REJECTED: ["반려", "p-bad"], CANCELLED: ["취소", "p-gray"],
};
export const McStatus = ({ s }: { s: string }) => <Pill kind={MC_STATUS[s]?.[1] || "p-gray"}>{MC_STATUS[s]?.[0] || s}</Pill>;

function Picker({ type, value, label, onPick, customerId }: { type: "CUSTOMER" | "DEVICE"; value?: string | null; label?: string | null; onPick: (id: string, label: string) => void; customerId?: string }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<any[]>([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => api.get(`/api/master-changes/targets` + qs({ target_type: type, q, customer_id: customerId })).then((d) => setItems(d.items)).catch(() => setItems([])), 200);
    return () => clearTimeout(t);
  }, [q, open, type, customerId]);
  return (
    <div className="mc-pick">
      <button type="button" className="btn sm" onClick={() => setOpen(!open)}>{value ? (label || "선택됨") : type === "CUSTOMER" ? "거래처 선택" : "장비 선택"} ▾</button>
      {open && (
        <div className="mc-drop">
          <input className="input" autoFocus placeholder={type === "CUSTOMER" ? "거래처명 검색" : "S/N·모델·거래처 검색"} value={q} onChange={(e) => setQ(e.target.value)} />
          {items.map((it) => <button type="button" key={it.id} className="mc-opt" onClick={() => { onPick(it.id, it.label); setOpen(false); }}>{it.label}</button>)}
          {items.length === 0 && <div className="note">결과 없음 (권한 범위 안에서만 검색)</div>}
        </div>
      )}
    </div>
  );
}

export function MasterChangeCard({ id, onChanged }: { id: string; onChanged?: () => void }) {
  const me = useMe();
  const toast = useToast();
  const [r, setR] = useState<any>(null);
  const [form, setForm] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [setup, setSetup] = useState<any>({ record: true });   // 신규 거래처 세팅 업무 활동(등록과 함께 저장)
  const load = () => api.get(`/api/master-changes/${id}`).then((d) => {
    setR(d);
    setSetup({ record: true, ...(d.parse_notes?.find((n: any) => n?.setup)?.setup || {}) });
    setForm({ kind: d.kind, target_type: d.target_type, target_id: d.target_id, target_label: d.target_label, reason: d.reason || "",
              rows: Object.entries(d.changes).map(([f, v]: any) => ({ f, nv: v.new ?? "", nl: v.new_label || null, cur: v.current ?? v.old ?? null, cl: v.old_label || null })) });
  }).catch((e) => toast(errMsg(e), true));
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!r || !form) return <div className="mc-card note">정정 요청 불러오는 중…</div>;
  const mine = r.requested_by_id === me?.user_id;
  const editable = mine && r.status === "DRAFT";
  const fields: Record<string, string> = r.fields;
  const save = async () => {
    const body = { kind: form.kind, target_type: form.target_type, target_id: form.kind === "CREATE" ? "" : form.target_id || "", reason: form.reason,
                   changes: Object.fromEntries(form.rows.filter((x: any) => x.f).map((x: any) => [x.f, x.nv === "" ? null : x.nv])) };
    return api.patch(`/api/master-changes/${id}`, body);
  };
  const isNewCustomer = form.kind === "CREATE" && form.target_type === "CUSTOMER";
  const withSetup = isNewCustomer ? { setup: Object.fromEntries(Object.entries(setup).filter(([, v]) => v !== "")) } : {};
  const act = async (what: "submit" | "cancel" | "approve" | "reject" | "save" | "apply-now") => {
    setBusy(true);
    try {
      if (what === "submit" || what === "save" || what === "apply-now") await save();
      if (what === "submit" && form.kind === "CREATE") {
        // A33 §12: 신규 거래처·장비는 검증 후 바로 등록. 동명 거래처가 있으면 같은 곳인지 직원이 판단(자동 병합 없음).
        try { await api.post(`/api/master-changes/${id}/submit`, withSetup); }
        catch (e: any) {
          if (e?.code !== "DUPLICATE_SUSPECT") throw e;
          if (!window.confirm(`${errMsg(e)}\n\n다른 거래처가 확실하면 [확인]을 누르세요(지역 입력 필요). 같은 곳이면 [취소] 후 기존 거래처를 사용하세요.`)) return;
          await api.post(`/api/master-changes/${id}/submit`, { confirm_new: true, ...withSetup });
        }
        toast(isNewCustomer && setup.record ? "거래처를 등록하고 세팅 업무 활동 초안을 만들었습니다. 내용을 확인해 확정하세요" : "등록했습니다 — 바로 사용할 수 있습니다(등록자·시각·원본 사유는 이력에 보존)");
        await load(); onChanged?.();
        return;
      }
      if (what !== "save") await api.post(`/api/master-changes/${id}/${what}`, what === "approve" || what === "reject" || what === "apply-now" ? { note, ...(what === "apply-now" ? withSetup : {}) } : {});
      toast({ submit: "정본에 반영했습니다(이전 값은 이력에 보존)", cancel: "요청을 취소했습니다", approve: "승인 — 정본에 반영했습니다", reject: "반려했습니다", save: "저장했습니다", "apply-now": "정본에 바로 반영했습니다(이전 값은 이력에 보존)" }[what]);
      await load();
      onChanged?.();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const setRow = (i: number, patch: any) => setForm({ ...form, rows: form.rows.map((x: any, j: number) => (j === i ? { ...x, ...patch } : x)) });
  const unused = Object.keys(fields).filter((f) => !form.rows.some((x: any) => x.f === f));
  return (
    <div className="mc-card" onClick={(e) => e.stopPropagation()}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <b>{r.code} · {r.kind === "CREATE" ? "추가" : "정정"} 요청 ({r.target_type === "CUSTOMER" ? "거래처" : "장비"})</b><McStatus s={r.status} />
      </div>
      {editable ? (
        <>
          <div className="row">
            <select className="input" aria-label="요청 종류" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}><option value="UPDATE">기존 정보 정정</option><option value="CREATE">새로 추가</option></select>
            <select className="input" aria-label="대상 유형" value={form.target_type} onChange={(e) => setForm({ ...form, target_type: e.target.value, target_id: null, target_label: null, rows: [] })}><option value="DEVICE">장비</option><option value="CUSTOMER">거래처</option></select>
            {form.kind === "UPDATE" && <Picker type={form.target_type} value={form.target_id} label={form.target_label} onPick={(i, l) => setForm({ ...form, target_id: i, target_label: l })} />}
          </div>
          {r.parse_notes?.filter((n: any) => typeof n === "string").map((n: string) => <div key={n} className="note">· {n}</div>)}
          {(() => { const o = r.parse_notes?.find((n: any) => n?.device_options); return o && !form.target_id ? (
            <div className="row"><span className="note">후보:</span>{o.device_options.map((d: any) => <button key={d.device_id} type="button" className="btn sm" onClick={() => setForm({ ...form, target_id: d.device_id, target_label: d.label })}>{d.label}</button>)}</div>) : null; })()}
          <table className="mc-tbl"><thead><tr><th>항목</th><th>현재 값</th><th>새 값</th><th></th></tr></thead><tbody>
            {form.rows.map((x: any, i: number) => (
              <tr key={i}>
                <td><select className="input" aria-label="항목" value={x.f} onChange={(e) => setRow(i, { f: e.target.value, nv: "", nl: null })}>{[x.f, ...unused].filter(Boolean).map((f) => <option key={f} value={f}>{fields[f] || f}</option>)}</select></td>
                <td className="note">{form.kind === "CREATE" ? "—" : (x.cl || x.cur) ?? "(없음)"}</td>
                <td>{x.f === "customer_id"
                  ? <Picker type="CUSTOMER" value={x.nv} label={x.nl} onPick={(i2, l) => setRow(i, { nv: i2, nl: l })} />
                  : x.f === "status"
                    ? <select className="input" aria-label="새 상태" value={x.nv} onChange={(e) => setRow(i, { nv: e.target.value })}><option value="">선택</option><option value="ACTIVE">사용 중</option><option value="INACTIVE">미사용</option><option value="DISPOSED">폐기</option></select>
                    : <input className="input" aria-label={`${fields[x.f]} 새 값`} value={x.nv} placeholder="새 값 입력" onChange={(e) => setRow(i, { nv: e.target.value })} />}</td>
                <td><button type="button" className="btn sm" aria-label="항목 삭제" onClick={() => setForm({ ...form, rows: form.rows.filter((_: any, j: number) => j !== i) })}>×</button></td>
              </tr>
            ))}
          </tbody></table>
          {unused.length > 0 && <button type="button" className="btn sm" onClick={() => setForm({ ...form, rows: [...form.rows, { f: unused[0], nv: "", nl: null, cur: null }] })}>+ 항목 추가</button>}
          <textarea className="input" aria-label="사유" rows={2} placeholder="사유·근거 (예: 현장 명판 확인)" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
          {isNewCustomer && <div className="mc-setup">
            <label className="row" style={{ gap: 8 }}><input type="checkbox" checked={setup.record} onChange={(e) => setSetup({ ...setup, record: e.target.checked })} /><b>신규 거래처 세팅 업무 활동도 함께 기록</b></label>
            {setup.record ? <>
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                <label>세팅한 날<input className="input" type="date" value={setup.occurred_on || ""} onChange={(e) => setSetup({ ...setup, occurred_on: e.target.value })} /></label>
                <label>시작<input className="input" type="time" value={setup.start_time || ""} onChange={(e) => setSetup({ ...setup, start_time: e.target.value })} /></label>
                <label>종료<input className="input" type="time" value={setup.end_time || ""} onChange={(e) => setSetup({ ...setup, end_time: e.target.value })} /></label></div>
              <textarea className="input" aria-label="세팅하며 한 일" rows={2} maxLength={2000} placeholder="세팅하며 한 일(선택)" value={setup.detail || ""} onChange={(e) => setSetup({ ...setup, detail: e.target.value })} />
              <span className="note">비워 두면 오늘 날짜와 등록 사실만 적힙니다. 등록한 뒤 내용을 확인해야 확정됩니다.</span>
            </> : <span className="note">예전부터 거래하던 곳을 뒤늦게 등록할 때만 끄세요.</span>}
          </div>}
          <div className="row">
            {me?.role === "ADMIN" && <button className="btn primary" disabled={busy} onClick={() => act("apply-now")}>바로 반영(관리자)</button>}
            <button className={me?.role === "ADMIN" ? "btn" : "btn primary"} disabled={busy} onClick={() => act("submit")}>{form.kind === "CREATE" ? "등록하기" : "저장(바로 반영)"}</button>
            <button className="btn" disabled={busy} onClick={() => act("save")}>임시 저장</button>
            <button className="btn" disabled={busy} onClick={() => act("cancel")}>취소</button>
          </div>
        </>
      ) : (
        <>
          <div className="note">대상: {r.target_label || (r.kind === "CREATE" ? "새 항목" : "미지정")} · 요청 {r.requested_by} · {kst(r.created_at)}</div>
          <table className="mc-tbl"><thead><tr><th>항목</th><th>{r.status === "APPLIED" ? "이전 값" : "요청 당시 값"}</th><th>새 값</th></tr></thead><tbody>
            {Object.entries(r.changes).map(([f, v]: any) => (
              <tr key={f}><td>{v.label}</td><td className="note">{r.kind === "CREATE" ? "—" : (v.old_label || (r.applied?.before?.[f] ?? v.old)) ?? "(없음)"}</td><td><b>{v.new_label || v.new || "—"}</b></td></tr>
            ))}
          </tbody></table>
          {r.reason && <div className="note">사유: {r.reason}</div>}
          {r.setup_activity_id && <ActivityCard id={r.setup_activity_id} />}
          {r.review_note && <div className="note">검토 의견({r.reviewed_by}): {r.review_note}</div>}
          {me?.role === "ADMIN" && r.status === "PROPOSED" && (
            <div className="row">
              <input className="input" aria-label="검토 의견" placeholder="검토 의견(선택)" value={note} onChange={(e) => setNote(e.target.value)} />
              <button className="btn primary" disabled={busy} onClick={() => act("approve")}>승인·반영</button>
              <button className="btn" disabled={busy} onClick={() => act("reject")}>반려</button>
            </div>
          )}
          {mine && r.status === "PROPOSED" && <button className="btn sm" disabled={busy} onClick={() => act("cancel")}>요청 취소</button>}
        </>
      )}
    </div>
  );
}
