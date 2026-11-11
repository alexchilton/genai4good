"""GRDF snapshots: the monthly climate-correction series (raw, climate-corrected and the published correction, GWh) and the
annual consumption by region and customer category (MWh and delivery points). 9 of 10 GRDF Test rows were wrong
before this module: a September row given for January 2024 (bacc0272), the 2024 correction peak given the wrong
month (d3f45957), no annual roll-up (aa54d895, e9cec25c), no residential use per delivery point (720e41c9, 8d75f85c,
ebc720ee), July 2026 not reconciled (29422909), the 2024 reference-climate change missed (377d1f5b)."""
import re
import unicodedata

import pandas as pd

import tools

MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
MONTHS.update({m: i + 1 for i, m in enumerate("janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split())})
NAME = {i: m.capitalize() for m, i in list(MONTHS.items())[:12]}
CATS = {"RES": r"residential|résidentiel|households?|homes?", "PRO": r"professional|professionnel", "ENT": r"\benterprises?|entreprises?",
        "TER": r"tertiary|tertiaire", "IND": r"industr", "AGR": r"agricult"}


def _plain(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().replace("-", " ").replace("'", " ")


def _f(x, dec=2):
    return f"{x:,.{dec}f}"


def _monthly(sid, q, out):
    d = tools.table(sid)
    for c in d.columns:
        if c.startswith(("consommation_", "correction_")):
            d[c] = pd.to_numeric(d[c], errors="coerce")
    d["annee"] = pd.to_numeric(d["annee"], errors="coerce").astype("Int64"); d["mois"] = pd.to_numeric(d["mois"], errors="coerce").astype("Int64")
    net = "grdf"
    raw, cor, cc = f"consommation_brute_{net}", f"consommation_corrigee_{net}", f"correction_climatique_{net}"
    if not {raw, cor, cc} <= set(d.columns):
        return
    name = tools.name(sid)
    ql = _plain(q)
    if re.search(r"delivery points?|per point|\bp0\d\d\b|profile|hypothetical bill", ql):
        return                                   # the annual per-point table or a profile question, not the network series
    hits = [(MONTHS[m], int(y)) for m, y in re.findall(r"\b(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", ql)]
    for mo, yr in dict.fromkeys(hits):
        r = d[(d["annee"] == yr) & (d["mois"] == mo)]
        if not len(r):
            out.append((f"{name}: no row for {NAME[mo]} {yr} (the series runs {d['mois_annee'].min()} to {d['mois_annee'].max()}).", sid, name, ""))
            continue
        r = r.iloc[-1]
        diff = r[cor] - r[raw]
        out.append((f"{name}, {NAME[mo]} {yr} ({r['mois_annee']}, version {r['version']}), GRDF network, GWh: raw consumption {_f(r[raw], 0)}, climate-corrected "
                    f"{_f(r[cor], 0)}, published correction_climatique {r[cc]:+,.0f}; corrected minus raw = {diff:+,.0f} GWh"
                    + (f" ({'equals' if diff == r[cc] else f'differs from'} the published correction" + ("" if diff == r[cc] else f" by {diff - r[cc]:+,.0f} GWh") + ")")
                    + f"; correction as a share of raw {100 * r[cc] / r[raw]:+.2f}% (corrected minus raw: {100 * diff / r[raw]:+.2f}%).", sid, f"{name}, {r['mois_annee']}", f"{r[raw]:.0f}"))
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", ql)]
    whole = re.search(r"as a whole|roll(?:ed)? up|annual totals?|all twelve months|whole year|full year|over (?:the year )?20\d\d|for 20\d\d as a year|total for 20\d\d", ql)
    if whole or (years and not hits and re.search(r"\btotal|\bsum\b|twh", ql)):
        for yr in dict.fromkeys(years):
            g = d[d["annee"] == yr]
            if not len(g):
                continue
            R, C, K = g[raw].sum(), g[cor].sum(), g[cc].sum()
            out.append((f"{name}, {yr} roll-up over {len(g)} months (sums of the monthly rows, GRDF network): raw {_f(R, 0)} GWh = {R / 1000:,.2f} TWh; "
                        f"climate-corrected {_f(C, 0)} GWh = {C / 1000:,.2f} TWh; corrected minus raw {C - R:+,.0f} GWh; sum of published corrections {K:+,.0f} GWh; "
                        f"corrected total as a percentage of raw {100 * C / R:.2f}% (from the annual totals, not an average of monthly ratios).",
                        sid, f"{name}, annee {yr}", f"{R:.0f}"))
    if re.search(r"biggest|largest|highest|most|smallest|lowest", ql) and re.search(r"correction|adjust", ql):
        for yr in dict.fromkeys(years) or [None]:
            g = d if yr is None else d[d["annee"] == yr]
            if not len(g):
                continue
            big = g.loc[g[cc].abs().idxmax()]; small = g.loc[g[cc].abs().idxmin()]
            out.append((f"{name}, {'all months' if yr is None else yr}: largest published climate correction in magnitude is {NAME[int(big['mois'])]} {big['annee']} "
                        f"({big['mois_annee']}) at {big[cc]:+,.0f} GWh ({'upward' if big[cc] > 0 else 'downward'}: corrected {_f(big[cor], 0)} vs raw {_f(big[raw], 0)}); "
                        f"smallest in magnitude {NAME[int(small['mois'])]} {small['annee']} at {small[cc]:+,.0f} GWh.", sid, f"{name}, {big['mois_annee']}", f"{big[cc]:.0f}"))


def _annual(sid, q, out):
    d = tools.table(sid)
    if not {"code_categorie", "nombre_points_de_livraison", "consommation_annuelle_en_mwh", "libelle_region_administrative"} <= set(d.columns):
        return
    ql = _plain(q)
    cats = [c for c, p in CATS.items() if re.search(p, ql)]
    if not cats or not re.search(r"per (?:delivery )?point|delivery points?|points? de livraison|per point", ql):
        return
    d = d.copy()
    d["mwh"] = pd.to_numeric(d["consommation_annuelle_en_mwh"], errors="coerce"); d["pts"] = pd.to_numeric(d["nombre_points_de_livraison"], errors="coerce")
    d["yr"] = pd.to_numeric(d["annee_consommation"], errors="coerce")
    regs = []
    for r in d["libelle_region_administrative"].dropna().unique():
        if re.search(r"\b" + re.escape(_plain(r)) + r"\b", ql):
            regs.append(r)
    regs.sort(key=lambda r: ql.find(_plain(r)))
    years = sorted({int(y) for y in re.findall(r"\b(20\d\d)\b", ql)})
    if not regs or not years:
        return
    name = tools.name(sid)
    vals = {}
    for cat in cats[:1]:
        for reg in regs[:2]:
            for yr in years[:2]:
                g = d[(d["code_categorie"] == cat) & (d["libelle_region_administrative"] == reg) & (d["yr"] == yr)]
                if not len(g):
                    out.append((f"{name}: no {cat} rows for {reg} in {yr}.", sid, name, "")); continue
                M, P = g["mwh"].sum(), g["pts"].sum()
                vals[(reg, yr)] = (M, P)
                out.append((f"{name}, {reg} {yr}, code_categorie {cat} ({len(g)} rows summed): consumption {M:,.2f} MWh over {P:,.0f} delivery points = "
                            f"{M / P:,.4f} MWh = {1000 * M / P:,.1f} kWh per delivery point (per delivery point, not per resident).", sid,
                            f"{name}, {reg}, {yr}, {cat}", f"{1000 * M / P:.1f}"))
    if len(years) >= 2:
        for reg in regs[:2]:
            a, b = vals.get((reg, years[0])), vals.get((reg, years[1]))
            if a and b:
                out.append((f"{reg} {cats[0]} {years[0]} -> {years[1]} ({years[0]} as the baseline): total consumption {100 * (b[0] / a[0] - 1):+.2f}%; "
                            f"delivery points {100 * (b[1] / a[1] - 1):+.2f}%; use per delivery point {100 * ((b[0] / b[1]) / (a[0] / a[1]) - 1):+.2f}% "
                            f"({'not the same rate' if abs((b[0] / a[0]) - (b[0] / b[1]) / (a[0] / a[1])) > 1e-4 else 'the same rate'}).", sid, f"{name}, {reg}", "")
                           + ((("No" if abs((b[0] / a[0]) - (b[0] / b[1]) / (a[0] / a[1])) > 1e-4 else "Yes"),) if re.search(r"same rate", ql) else ()))
    if len(regs) >= 2:
        m = re.search(r"(\w[\w ]*?) as (?:the )?baseline", ql)
        base = next((r for r in regs if m and _plain(r) in m.group(1)), regs[-1])
        other = next(r for r in regs[:2] if r != base)
        for yr in years[:2]:
            a, b = vals.get((base, yr)), vals.get((other, yr))
            if a and b:
                out.append((f"{yr} {cats[0]} use per delivery point: {other} {b[0] / b[1]:,.2f} MWh vs {base} {a[0] / a[1]:,.2f} MWh; {other} is "
                            f"{100 * ((b[0] / b[1]) / (a[0] / a[1]) - 1):+.2f}% relative to {base} ({base} as the baseline).", sid, name, ""))


def _reference(sid, q, out):
    if not re.search(r"reference climate|climat de reference|reference period|normal", _plain(q)):
        return
    try:
        pages = tools.pdf_pages(sid)
        if sum(len(p.strip()) for p in pages) < 200:   # the definitions PDF is scanned: no text layer, OCR it
            pages = [p if isinstance(p, str) else str(p) for p in tools.ocr_pages(sid)]
    except Exception:
        return
    for i, t in enumerate(pages, 1):
        flat = re.sub(r"\s+", " ", t)
        old = re.search(r"Jusqu.au mois de (\w+) (\d{4}).{0,160}?p[ée]riode (\d{4}-\d{4})", flat, re.I)
        new = re.search(r"En (\d\d/\d{4}), nous adoptons.{0,200}?p[ée]riode (\d{4}-\d{4})", flat, re.I)
        if new:
            s = flat[old.start() if old else new.start(): flat.find(")", new.end()) + 1 or new.end()]
            v = "Yes" if re.search(r"\bdid (?:grdf )?change\b|\bhas .* changed\b|\bwas .* changed\b", q, re.I) else ""
            gloss = (f"until {old.group(1)} {old.group(2)} the correction used a Météo France reference temperature computed over {old.group(3)}; " if old else "")
            out.append((f"{tools.name(sid)}, page {i} (French): {gloss}from {new.group(1)} GRDF adopts Météo France's updated climate reference, computed over "
                        f"{new.group(2)}. So the reference climate changed in {new.group(1)}: corrected figures before and after that month rest on "
                        f"different reference periods. Quoted: \"{s[:320]}\"", sid, f"{tools.name(sid)}, page {i}", s[:120]) + ((v,) if v else ()))


def grdf_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]"""
    if not re.search(r"\bGRDF\b", context + " " + question):
        return []
    out = []
    for sid in sids:
        n = tools.name(sid).lower()
        try:
            if n.endswith(".csv"):
                cols = set(tools.table(sid).columns)
                if "correction_climatique_grdf" in cols:
                    _monthly(sid, question, out)
                elif "code_categorie" in cols:
                    _annual(sid, question, out)
            elif n.endswith(".pdf"):
                _reference(sid, question, out)
        except Exception:
            continue
    return out
