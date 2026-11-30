"""PE fund performance in Excel, live formulas.

excel/PE_Vintage_<year>.xlsx (one per vintage year)
- Flows   the vintage's pooled quarterly calls and distributions (the last date adds the remaining value) and the
          S&P 500 TR and Russell 2000 levels on each date (blue); future-valued flows (formulas)
- Results TVPI, DPI, RVPI, IRR (XIRR), Kaplan-Schoar PME and direct alpha against both indices (formulas)
- Funds   each fund as CalPERS reports it, with its reconstructed IRR and PME
excel/PE_Program.xlsx: every vintage and the whole program.
Blue = inputs, black = formulas, yellow = key outputs.
"""
import datetime as dt
import json

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

import model as Mo

ROOT = Mo.ROOT
A = "Arial"
F_IN, F_CALC = Font(name=A, color="0000FF", size=10), Font(name=A, color="000000", size=10)
F_B, F_T, F_H = Font(name=A, bold=True, size=10), Font(name=A, bold=True, size=14), Font(name=A, bold=True, size=10, color="FFFFFF")
FILL_H, FILL_KEY = PatternFill("solid", fgColor="1E2761"), PatternFill("solid", fgColor="FFF2CC")
NUM, PCT, X2 = "#,##0", "0.0%", '0.00"x"'


def put(ws, ref, v, font=F_IN, fmt=None, fill=None):
    c = ws[ref]
    c.value, c.font = v, font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill


def head(ws, row, cols, widths):
    for j, (h, w) in enumerate(zip(cols, widths)):
        c = ws.cell(row, 1 + j, h)
        c.font, c.fill = F_H, FILL_H
        ws.column_dimensions[chr(65 + j)].width = w


def vintage(v, x, funds, idxs):
    wb = Workbook()
    ws = wb.active
    ws.title = "Flows"
    head(ws, 1, ["Date", "Calls", "Distributions + NAV", "Net flow", "S&P 500 TR", "Russell 2000", "FV calls (S&P)",
                 "FV dist. (S&P)", "FV net (S&P)", "FV calls (R2000)", "FV dist. (R2000)", "FV net (R2000)"],
         [12, 15, 18, 15, 12, 12, 16, 16, 16, 16, 16, 16])
    fl = x["flows"]
    n = len(fl)
    end = 2 + n
    for i, (d, c, p) in enumerate(fl):
        r = 2 + i
        dd = dt.date.fromisoformat(d)
        put(ws, f"A{r}", dd, F_IN, "yyyy-mm-dd")
        put(ws, f"B{r}", c, F_IN, NUM)
        put(ws, f"C{r}", p, F_IN, NUM)
        put(ws, f"D{r}", f"=B{r}+C{r}", F_CALC, NUM)
        for col, k in (("E", "SP500TR"), ("F", "RUT")):
            s, keys = idxs[k]
            put(ws, f"{col}{r}", Mo.level_on(s, keys, dd), F_IN, "#,##0.00")
        for cols, ix in (("GHI", "E"), ("JKL", "F")):
            put(ws, f"{cols[0]}{r}", f"=B{r}*${ix}${end}/{ix}{r}", F_CALC, NUM)
            put(ws, f"{cols[1]}{r}", f"=C{r}*${ix}${end}/{ix}{r}", F_CALC, NUM)
            put(ws, f"{cols[2]}{r}", f"={cols[0]}{r}+{cols[1]}{r}", F_CALC, NUM)
    put(ws, f"A{end}", Mo.AS_OF, F_IN, "yyyy-mm-dd")
    for col, k in (("E", "SP500TR"), ("F", "RUT")):
        s, keys = idxs[k]
        put(ws, f"{col}{end}", Mo.level_on(s, keys, Mo.AS_OF), F_IN, "#,##0.00")
    put(ws, f"D{end}", "index level on the as-of date", F_CALC)
    rs = wb.create_sheet("Results")
    rs.column_dimensions["A"].width, rs.column_dimensions["B"].width = 50, 16
    put(rs, "A1", f"CalPERS private equity, vintage {v}: {x['funds']} funds, as of {Mo.AS_OF}", F_T)
    last = 1 + n
    rng = lambda c: f"Flows!{c}2:{c}{last}"
    rows = [("Cash in (calls)", f"=-SUM({rng('B')})", NUM), ("Cash out + remaining value", f"=SUM({rng('C')})", NUM),
            ("Remaining value (NAV)", x["nav"], NUM), ("TVPI", "=B4/B3", X2), ("DPI", "=(B4-B5)/B3", X2),
            ("RVPI", "=B5/B3", X2), ("IRR (XIRR)", f"=XIRR({rng('D')},{rng('A')},0.1)", PCT),
            ("Kaplan-Schoar PME vs S&P 500 TR", f"=SUM({rng('H')})/-SUM({rng('G')})", X2),
            ("Direct alpha vs S&P 500 TR", f"=XIRR({rng('I')},{rng('A')},0.01)", PCT),
            ("Kaplan-Schoar PME vs Russell 2000", f"=SUM({rng('K')})/-SUM({rng('J')})", X2),
            ("Direct alpha vs Russell 2000", f"=XIRR({rng('L')},{rng('A')},0.01)", PCT),
            ("Beat the S&P 500 (PME > 1)", "=B10>1", None)]
    refs = {}
    keys = ["cash_in", "total", "nav", "tvpi", "dpi", "rvpi", "irr_reconstructed", "ks_pme_SP500TR",
            "direct_alpha_SP500TR", "ks_pme_RUT", "direct_alpha_RUT", "beat_sp500"]
    for i, (t, f, fmt) in enumerate(rows):
        r = 3 + i
        put(rs, f"A{r}", t, F_B)
        put(rs, f"B{r}", f, F_IN if r == 5 else F_CALC, fmt, FILL_KEY if r in (6, 9, 10, 11) else None)
        refs[keys[i]] = f"Results!B{r}"
    if n < 2 or x["irr_reconstructed"] is None:
        for k in ("irr_reconstructed", "direct_alpha_SP500TR", "direct_alpha_RUT"):
            r = int(refs[k].split("B")[1])
            put(rs, f"B{r}", "n/a (a single date)", F_CALC)
            refs.pop(k)
    fs = wb.create_sheet("Funds")
    head(fs, 1, ["Fund", "Committed", "Cash in", "Cash out", "NAV", "TVPI", "DPI", "Reported net IRR",
                 "Reconstructed IRR", "PME vs S&P 500 TR", "Timing method"], [44, 15, 15, 15, 15, 8, 8, 15, 16, 16, 50])
    for i, f in enumerate(funds):
        r = 2 + i
        put(fs, f"A{r}", f["fund"], F_CALC)
        for col, k in zip("BCDE", ("committed", "cash_in", "cash_out", "nav")):
            put(fs, f"{col}{r}", f[k], F_IN, NUM)
        put(fs, f"F{r}", f"=(D{r}+E{r})/C{r}", F_CALC, X2)
        put(fs, f"G{r}", f"=D{r}/C{r}", F_CALC, X2)
        put(fs, f"H{r}", f["net_irr"] if f["net_irr"] is not None else "N/M", F_IN, PCT)
        put(fs, f"I{r}", f["irr_reconstructed"] if f["irr_reconstructed"] is not None else "n/a", F_IN, PCT)
        put(fs, f"J{r}", f["ks_pme_SP500TR"], F_IN, X2)
        put(fs, f"K{r}", f["timing"], F_CALC)
    wb.save(ROOT / f"excel/PE_Vintage_{v}.xlsx")
    return refs


