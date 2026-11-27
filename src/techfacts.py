"""A delimited file's technical card, on a question about decoding or number format (no model call): whether the bytes
are valid UTF-8 (and, if not, the first bad byte and the encoding that reads them), and the decimal mark of each numeric
text column ('11,00' is 11.00 with a decimal comma, not 1,100). 42b16149: the facts held 'DHP 11,00' and no word on the
encoding or the mark, and the answer could not say how to read the value (Fable review 2026-11-22b fix 8)."""
import re

import tools

TECH_Q = re.compile(r"\bdecod|\bencod|\butf-?8\b|\baccents?\b|\bdecimal (?:mark|comma|point|separator)|\bmojibake\b", re.I)
DELIM_EXT = (".csv", ".tsv", ".txt")
COMMA = re.compile(r"^-?\d{1,3}(?:[ .]\d{3})*,\d+$")
POINT = re.compile(r"^-?\d{1,3}(?:[ ,]\d{3})*\.\d+$|^-?\d+\.\d+$")


def encoding_line(raw):
    """'valid UTF-8' or 'not valid UTF-8: first invalid byte 0xE9 at offset 1,234; reads as Windows-1252 ...'."""
    try:
        raw.decode("utf-8")
        return "valid UTF-8" + (" (with a byte-order mark)" if raw.startswith(b"\xef\xbb\xbf") else "")
    except UnicodeDecodeError as e:
        bad = raw[e.start]
        for enc, nm in (("cp1252", "Windows-1252"), ("latin-1", "ISO-8859-1 (Latin-1)")):
            try:
                ch = raw[e.start:e.start + 1].decode(enc)
                return (f"not valid UTF-8: first invalid byte 0x{bad:02X} at offset {e.start:,}; the bytes decode as {nm}, "
                        f"where 0x{bad:02X} is '{ch}'")
            except UnicodeDecodeError:
                continue
        return f"not valid UTF-8: first invalid byte 0x{bad:02X} at offset {e.start:,}"


def decimal_marks(df, limit=4):
    """[(column, 'comma' | 'point', example, value)] for text columns whose numeric-looking cells use one mark."""
    out = []
    for c in df.columns:
        if df[c].dtype.kind in "biufcmM":         # numbers already parsed have no mark left to read
            continue
        v = df[c].dropna().astype(str).str.strip()
        v = v[v != ""]
        if len(v) < 5:
            continue
        nc, np_ = v.str.match(COMMA).mean(), v.str.match(POINT).mean()
        if nc >= 0.5 and nc > np_:
            ex = v[v.str.match(COMMA)].iloc[0]
            out.append((c, "comma", ex, re.sub(r"[ .]", "", ex).replace(",", ".")))   # '11.00', at the decimals written
        if len(out) >= limit:
            break
    return out


def tech_facts(question, sids):
    """-> [(fact line, sid, locator, quote)]"""
    if not TECH_Q.search(question):
        return []
    out = []
    for sid in sids:
        name = tools.name(sid)
        if not name.lower().endswith(DELIM_EXT):
            continue
        try:
            raw = tools.path(sid).read_bytes()
        except OSError:
            continue
        line = f"{name} bytes: {encoding_line(raw)}."
        try:
            marks = decimal_marks(tools.table(sid))
        except Exception:
            marks = []
        if marks:
            line += " Decimal comma in " + "; ".join(f"column {c} ('{ex}' is {val}, the comma is the decimal mark, not a thousands separator)"
                                                    for c, _, ex, val in marks) + "."
        out.append((line, sid, f"{name}, bytes", line[:120]))
    return out
