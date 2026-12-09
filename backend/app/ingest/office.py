"""Word(.docx)·한글(.hwp) 문서에서 원문 텍스트를 직접 추출한다.

- 표준 라이브러리만 사용(외부 변환기·OCR·네트워크·신규 의존성 없음). 신뢰할 수 없는 파일이므로 모든 읽기는 크기·순환 상한을 둔다.
- 이 형식들은 '쪽' 개념이 없다(렌더러마다 쪽 나눔이 다름). 문단 경계에서 자른 '구간'(약 1800자)을 pages 의 page_no 로 쓰고,
  text_source 를 DOCX_TEXT / HWP_TEXT 로 표시해 PDF 쪽 번호와 혼동하지 않게 한다(원문 이미지 없음 — 근거는 텍스트 구간 + 원본 파일).
- 지원하지 않는 것(오류가 아니라 명시적 한계): 문서 안 이미지의 글자(OCR 안 함), 머리말·꼬리말·각주, 암호/배포용/DRM HWP, .hwpx, .doc.
"""
import io
import re
import struct
import zipfile
import zlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

VERSION = "office-1"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
HWP_MIME = "application/x-hwp"
OFFICE_MIMES = {DOCX_MIME, HWP_MIME}
TEXT_SOURCE = {DOCX_MIME: "DOCX_TEXT", HWP_MIME: "HWP_TEXT"}
SOURCE_LABEL = {"DOCX_TEXT": "DOCX", "HWP_TEXT": "HWP"}

MAX_XML_BYTES = 60 * 1024 * 1024        # document.xml 압축 해제 상한
MAX_STREAM_BYTES = 200 * 1024 * 1024    # HWP 구역 스트림 압축 해제 상한
BLOCK_TARGET, BLOCK_MAX = 1800, 3000


class OfficeError(Exception):
    """code: INVALID_FILE(손상·형식 불일치) | UNSUPPORTED_FILE(암호·배포용 등 의도적 미지원). 재시도해도 같은 결과이므로 항상 비재시도."""

    def __init__(self, code: str, msg: str):
        super().__init__(f"{code}: {msg}")
        self.code = code


@dataclass
class OfficeText:
    blocks: list[str]
    source: str                                   # DOCX_TEXT | HWP_TEXT
    stats: dict = field(default_factory=dict)     # 진단용(문단 수·이미지 수·제거한 잡음 문자 수 등)


# ---------------------------------------------------------------- OLE 복합 문서(CFB) 읽기 전용 최소 구현
_OLE_SIG = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_NOSTREAM = 0xFFFFFFFF
_CHAIN_MAX = 0xFFFFFFFA   # 이 값 이상은 특수 값(ENDOFCHAIN·FREESECT·FATSECT·DIFSECT)


def _bad(msg: str) -> OfficeError:
    return OfficeError("INVALID_FILE", msg)


