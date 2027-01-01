"""Đọc file phụ đề: srt, vtt, sbv, sub (MicroDVD, SubViewer), ass/ssa, lrc, smi, ttml/dfxp/xml -> [(bắt đầu, kết thúc, chữ)], tính bằng giây.
Không dùng thư viện ngoài. Thử nhanh: python3 phu_de.py <file>"""
import html, re, sys
from pathlib import Path

DUOI = {".srt", ".vtt", ".sbv", ".sub", ".ass", ".ssa", ".lrc", ".smi", ".sami", ".ttml", ".dfxp", ".xml"}
GIO = r"(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})(?:[.,:](\d{1,3}))?"
MUI_TEN = re.compile(GIO + r"\s*-{1,2}>\s*" + GIO)
NGAT = re.compile(GIO + r"\s*,\s*" + GIO + r"\s*")


def giai_ma(b):
    """Byte -> chữ. Phụ đề tiếng Việt cũ hay lưu bằng UTF-16 hoặc Windows-1258."""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    if b[1:40:2].count(0) > 10:
        return b.decode("utf-16-le", "replace")
    import unicodedata
    return unicodedata.normalize("NFC", b.decode("cp1258", "replace"))


def _gio(h, m, s, le):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + (int(le) / 10 ** len(le) if le else 0)


def _sach(c):
    """Bỏ thẻ định dạng, ký hiệu nhạc và phần mô tả tiếng động trong ngoặc vuông."""
    c = re.sub(r"\{[^{}]*\}", "", c)
    c = re.sub(r"(?i)<br\s*/?>|\\N|\\n", " ", c).replace("\\h", " ")
    c = html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>|<\d[\d:.]*>", "", c))
    c = re.sub(r"\[[^\[\]]*\]|[♪♫♬]|\u200b|\ufeff", " ", c)
    c = re.sub(r"(?m)^\s*(?:-|–|>>+)\s+", "", c)            # gạch đầu dòng lời thoại
    return " ".join(c.split())


def _khoi(chu, mau):
    """Dạng có dòng giờ rồi tới các dòng chữ (srt, vtt, sbv, SubViewer)."""
    ra, dong = [], chu.splitlines()
    moc = [(i, m) for i, d in enumerate(dong) if (m := mau.match(d.strip()))]
    for n, (i, m) in enumerate(moc):
        g = m.groups(); het = moc[n + 1][0] if n + 1 < len(moc) else len(dong); than = []
        for d in dong[i + 1: het]:
            if not d.strip() and than:           # dòng trống: hết câu này (phần sau là số thứ tự, tên, ghi chú của câu kế)
                break
            if d.strip():
                than.append(d)
        else:
            # file thiếu dòng trống giữa các câu: bỏ số thứ tự của câu sau bị dính vào
            if n + 1 < len(moc) and len(than) > 1 and than[-1].strip().isdigit():
                than.pop()
        ra.append((_gio(*g[:4]), _gio(*g[4:8]), "\n".join(than)))
    return ra


def _ass(chu):
    ra, cot = [], ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
    trong = False
    for d in chu.splitlines():
        if d.strip().startswith("["):
            trong = d.strip().lower() == "[events]"
        elif trong and d.lower().startswith("format:"):
            cot = [c.strip().lower() for c in d.split(":", 1)[1].split(",")]
        elif trong and d.lower().startswith("dialogue:"):
            o = dict(zip(cot, d.split(":", 1)[1].split(",", len(cot) - 1)))
            a, b = (re.fullmatch(GIO, o.get(k, "").strip()) for k in ("start", "end"))
            if a and b and not re.search(r"\{[^}]*\\p[1-9]", o.get("text", "")):       # \p = hình vẽ, không phải chữ
                ra.append((_gio(*a.groups()), _gio(*b.groups()), o.get("text", "")))
    return ra


def _lrc(chu):
    ra = []
    for d in chu.splitlines():
        gio = re.findall(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]", d)
        if gio:
            than = re.sub(r"\[[^\]]*\]|<\d[\d:.]*>", "", d)
            ra += [(_gio(0, m, s, le), None, than) for m, s, le in gio]
    return ra


def _microdvd(chu, fps):
    ra = []
    for d in chu.splitlines():
        m = re.match(r"\s*\{(\d+)\}\{(\d*)\}(.*)", d)
        if m:
            if m[1] == m[2] and m[1] in ("0", "1") and re.fullmatch(r"\s*\d+([.,]\d+)?\s*", m[3]):
                fps = float(m[3].replace(",", ".")) or fps; continue       # dòng đầu ghi số hình/giây
            ra.append((int(m[1]) / fps, int(m[2]) / fps if m[2] else None, m[3].replace("|", " ")))
    return ra


def _smi(chu):
    ra = []
    for a, than in re.findall(r"(?is)<sync\s+start\s*=\s*[\"']?(\d+)[^>]*>(.*?)(?=<sync\b|</body|\Z)", chu):
        ra.append((int(a) / 1000, None, than.replace("&nbsp;", " ")))
    return ra


