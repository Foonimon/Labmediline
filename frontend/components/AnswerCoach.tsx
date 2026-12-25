"use client";
// 직원↔Gemini 대화에서 배우는 답변 개선(Owner 2026-12-25): 배운 규칙·효과·끄기. 대화 원문과 직원 이름은 서버가 보내지 않는다.
import { useEffect, useState } from "react";
import { api, kst } from "@/lib/api";
import { errMsg, Pill, useToast } from "@/components/ui";

const CHANGE: Record<string, string> = { add: "새 규칙", revise: "고쳐 씀", retire: "폐기", harm: "역효과로 중지", escalate: "개발 제안", evidence: "적용 범위 넓힘" };
const RUN: Record<string, string> = { enqueued: "검토를 시작했습니다", running: "이미 검토하고 있습니다", nothing: "지난 검토 뒤 새로 읽을 대화가 없습니다",
  day_limit: "오늘 검토 횟수를 모두 썼습니다", hermes_down: "Hermes 서버가 응답하지 않습니다. 잠시 뒤 다시 눌러 주세요", disabled: "Hermes 또는 대화 검토가 꺼져 있습니다" };

/** 규칙의 지금 상태를 한 문장으로. 재발 0건이어도 붙은 답이 적으면 효과가 있다고 말하지 않는다. */
function effect(r: any): string {
  if (!r.used) return "아직 이 규칙이 붙은 답변이 없습니다";
  if (r.failed) return `붙은 답변 ${r.used}건 중 같은 불만 ${r.failed}건`;
  return r.used >= 20 ? `붙은 답변 ${r.used}건, 같은 불만 없음` : `붙은 답변 ${r.used}건, 아직 판단하기 이름`;
}

export function AnswerCoach({ d, reload }: { d: any; reload: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [old, setOld] = useState(false);
  useEffect(() => {
    if (!d.running) return;
    const t = setInterval(reload, 10000);
    return () => clearInterval(t);
  }, [d.running, reload]);
  const act = async (fn: () => Promise<string>) => {
    setBusy(true);
    try { toast(await fn()); reload(); } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const set = (id: string, action: string, ok: string) => act(async () => { await api.post(`/api/admin/hermes/answer-rules/${id}`, { action }); return ok; });
  const live = d.rules.filter((r: any) => r.status === "ACTIVE");
  const rest = d.rules.filter((r: any) => r.status !== "ACTIVE");
  const l = d.last;
  return <section>
    <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
      <h4 style={{ margin: 0 }}>직원 대화에서 배운 답변 규칙</h4>
      <Pill kind={d.on ? "p-ok" : "p-warn"}>{d.on ? "켜짐" : "꺼짐"}</Pill>
      <button className="btn sm" disabled={busy || d.running || !d.on} onClick={() => act(async () => { const r: any = await api.post("/api/admin/hermes/answer-rules/run", {}); return RUN[r.result] || r.result; })}>
        {d.running ? "대화를 읽는 중…" : "지금 검토"}</button>
    </div>
    <p className="note">Hermes 가 이름·연락처를 가린 대화에서 직원이 답변에 불만족한 곳을 찾아 규칙을 만들고, 규칙을 붙인 뒤에도 같은 불만이 나오면 고쳐 씁니다. 대화 내용과 누가 말했는지는 여기에 보이지 않습니다.</p>
    {l && <p className="note">최근 검토 {kst(l.at)}: {l.error ? "Hermes 답을 받지 못했습니다. 다음 검토 때 다시 읽습니다." :
      `대화 ${l.reviewed || 0}건을 읽고 불만 ${l.unhappy || 0}건 확인${Object.keys(l.changes || {}).length ? ` · ${Object.entries(l.changes).map(([k, n]) => `${CHANGE[k] || k} ${n}건`).join(", ")}` : ""}${
        Object.keys(l.dropped || {}).length ? ` · 서버가 받지 않은 규칙: ${Object.entries(l.dropped).map(([k, n]) => `${k} ${n}건`).join(", ")}` : ""}`}</p>}
    {d.weeks.length > 0 && <p className="note">주별 불만(확인된 불만 / 전체 AI 답변): {d.weeks.map((w: any) =>
      `${w.week.slice(5).replace("-", "/")}부터 ${w.unhappy}/${w.answers}건${w.answers ? `(${(w.unhappy / w.answers * 100).toFixed(1)}%)` : ""}`).join(" → ")}</p>}
    {d.causes.length > 0 && <p className="note">최근 30일 불만 원인: {d.causes.map((c: any) => `${c.label} ${c.count}건`).join(" · ")}</p>}
    {!live.length ? <p className="note">아직 배운 규칙이 없습니다. 불만이 확인되면 여기에 나타납니다.</p> :
      <ul className="rule-list">{live.map((r: any) => <li key={r.id}>
        <div><b>{r.when}</b><div>{r.do}</div>
          <div className="note">{effect(r)}{r.wording > 1 ? ` · ${r.wording - 1}번 고쳐 씀` : ""}</div></div>
        <div className="row" style={{ gap: 6 }}>
          <Pill kind={r.everyone ? "p-info" : "p-gray"}>{r.everyone ? "모든 직원" : "불만을 말한 직원 1명"}</Pill>
          {!r.everyone && <button className="btn sm" disabled={busy} onClick={() => set(r.id, "share", "모든 직원의 답변에 적용합니다")}>모두에게 적용</button>}
          <button className="btn sm" disabled={busy} onClick={() => set(r.id, "off", "규칙을 껐습니다. Hermes 가 다시 만들지 않습니다")}>끄기</button>
        </div></li>)}</ul>}
    {rest.length > 0 && <><button className="btn sm" onClick={() => setOld(!old)} aria-expanded={old}>적용하지 않는 규칙 {rest.length}개 {old ? "접기" : "보기"}</button>
      {old && <ul className="rule-list">{rest.map((r: any) => <li key={r.id}>
        <div><b>{r.when}</b><div>{r.do}</div><div className="note">{r.label} · {effect(r)}</div></div>
        <button className="btn sm" disabled={busy} onClick={() => set(r.id, "on", "다시 적용합니다")}>다시 켜기</button></li>)}</ul>}</>}
  </section>;
}