class _Cfb:
    def __init__(self, data: bytes):
        if len(data) < 512 or data[:8] != _OLE_SIG:
            raise _bad("OLE 복합 문서가 아닙니다")
        self.d = data
        u16 = lambda o: struct.unpack_from("<H", data, o)[0]  # noqa: E731
        u32 = lambda o: struct.unpack_from("<I", data, o)[0]  # noqa: E731
        if u16(0x1C) != 0xFFFE or u16(0x1E) not in (9, 12) or u16(0x20) != 6:
            raise _bad("OLE 헤더 값이 올바르지 않습니다")
        self.ssz, self.mssz = 1 << u16(0x1E), 64
        self.nsec = max(0, len(data) // self.ssz - 1)       # 데이터 구역 수(헤더 1구역 제외)
        nfat, first_dir, self.cutoff = u32(0x2C), u32(0x30), u32(0x38)
        first_mfat, nmfat, first_difat, ndifat = u32(0x3C), u32(0x40), u32(0x44), u32(0x48)
        difat = [u32(0x4C + 4 * i) for i in range(109)]
        per = self.ssz // 4 - 1
        sec, hops = first_difat, 0
        while ndifat and sec < _CHAIN_MAX and hops < min(ndifat, self.nsec):
            vals = struct.unpack_from(f"<{per + 1}I", self._sector(sec))
            difat += vals[:per]
            sec, hops = vals[per], hops + 1
        self.fat: list[int] = []
        for s in [x for x in difat if x < self.nsec][:max(nfat, 0)]:
            self.fat += struct.unpack(f"<{self.ssz // 4}I", self._sector(s))
        if not self.fat:
            raise _bad("FAT 가 없습니다")
        self.minifat: list[int] = []
        for s in self._chain(first_mfat)[:max(nmfat, 0)]:
            self.minifat += struct.unpack(f"<{self.ssz // 4}I", self._sector(s))
        raw = b"".join(self._sector(s) for s in self._chain(first_dir))
        self.entries = []
        for i in range(len(raw) // 128):
            e = raw[i * 128:(i + 1) * 128]
            nlen = struct.unpack_from("<H", e, 64)[0]
            name = e[:nlen - 2].decode("utf-16le", "replace") if 2 <= nlen <= 64 else ""
            left, right, child, start = struct.unpack_from("<IIII", e, 68)[0], struct.unpack_from("<I", e, 72)[0], struct.unpack_from("<I", e, 76)[0], struct.unpack_from("<I", e, 116)[0]
            size = struct.unpack_from("<Q", e, 120)[0] if self.ssz == 4096 else struct.unpack_from("<I", e, 120)[0]
            self.entries.append({"name": name, "type": e[66], "left": left, "right": right, "child": child, "start": start, "size": size})
        if not self.entries or self.entries[0]["type"] != 5:
            raise _bad("루트 항목이 없습니다")
        self.paths: dict[tuple, dict] = {}
        seen: set[int] = set()
        stack = [(self.entries[0]["child"], ())]
        while stack:
            i, pre = stack.pop()
            if i >= len(self.entries) or i in seen:
                continue
            seen.add(i)
            en = self.entries[i]
            path = pre + (en["name"],)
            if en["type"] in (1, 2):
                self.paths[path] = en
            stack += [(en["left"], pre), (en["right"], pre)]
            if en["type"] == 1:
                stack.append((en["child"], path))
        self._mini: bytes | None = None

    def _sector(self, n: int) -> bytes:
        if n >= self.nsec:
            raise _bad("구역 번호가 파일 범위를 벗어났습니다")
        off = (n + 1) * self.ssz
        return self.d[off:off + self.ssz].ljust(self.ssz, b"\0")

    def _chain(self, start: int, fat: list[int] | None = None) -> list[int]:
        fat = self.fat if fat is None else fat
        out, s = [], start
        while s < _CHAIN_MAX:
            if s >= len(fat):
                raise _bad("구역 체인이 범위를 벗어났습니다")
            out.append(s)
            s = fat[s]
            if len(out) > len(fat) + 1:
                raise _bad("구역 체인이 순환합니다")
        return out

    def names(self) -> list[tuple]:
        return list(self.paths)

    def exists(self, path: tuple) -> bool:
        return path in self.paths

    def read(self, path: tuple, limit: int = MAX_STREAM_BYTES) -> bytes:
        en = self.paths[path]
        size = en["size"]
        if size > limit:
            raise OfficeError("UNSUPPORTED_FILE", "스트림이 너무 큽니다")
        if size < self.cutoff:
            if self._mini is None:
                root = self.entries[0]
                self._mini = b"".join(self._sector(s) for s in self._chain(root["start"]))[:root["size"]]
            data = b"".join(self._mini[s * self.mssz:(s + 1) * self.mssz].ljust(self.mssz, b"\0") for s in self._chain(en["start"], self.minifat))
        else:
            data = b"".join(self._sector(s) for s in self._chain(en["start"]))
        return data[:size]


# ---------------------------------------------------------------- HWP
_HWP_SIG = b"HWP Document File"
_HWPTAG_PARA_TEXT = 67
_INLINE_EXT = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23})   # 제어 문자 + 14바이트 부가 정보(총 16바이트)
_PRIVATE_USE = re.compile("[-�]")