def _ttml(chu):
    t = re.search(r"tickRate\s*=\s*[\"'](\d+)", chu); f = re.search(r"frameRate\s*=\s*[\"'](\d+)", chu)
    tick, fps, ra = float(t[1]) if t else 1e7, float(f[1]) if f else 30.0, []

    def gio(s):
        if m := re.fullmatch(r"([\d.]+)(ms|h|m|s|t|f)", s):
            return float(m[1]) * {"h": 3600, "m": 60, "s": 1, "ms": .001, "t": 1 / tick, "f": 1 / fps}[m[2]]
        if m := re.fullmatch(r"(\d+):(\d+):(\d+):(\d+)", s):
            return _gio(m[1], m[2], m[3], None) + int(m[4]) / fps
        m = re.fullmatch(GIO, s)
        return _gio(*m.groups()) if m else None
    for thuoc, than in re.findall(r"(?is)<(?:\w+:)?p\b([^>]*[^/>])>(.*?)</(?:\w+:)?p>", chu):
        o = dict(re.findall(r"\b(begin|end|dur)\s*=\s*[\"']([^\"']+)", thuoc))
        a = gio(o.get("begin", "")); b = gio(o.get("end", ""))
        if a is not None:
            d = gio(o.get("dur", "")); ra.append((a, b if b is not None else a + d if d else None, re.sub(r"(?i)<(?:\w+:)?br\s*/?>", " ", than)))
    return ra


def doc(b, ten, fps=23.976):
    """b: nội dung file (byte). Trả về [(bắt đầu, kết thúc, chữ)] theo thứ tự giờ, đã bỏ câu trống và câu trùng."""
    chu, d = giai_ma(b).replace("\x00", ""), Path(ten).suffix.lower()
    # xem nội dung trước, vì nhiều file mang sai đuôi
    if re.search(r"(?im)^\s*\[events\]", chu):
        ra = _ass(chu)
    elif re.search(r"(?i)<sync\s+start", chu):
        ra = _smi(chu)
    elif re.search(r"(?i)<(?:\w+:)?tt[\s>]", chu):
        ra = _ttml(chu)
    elif MUI_TEN.search(chu):
        ra = _khoi(re.sub(r"(?ms)^(NOTE|STYLE|REGION)\b.*?(?:\n\s*\n|\Z)", "\n", chu) if chu.lstrip().startswith("WEBVTT") else chu, MUI_TEN)
    elif re.search(r"(?m)^\s*\{\d+\}\{\d*\}", chu):
        ra = _microdvd(chu, fps)
    elif re.search(r"(?m)^\s*" + NGAT.pattern + r"$", chu):
        ra = _khoi(chu.replace("[br]", " "), NGAT)
    elif d == ".lrc" or re.search(r"(?m)^\s*\[\d{1,3}:\d{2}", chu):
        ra = _lrc(chu)
    else:
        ra = []
    ra = sorted(((max(0.0, a), e, _sach(c)) for a, e, c in ra), key=lambda x: x[0])
    kq = []
    for i, (a, e, c) in enumerate(ra):
        sau = next((x[0] for x in ra[i + 1:] if x[0] > a), None)
        if e is None or e <= a:           # dạng không ghi giờ kết thúc
            e = sau if sau is not None and sau - a < 15 else a + max(1.5, len(c) / 15)
        if not re.search(r"\w", c):
            continue
        if kq and kq[-1][2] == c and a - kq[-1][1] < 0.1:      # cùng một câu kéo dài qua nhiều khung
            kq[-1] = (kq[-1][0], max(e, kq[-1][1]), c); continue
        kq.append((a, e, c))
    return kq


def la_phu_de(chu):
    """Chữ gửi tới có phải nội dung file srt/vtt không: có dòng giờ kiểu 00:00:01,000 --> 00:00:02,000."""
    return any(MUI_TEN.match(d.strip()) for d in chu.splitlines() if "->" in d)


def gom(ds, toi_da=220, het_cau=".?!…:\"”。？！"):
    """Phụ đề hay cắt một câu thành 2-3 khung. Nối lại để đọc liền hơi: khung trước chưa hết câu (không kết thúc bằng dấu trong het_cau) và khung sau tới ngay."""
    ra = []
    for a, e, c in ds:
        if ra and a - ra[-1]["end"] < 0.35 and ra[-1]["text"][-1:] not in het_cau and len(ra[-1]["text"]) + len(c) < toi_da and e - ra[-1]["start"] < 10:
            ra[-1]["text"] += " " + c; ra[-1]["gop"] = True; ra[-1]["end"] = max(e, ra[-1]["end"])
        else:
            ra.append(dict(start=round(a, 3), end=e, text=c))
    for x in ra:
        x["end"] = round(x["end"], 3)
    return ra


def lien(doan):
    """Chữ để đọc liền một mạch: chỗ nào phụ đề nghỉ trên 2 giây thì xuống dòng."""
    return "".join(("" if not i else "\n" if x["start"] - doan[i - 1]["end"] > 2 else " ") + x["text"] for i, x in enumerate(doan))


if __name__ == "__main__":
    for x in gom(doc(Path(sys.argv[1]).read_bytes(), sys.argv[1])):
        print(f"{x['start']:9.2f} {x['end']:9.2f}  {x['text']}")
