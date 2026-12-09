"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export type Box = { page_no: number | null; bbox: number[] | null; bad?: boolean; label?: string };

/** 원본 페이지 이미지(OCR 처리본) + 필드 위치(bbox) 오버레이. 좌표는 page width/height 비율로 환산. */
export function SourceViewer({ documentId, pageCount, pages, boxes = [], page, onPage, admin }: {
  documentId: string; pageCount: number; pages?: { page_no: number; width: number; height: number; ocr_text?: string; confidence?: string; text_source?: string; status?: string; error?: string }[];
  boxes?: Box[]; page: number; onPage: (p: number) => void; admin?: boolean;
}) {
  const [meta, setMeta] = useState<any>(null);
  const [showText, setShowText] = useState(false);
  const [imgErr, setImgErr] = useState(false);
  const p = pages?.find((x) => x.page_no === page) || meta;
  useEffect(() => {
    setImgErr(false);
    if (!pages) api.get(`/api/sources/documents/${documentId}/pages/${page}`).then((d) => setMeta(d.page)).catch(() => setMeta(null));
  }, [documentId, page, pages]);
  const w = p?.width || 1, h = p?.height || 1;
  // DOCX·HWP 는 원본에 쪽 번호·이미지가 없다: 본문 텍스트 '구간'을 보여 주고 원본 파일은 별도로 연다
  const textOnly = p?.text_source === "DOCX_TEXT" || p?.text_source === "HWP_TEXT";
  const unit = textOnly ? "구간" : "쪽";
  return (
    <div className="col">
      <div className="row">
        <button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>◀</button>
        <span className="note num">{page} / {pageCount || 1} {unit}</span>
        <button className="btn sm" disabled={page >= (pageCount || 1)} onClick={() => onPage(page + 1)}>▶</button>
        {admin && <a className="btn sm" href={`/api/sources/documents/${documentId}/original`} target="_blank" rel="noreferrer">원본 파일</a>}
        {!textOnly && <button className="btn sm" onClick={() => setShowText(!showText)}>{showText ? "이미지 보기" : "OCR 텍스트"}</button>}
        {p && <span className="note">{p.text_source === "TEXT_LAYER" ? "PDF 텍스트 레이어" : p.text_source === "BLANK" ? "빈 페이지(글자 없음)" : textOnly ? `${p.text_source === "HWP_TEXT" ? "HWP" : "DOCX"} 원문 텍스트 추출 · 원본에는 쪽 번호가 없습니다` : `OCR 신뢰도 ${p.confidence ?? "—"}`}</span>}
      </div>
      {p?.status === "FAILED" && <div className="state err">이 페이지는 처리 실패: {p.error}</div>}
      {showText || textOnly ? <pre className="code" style={{ maxHeight: 520 }}>{p?.ocr_text || "(텍스트 없음)"}</pre> : imgErr ? <div className="state">페이지 이미지가 없습니다 (OCR 미완료 또는 Excel 원본).</div> : (
        <div className="viewer">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/sources/documents/${documentId}/pages/${page}/image`} alt={`원본 ${page}쪽`} onError={() => setImgErr(true)} />
          {boxes.filter((b) => b.page_no === page && b.bbox).map((b, i) => (
            <div key={i} className={`box ${b.bad ? "bad" : ""}`} title={b.label}
              style={{ left: `${(b.bbox![0] / w) * 100}%`, top: `${(b.bbox![1] / h) * 100}%`, width: `${(b.bbox![2] / w) * 100}%`, height: `${(b.bbox![3] / h) * 100}%` }} />
          ))}
        </div>
      )}
      <div className="note">노란 영역 = 선택 필드의 원문 위치 · 빨간 영역 = 검증 실패 위치 (원본 열람은 감사 로그에 기록)</div>
    </div>
  );
}