def _hwp_para(b: bytes) -> tuple[str, int]:
    """PARA_TEXT 레코드(UTF-16LE) → 문단 텍스트. 인라인·확장 제어 문자는 뒤따르는 14바이트 부가 정보까지 건너뛴다(이를 글자로 읽으면 한자 잡음이 된다)."""
    parts: list[str] = []
    i, n = 0, len(b) - (len(b) % 2)
    while i < n:
        c = b[i] | (b[i + 1] << 8)
        if c >= 32:
            j = i + 2
            while j < n and (b[j] | (b[j + 1] << 8)) >= 32:
                j += 2
            parts.append(b[i:j].decode("utf-16le", "replace"))
            i = j
            continue
        if c in _INLINE_EXT:
            if c == 9:
                parts.append(" ")
            i += 16
            continue
        if c == 10:
            parts.append("\n")
        elif c == 24:
            parts.append("-")
        elif c in (30, 31):
            parts.append(" ")
        i += 2                                  # 0·13(문단 끝)·기타 문자 제어: 출력 없음
    text = "".join(parts)
    cleaned = _PRIVATE_USE.sub("", text)
    return cleaned, len(text) - len(cleaned)


def _hwp_records(buf: bytes) -> list[tuple[str, int]]:
    out, i, n, removed = [], 0, len(buf), 0
    while i + 4 <= n:
        h = struct.unpack_from("<I", buf, i)[0]
        i += 4
        tag, size = h & 0x3FF, h >> 20
        if size == 0xFFF:
            if i + 4 > n:
                break
            size = struct.unpack_from("<I", buf, i)[0]
            i += 4
        if i + size > n:
            break                               # 잘린 레코드: 여기까지만 사용
        if tag == _HWPTAG_PARA_TEXT:
            out.append(_hwp_para(buf[i:i + size]))
        i += size
    return out


def _inflate(raw: bytes) -> bytes:
    d = zlib.decompressobj(-15)
    try:
        out = d.decompress(raw, MAX_STREAM_BYTES + 1)
    except zlib.error as e:
        raise _bad(f"압축 해제 실패({e})") from None
    if len(out) > MAX_STREAM_BYTES:
        raise OfficeError("UNSUPPORTED_FILE", "압축 해제 크기가 상한을 넘었습니다")
    return out


def _clean_line(s: str) -> str:
    return re.sub(r"[ \t 　]+", " ", s).strip()


def _hwp_extract(data: bytes) -> tuple[list[str], dict]:
    cfb = _Cfb(data)
    if not cfb.exists(("FileHeader",)):
        raise _bad("한글(HWP) 문서가 아닙니다(FileHeader 없음)")
    hdr = cfb.read(("FileHeader",))
    if not hdr.startswith(_HWP_SIG) or len(hdr) < 40:
        raise _bad("한글(HWP) 문서가 아닙니다(서명 불일치)")
    flags = struct.unpack_from("<I", hdr, 36)[0]
    if flags & 0x02:
        raise OfficeError("UNSUPPORTED_FILE", "암호가 설정된 HWP 문서입니다")
    if flags & 0x04 or any(p[0] == "ViewText" for p in cfb.names()) and not any(p[0] == "BodyText" for p in cfb.names()):
        raise OfficeError("UNSUPPORTED_FILE", "배포용 HWP 문서(본문 암호화)입니다")
    if flags & 0x10:
        raise OfficeError("UNSUPPORTED_FILE", "DRM 이 적용된 HWP 문서입니다")
    secs = sorted((p for p in cfb.names() if len(p) == 2 and p[0] == "BodyText" and re.fullmatch(r"Section\d+", p[1])), key=lambda p: int(p[1][7:]))
    if not secs:
        raise _bad("본문 구역(BodyText)이 없습니다")
    paras: list[str] = []
    removed = 0
    for p in secs:
        raw = cfb.read(p)
        buf = _inflate(raw) if flags & 1 else raw
        for text, rm in _hwp_records(buf):
            removed += rm
            for ln in text.split("\n"):
                ln = _clean_line(ln)
                if ln:
                    paras.append(ln)
    images = sum(1 for p, en in cfb.paths.items() if p[0] == "BinData" and en["type"] == 2)   # 저장소(BinData) 항목 자체는 세지 않는다
    return paras, {"sections": len(secs), "images": images, "removed_private_use": removed}


# ---------------------------------------------------------------- DOCX
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_SKIP_TAGS = {_W + "del", _W + "delText", _W + "instrText", _W + "pPr", _W + "rPr", _W + "tblPr", _W + "trPr", _W + "tcPr", _MC + "Fallback"}
_TOC_NAME = re.compile(r"^(toc\s*\d*|table of (figures|authorities)|목차\s*\d*|그림\s*목차|표\s*목차)$", re.I)
_EMPTYISH = re.compile(r"^[\s.·…\-–—_\d]*$")


