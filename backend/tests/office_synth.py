"""합성 DOCX·HWP 생성기(시험 전용, 실제 회사 문서 없음).
- make_hwp: OLE 복합 문서(CFB)를 직접 기록한다(작은 스트림은 mini stream) + HWP 레코드(PARA_TEXT 등).
- make_docx: 최소 WordprocessingML zip.
"""
import io
import struct
import zipfile
import zlib
from xml.sax.saxutils import escape

ENDOFCHAIN, FREESECT, FATSECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD


# ------------------------------------------------------------------ CFB 기록기(v3, 512바이트 구역)
def make_cfb(streams: dict[tuple, bytes]) -> bytes:
    SS, MS, CUT = 512, 64, 4096
    storages = sorted({p[:i] for p in streams for i in range(1, len(p))}, key=lambda p: (len(p), p))
    paths = [()] + storages + sorted(streams, key=lambda p: (len(p), p))
    idx = {p: i for i, p in enumerate(paths)}
    kids: dict[tuple, list[int]] = {}
    for p in paths[1:]:
        kids.setdefault(p[:-1], []).append(idx[p])

    small = {p: d for p, d in streams.items() if len(d) < CUT}
    big = {p: d for p, d in streams.items() if len(d) >= CUT}
    mini, minifat, mstart = b"", [], {}
    for p, d in small.items():
        n = max(1, -(-len(d) // MS)) if d else 0
        mstart[p] = len(mini) // MS if n else ENDOFCHAIN
        mini += d.ljust(n * MS, b"\0")
        minifat += [mstart[p] + k + 1 for k in range(n - 1)] + ([ENDOFCHAIN] if n else [])

    def sectors(data: bytes) -> int:
        return -(-len(data) // SS)

    n_ent = len(paths)
    dir_secs = -(-n_ent // 4)
    mfat_secs = -(-len(minifat) // 128) if minifat else 0
    mini_secs = sectors(mini)
    big_secs = {p: sectors(d) for p, d in big.items()}
    body = dir_secs + mfat_secs + mini_secs + sum(big_secs.values())
    nfat = 1
    while nfat * 128 < body + nfat:
        nfat += 1
    assert nfat <= 109, "시험용 기록기는 DIFAT 를 지원하지 않는다(약 7MB 이하)"
    cur = 0
    fat = [FREESECT] * (nfat * 128)

    def alloc(n: int) -> int:
        nonlocal cur
        start = cur
        for k in range(n):
            fat[cur + k] = cur + k + 1 if k < n - 1 else ENDOFCHAIN
        cur += n
        return start if n else ENDOFCHAIN

    dir_start = alloc(dir_secs)
    mfat_start = alloc(mfat_secs)
    mini_start = alloc(mini_secs)
    start = {p: alloc(n) for p, n in big_secs.items()}
    fat_start = cur
    for k in range(nfat):
        fat[fat_start + k] = FATSECT

    def entry(p: tuple) -> bytes:
        i = idx[p]
        name = p[-1] if p else "Root Entry"
        nb = name.encode("utf-16le") + b"\0\0"
        typ = 5 if not p else (2 if p in streams else 1)
        right = FREESECT
        if p:                                   # 형제는 오른쪽으로만 잇는 선형 트리(읽기 쪽은 균형을 요구하지 않는다)
            lst = kids[p[:-1]]
            pos = lst.index(i)
            right = lst[pos + 1] if pos + 1 < len(lst) else FREESECT
        child = kids[p][0] if p in kids else FREESECT
        if typ == 2:
            st = mstart[p] if p in small else start[p]
            size = len(streams[p])
        elif typ == 5:
            st, size = (mini_start if mini_secs else ENDOFCHAIN), len(mini)
        else:
            st, size = 0, 0
        head = nb.ljust(64, b"\0") + struct.pack("<HBB", len(nb), typ, 1) + struct.pack("<III", FREESECT, right, child)
        return head + b"\0" * 16 + b"\0" * 4 + b"\0" * 16 + struct.pack("<IQ", st, size)   # CLSID·상태·시각·시작 구역·크기(8바이트)

    empty = struct.pack("<64sHBB", b"", 0, 0, 1) + struct.pack("<III", FREESECT, FREESECT, FREESECT) + b"\0" * 44
    raw_dir = b"".join(entry(p) for p in paths) + empty.ljust(128, b"\0") * (dir_secs * 4 - len(paths))
    out = bytearray(b"\0" * 512)
    out[0:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    struct.pack_into("<HHHHH", out, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<IIIIIIIII", out, 0x28, 0, nfat, dir_start, 0, CUT, mfat_start if mfat_secs else ENDOFCHAIN, mfat_secs, ENDOFCHAIN, 0)
    difat = [fat_start + k for k in range(nfat)] + [FREESECT] * (109 - nfat)
    struct.pack_into("<109I", out, 0x4C, *difat)
    out += raw_dir
    if mfat_secs:
        out += struct.pack(f"<{mfat_secs * 128}I", *(minifat + [FREESECT] * (mfat_secs * 128 - len(minifat))))
    out += mini.ljust(mini_secs * SS, b"\0")
    for p in big:
        out += big[p].ljust(big_secs[p] * SS, b"\0")
    out += struct.pack(f"<{nfat * 128}I", *fat)
    return bytes(out)


# ------------------------------------------------------------------ HWP
def _rec(tag: int, payload: bytes, level: int = 0) -> bytes:
    size = len(payload)
    if size >= 0xFFF:
        return struct.pack("<II", tag | (level << 10) | (0xFFF << 20), size) + payload
    return struct.pack("<I", tag | (level << 10) | (size << 20)) + payload


def hwp_para(text: str, noise: bool = True) -> bytes:
    """문단 1개 = PARA_HEADER(66) + PARA_TEXT(67) + CHAR_SHAPE(68). noise=True 면 글자 사이에 확장 제어 문자(+한자처럼 보이는 14바이트 부가 정보)를 넣는다."""
    payload = b""
    for i, ch in enumerate(text):
        if noise and i == 1:
            payload += struct.pack("<H", 11) + b"\x00\x4e\x8c\x4e\x09\x4e\x5b\x57\x4d\x4e\x91\x53\x8d\x4e"  # 표/그림 개체 자리표시자 + 일/이/삼 같은 한자 바이트
        if ch == "\t":
            payload += struct.pack("<H", 9) + b"\0" * 14
        elif ch == "\n":
            payload += struct.pack("<H", 10)
        else:
            payload += ch.encode("utf-16le")
    payload += struct.pack("<H", 13)
    return _rec(66, b"\0" * 22) + _rec(67, payload) + _rec(68, b"\0" * 8)


def make_hwp(paragraphs: list[str], *, compressed: bool = True, flags: int = 0, noise: bool = True, images: int = 0, header_sig: bytes = b"HWP Document File") -> bytes:
    section = b"".join(hwp_para(t, noise) for t in paragraphs)
    if compressed:
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        section = c.compress(section) + c.flush()
    fh = header_sig.ljust(32, b"\0") + struct.pack("<II", 0x05000300, flags | (1 if compressed else 0))
    streams = {("FileHeader",): fh.ljust(256, b"\0"), ("BodyText", "Section0"): section, ("DocInfo",): zlib.compress(b"x" * 100)[2:-4]}
    for i in range(images):
        streams[("BinData", f"BIN{i:04d}.png")] = b"\x89PNG" + b"\0" * 10
    return make_cfb(streams)


# ------------------------------------------------------------------ DOCX
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def p(text: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def tbl(rows: list[list[str]]) -> str:
    return "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{p(c)}</w:tc>" for c in r) + "</w:tr>" for r in rows) + "</w:tbl>"


def styles_xml(mapping: dict[str, str]) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><w:styles {W_NS}>' + "".join(
        f'<w:style w:type="paragraph" w:styleId="{k}"><w:name w:val="{escape(v)}"/></w:style>' for k, v in mapping.items()) + "</w:styles>"


def make_docx(body: str, *, styles: dict[str, str] | None = None, media: int = 0, raw_document: bytes | None = None) -> bytes:
    doc = raw_document or f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{body}</w:body></w:document>'.encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", doc)
        if styles:
            z.writestr("word/styles.xml", styles_xml(styles))
        for i in range(media):
            z.writestr(f"word/media/image{i}.png", b"\x89PNG")
    return buf.getvalue()
