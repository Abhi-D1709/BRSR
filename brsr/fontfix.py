"""Decode text from PDFs whose Calibri fonts are embedded without a ToUnicode map (typical of MS Word
"Save as PDF"): pdfplumber then yields "(cid:N)" where N is the Calibri glyph id. Map the glyph ids of
letters, digits and common punctuation (incl. Calibri's ti/fi/ff/ffi/ft ligatures) back to text."""
import re

_UPPER = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                  (4, 17, 18, 24, 28, 38, 39, 44, 47, 58, 60, 62, 68, 69, 75, 87, 89, 90, 94, 100, 104, 115, 116, 121, 122, 127)))
_LOWER = dict(zip("abcdefghijklmnopqrstuvwxyz",
                  (258, 271, 272, 282, 286, 296, 336, 346, 349, 361, 364, 367, 373, 374, 381, 393, 395, 396, 400, 410, 437,
                   448, 449, 454, 455, 460)))
GID = {v: k for d in (_UPPER, _LOWER) for k, v in d.items()}
GID.update({1004 + i: str(i) for i in range(10)})
GID.update({3: " ", 853: ",", 856: ".", 855: ":", 857: ";", 882: "-", 876: "/", 894: "(", 895: ")", 1081: "%",
            859: "'", 862: '"', 863: '"', 923: "@", 1085: "+", 3876: "₹",
            415: "ti", 302: "fi", 299: "ff", 312: "ffi", 332: "ft"})

_CID = re.compile(r"\(cid:(\d+)\)")


def decode(text: str) -> str:
    """Decode only if (almost) every glyph id is a known Calibri glyph: other fonts' ids would decode to junk."""
    if "(cid:" not in text:
        return text
    ids = [int(x) for x in _CID.findall(text)]
    if sum(i not in GID for i in ids) > 0.05 * len(ids):
        return text
    return _CID.sub(lambda m: GID.get(int(m.group(1)), "?"), text)