def _safe_xml(raw: bytes) -> ET.Element:
    """신뢰할 수 없는 XML 안전 해석. XXE·billion-laughs 는 모두 DTD 선언(DOCTYPE/ENTITY)이 있어야 가능하므로 해석 전에 거부한다.
    DTD 검사를 우회할 수 있는 비 UTF-8(UTF-16 등) 인코딩도 거부한다(Word 는 UTF-8 로 저장). defusedxml 미사용 — 표준 라이브러리만."""
    b = raw[3:] if raw[:3] == b"\xef\xbb\xbf" else raw
    if b[:1] != b"<" or b"\x00" in b[:8] or re.search(rb"<!(DOCTYPE|ENTITY)", b, re.I):
        raise _bad("XML 에 DTD 선언이 있거나 UTF-8 이 아니어서 처리하지 않습니다")
    m = re.match(rb"<\?xml[^>]*?encoding\s*=\s*[\"']([^\"']+)[\"']", b[:200], re.I)
    if m and m.group(1).lower() != b"utf-8":
        raise _bad("XML 인코딩이 UTF-8 이 아닙니다")
    try:
        return ET.fromstring(b)
    except ET.ParseError as e:
        raise _bad(f"XML 해석 실패({e})") from None


def _style_names(z: zipfile.ZipFile) -> dict[str, str]:
    if "word/styles.xml" not in z.namelist() or z.getinfo("word/styles.xml").file_size > 10 * 1024 * 1024:
        return {}
    try:
        root = _safe_xml(z.read("word/styles.xml"))
    except OfficeError:
        return {}                                  # 스타일 이름은 목차 제외에만 쓰는 보조 정보 — 해석 못 하면 없는 것으로
    out = {}
    for st in root.iter(_W + "style"):
        nm = st.find(_W + "name")
        if nm is not None:
            out[st.get(_W + "styleId", "")] = nm.get(_W + "val", "")
    return out


class _Docx:
    def __init__(self, styles: dict[str, str]):
        self.styles = styles
        self.tables = 0
        self.skipped_toc = 0

    def paragraphs(self, el) -> list[str]:
        out: list[str] = []
        for ch in el:
            t = ch.tag
            if t == _W + "p":
                out += self.para(ch)
            elif t == _W + "tbl":
                out += self.table(ch)
            elif t in (_W + "sdt", _W + "sdtContent", _W + "customXml", _W + "ins", _W + "smartTag", _W + "txbxContent"):
                out += self.paragraphs(ch)
        return out

    def para(self, p) -> list[str]:
        ppr = p.find(_W + "pPr")
        sid = ppr.find(_W + "pStyle").get(_W + "val", "") if ppr is not None and ppr.find(_W + "pStyle") is not None else ""
        buf: list[str] = []
        extra: list[str] = []
        self._collect(p, buf, extra)
        text = _clean_line("".join(buf).replace(" ", " "))
        res: list[str] = []
        if text and not _EMPTYISH.match(text):
            if _TOC_NAME.match(self.styles.get(sid, "").strip()):
                self.skipped_toc += 1
            else:
                res.append(text)
        return res + extra

    def _collect(self, el, buf: list[str], extra: list[str]) -> None:
        for ch in el:
            t = ch.tag
            if t == _W + "t":
                buf.append(ch.text or "")
            elif t == _W + "tab":
                buf.append(" ")
            elif t in (_W + "br", _W + "cr"):
                buf.append("\n")
            elif t == _W + "noBreakHyphen":
                buf.append("-")
            elif t in _SKIP_TAGS:
                continue
            elif t == _W + "txbxContent":
                extra += self.paragraphs(ch)
            else:
                self._collect(ch, buf, extra)

    def table(self, tbl) -> list[str]:
        self.tables += 1
        rows: list[str] = []
        for tr in tbl.findall(_W + "tr"):
            cells = []
            for tc in tr.findall(_W + "tc"):
                txt = " ".join(self.paragraphs(tc)).strip()
                if txt:
                    cells.append(txt)
            if cells:
                rows.append(" | ".join(cells))
        return rows


