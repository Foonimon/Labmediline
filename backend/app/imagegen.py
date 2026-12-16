"""AI 이미지 생성(지시서 §19, 2026-12-16) — 연결 코드·채팅 표시·합성 시험까지 완료, **운영은 Owner 승인 전 미활성**.

- 켜는 조건: IMAGE_GEN_ENABLED=true + IMAGE_GEN_MODEL(공식 문서로 확인한 이미지 출력 지원 모델 이름) + IMAGE_GEN_PRICE_USD(장당 단가 > 0).
  셋 중 하나라도 없으면 BLOCKED(호출 없음). 모델 이름·단가를 코드에 미리 박지 않는다(작업 시점 공식 문서 확인 — 지시서 §19·§22).
- 호출: Gemini 네이티브 generateContent(generationConfig.responseModalities=[TEXT, IMAGE]), 하루 비용 상한 경로(예약 → 정산, 단가 기준).
- 결과 이미지가 없으면 실패로 끝낸다(가짜 이미지·성공 표시 금지). 저장은 생성 파일 보관소(본인만 내려받기, 회사 DB 등록 아님).
- 의료·검사 수치 그래프는 이미지 생성으로 만들지 않는다(make_chart 사용).
- 재편집: 이전에 만든(본인) 이미지 파일을 함께 보내는 방식 — 지원 모델에서만 의미가 있다.
"""
from __future__ import annotations

import base64
from decimal import Decimal

import httpx

from .config import get_settings

NATIVE_BASE = "https://generativelanguage.googleapis.com/v1beta"
TRANSPORT = None   # 시험용 MockTransport
EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


class ImageGenBlocked(Exception):
    pass


class ImageGenError(Exception):
    pass


def status() -> dict:
    s = get_settings()
    why = ("IMAGE_GEN_ENABLED 꺼짐(Owner 승인 전)" if not s.image_gen_enabled else "모델 이름 미설정" if not s.image_gen_model
           else "장당 단가 미설정" if not (s.image_gen_price_usd and s.image_gen_price_usd > 0) else None)
    return {"enabled": why is None, "model": s.image_gen_model or None, "price_usd": s.image_gen_price_usd or None, "reason": why}


def generate(db, user, prompt: str, edit_file_id: str | None = None) -> dict:
    from . import docgen, gemini_budget
    from .providers import test_ai
    st = status()
    if not st["enabled"]:
        raise ImageGenBlocked(f"이미지 생성은 아직 운영에서 켜지지 않았습니다({st['reason']}) — 유료 이미지 모델은 Owner 승인 후 활성")
    prompt = (prompt or "").strip()[:2000]
    if len(prompt) < 3:
        raise ImageGenError("무엇을 그릴지 설명이 필요합니다")
    s = get_settings()
    parts = [{"text": prompt}]
    if edit_file_id:
        try:
            path, meta = docgen.get(user, edit_file_id)
        except FileNotFoundError:
            raise ImageGenError("고칠 원본 이미지를 찾을 수 없습니다(본인이 만든 이미지만)")
        if meta.get("ext") not in ("png", "jpg", "webp"):
            raise ImageGenError("이미지 파일만 고칠 수 있습니다")
        parts.append({"inline_data": {"mime_type": docgen.MIME[meta["ext"]], "data": base64.b64encode(path.read_bytes()).decode()}})
    key = test_ai.api_key("test_gemini")
    lane = gemini_budget.acquire(user.org_id, key, [s.image_gen_model], Decimal(str(s.image_gen_price_usd)), purpose="image")
    if lane["mode"] != "PAID":   # 상한 도달 — 무료 전환 경로에는 이미지 생성 없음
        gemini_budget.release(lane)
        raise ImageGenBlocked("오늘 AI 비용 상한에 도달해 이미지를 만들지 않았습니다")
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
    kw = {"transport": TRANSPORT} if TRANSPORT is not None else {}
    try:
        with httpx.Client(timeout=httpx.Timeout(90.0, connect=10.0), **kw) as c:
            r = c.post(f"{NATIVE_BASE}/models/{s.image_gen_model}:generateContent", json=body,
                       headers={"x-goog-api-key": lane["key"], "Content-Type": "application/json"})
        if r.status_code != 200:
            raise ImageGenError(f"이미지 모델 응답 오류 HTTP {r.status_code}")
        doc = r.json()
        img, note = None, []
        for cand in doc.get("candidates") or []:
            for p in ((cand.get("content") or {}).get("parts") or []):
                d = p.get("inlineData") or p.get("inline_data")
                if d and d.get("data") and not img:
                    img = (d.get("mimeType") or d.get("mime_type") or "image/png", base64.b64decode(d["data"]))
                elif p.get("text"):
                    note.append(p["text"])
        if not img or img[0] not in EXT:
            raise ImageGenError("모델이 이미지를 돌려주지 않았습니다(가짜 이미지를 만들지 않음)")
        gemini_budget.settle(lane, user.org_id, s.image_gen_model, 0, 0, usage_known=False, purpose="image")   # 장당 단가로 정산
        f = docgen.save_binary(user, img[1], EXT[img[0]], prompt[:40] or "생성 이미지", "IMAGE",
                               {"model": s.image_gen_model, "cost_usd": float(s.image_gen_price_usd), "edited_from": edit_file_id})
        return {**f, "caption": " ".join(note)[:500] or None, "model": s.image_gen_model, "cost_usd": float(s.image_gen_price_usd)}
    except httpx.HTTPError as e:
        raise ImageGenError(f"이미지 모델 연결 오류: {type(e).__name__}")
    finally:
        gemini_budget.release(lane)