def program(M):
    wb = Workbook()
    ws = wb.active
    ws.title = "Vintages"
    put(ws, "A1", f"CalPERS Private Equity Program: performance vs public markets by vintage, as of {Mo.AS_OF}", F_T)
    head(ws, 3, ["Vintage", "Funds", "Cash in", "Cash out", "NAV", "TVPI", "DPI", "IRR", "PME S&P 500 TR",
                 "Direct alpha S&P", "PME Russell 2000", "Beat S&P?"], [9, 7, 16, 16, 16, 8, 8, 9, 15, 15, 16, 10])
    for i, (v, x) in enumerate(M["vintages"].items()):
        r = 4 + i
        put(ws, f"A{r}", int(v), F_IN, "0")
        put(ws, f"B{r}", x["funds"], F_IN, "0")
        for col, k in zip("CDE", ("cash_in", "cash_out", "nav")):
            put(ws, f"{col}{r}", x[k], F_IN, NUM)
        put(ws, f"F{r}", f"=(D{r}+E{r})/C{r}", F_CALC, X2)
        put(ws, f"G{r}", f"=D{r}/C{r}", F_CALC, X2)
        put(ws, f"H{r}", x["irr_reconstructed"] if x["irr_reconstructed"] is not None else "n/a", F_IN, PCT)
        put(ws, f"I{r}", x["ks_pme_SP500TR"], F_IN, X2)
        put(ws, f"J{r}", x["direct_alpha_SP500TR"] if x["direct_alpha_SP500TR"] is not None else "n/a", F_IN, PCT)
        put(ws, f"K{r}", x["ks_pme_RUT"], F_IN, X2)
        put(ws, f"L{r}", f'=IF(I{r}>1,"yes","no")', F_CALC)
    last = 3 + len(M["vintages"])
    s = last + 2
    st = [("Funds", f"=SUM(B4:B{last})", "0"), ("Program TVPI", f"=(SUM(D4:D{last})+SUM(E4:E{last}))/SUM(C4:C{last})", X2),
          ("Program DPI", f"=SUM(D4:D{last})/SUM(C4:C{last})", X2),
          ("Vintages beating the S&P 500", f'=COUNTIF(L4:L{last},"yes")', "0")]
    out = {}
    for j, (t, f, fmt) in enumerate(st):
        put(ws, f"A{s + j}", t, F_B)
        put(ws, f"C{s + j}", f, F_CALC, fmt, FILL_KEY)
        out[["funds", "tvpi", "dpi", "beat"][j]] = f"Vintages!C{s + j}"
    wb.save(ROOT / "excel/PE_Program.xlsx")
    return out


if __name__ == "__main__":
    M = json.load(open(ROOT / "outputs/metrics.json"))
    idxs = {k: (s, sorted(s)) for k, s in ((k, Mo.index_series(k)) for k in Mo.INDICES)}
    (ROOT / "excel").mkdir(exist_ok=True)
    cells = {v: vintage(v, x, [f for f in M["funds"] if str(f["vintage"]) == v], idxs) for v, x in M["vintages"].items()}
    cells["_program"] = program(M)
    json.dump(cells, open(ROOT / "outputs/excel_cells.json", "w"), indent=1)
    print(len(cells), "workbooks")