def _docx_extract(data: bytes) -> tuple[list[str], dict]:
    if data[:8] == _OLE_SIG:
        raise OfficeError("UNSUPPORTED_FILE", "암호가 설정되었거나 구형(.doc) Word 문서입니다")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
    except zipfile.BadZipFile:
        raise _bad("DOCX(zip) 구조가 올바르지 않습니다") from None
    if "word/document.xml" not in names:
        raise _bad("Word 문서가 아닙니다(word/document.xml 없음)")
    info = z.getinfo("word/document.xml")
    if info.file_size > MAX_XML_BYTES or (info.compress_size and info.file_size > 5 * 1024 * 1024 and info.file_size / info.compress_size > 200):
        raise OfficeError("UNSUPPORTED_FILE", "본문 XML 이 너무 크거나 압축률이 비정상입니다")
    root = _safe_xml(z.read("word/document.xml"))
    body = root.find(_W + "body")
    if body is None:
        raise _bad("본문(body)이 없습니다")
    dx = _Docx(_style_names(z))
    paras = dx.paragraphs(body)
    images = sum(1 for n in names if n.startswith("word/media/"))
    return paras, {"images": images, "tables": dx.tables, "skipped_toc": dx.skipped_toc}


# ---------------------------------------------------------------- 공통
def _split_long(p: str) -> list[str]:
    if len(p) <= BLOCK_MAX:
        return [p]
    out, cur = [], ""
    for sent in re.split(r"(?<=[.!?。다요])\s+", p):
        if len(sent) > BLOCK_MAX and cur:                # 긴 문장을 쪼개기 전에 앞서 모은 문장을 먼저 내보낸다(본문 순서 보존)
            out.append(cur)
            cur = ""
        while len(sent) > BLOCK_MAX:                     # 문장 경계가 없는 매우 긴 줄은 공백/강제 분할
            cut = sent.rfind(" ", 0, BLOCK_MAX) or BLOCK_MAX
            cut = cut if cut > 0 else BLOCK_MAX
            out.append(sent[:cut])
            sent = sent[cut:].lstrip()
        if cur and len(cur) + len(sent) + 1 > BLOCK_MAX:
            out.append(cur)
            cur = ""
        cur = (cur + " " + sent).strip()
    if cur:
        out.append(cur)
    return out


def to_blocks(paras: list[str]) -> list[str]:
    """문단을 문단 경계에서 약 BLOCK_TARGET 자 구간으로 묶는다(구간 하나 최대 BLOCK_MAX 자). 구간 번호가 pages.page_no 가 된다."""
    blocks: list[str] = []
    cur: list[str] = []
    n = 0
    for p in paras:
        for part in _split_long(p):
            if cur and n + len(part) > BLOCK_TARGET:
                blocks.append("\n".join(cur))
                cur, n = [], 0
            cur.append(part)
            n += len(part) + 1
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def extract(data: bytes, mime: str) -> OfficeText:
    """원본 바이트 → 구간 목록. 예상 밖 오류도 INVALID_FILE 로 바꿔 재시도 폭주를 막는다."""
    try:
        if mime == HWP_MIME:
            paras, stats = _hwp_extract(data)
        elif mime == DOCX_MIME:
            paras, stats = _docx_extract(data)
        else:
            raise OfficeError("UNSUPPORTED_FILE", f"지원하지 않는 형식({mime})")
    except OfficeError:
        raise
    except Exception as e:  # noqa: BLE001 — 신뢰할 수 없는 입력 파서: 어떤 예외든 파일 문제로 분류
        raise OfficeError("INVALID_FILE", f"해석 실패({type(e).__name__})") from None
    blocks = to_blocks(paras)
    text = "\n".join(blocks)
    stats = {**stats, "paragraphs": len(paras), "blocks": len(blocks), "chars": len(text),
             "hanja_chars": len(re.findall(r"[一-鿿]", text)), "hangul_chars": len(re.findall(r"[가-힣]", text))}
    return OfficeText(blocks=blocks, source=TEXT_SOURCE[mime], stats=stats)


def sniff(mime: str, data: bytes) -> bool:
    """등록 시점의 내용 검사: 확장자만 .docx/.hwp 인 다른 파일(.xlsx 이름 바꾸기 등)을 거른다. 해석은 하지 않는다."""
    try:
        if mime == DOCX_MIME:
            return data[:4] == b"PK\x03\x04" and "word/document.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist()
        if mime == HWP_MIME:
            c = _Cfb(data)
            return c.exists(("FileHeader",)) and c.read(("FileHeader",)).startswith(_HWP_SIG)
    except Exception:  # noqa: BLE001
        return False
    return False
