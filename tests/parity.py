"""Excel vs Python: every recalculated vintage workbook and the program workbook against outputs/metrics.json."""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
M = json.load(open(ROOT / "outputs/metrics.json"))
cells = json.load(open(ROOT / "outputs/excel_cells.json"))
n = bad = 0
worst = 0.0


def chk(xl, py, what, tol=1e-9):
    global n, bad, worst
    n += 1
    if isinstance(py, bool):
        ok = xl == py
    else:
        gap = abs(xl - py) / max(1.0, abs(py))
        worst = max(worst, gap)
        ok = gap <= tol
    if not ok:
        bad += 1
        print("MISMATCH", what, xl, py)


for v, x in M["vintages"].items():
    wb = load_workbook(ROOT / f"excel/PE_Vintage_{v}.xlsx", data_only=True)
    exp = {**x, "total": x["cash_out"] + x["nav"]}
    for k, ref in cells[v].items():
        s, c = ref.split("!")
        tol = 1e-6 if "irr" in k or "alpha" in k else 1e-9
        chk(wb[s][c].value, exp[k], f"{v} {k}", tol)
wb = load_workbook(ROOT / "excel/PE_Program.xlsx", data_only=True)["Vintages"]
P, S = M["program"], M["summary"]
for k, py in (("funds", P["funds"]), ("tvpi", P["tvpi"]), ("dpi", P["dpi"]), ("beat", len(S["vintages_beating_sp500"]))):
    chk(wb[cells["_program"][k].split("!")[1]].value, py, f"program {k}")
print(f"checked {n} values, mismatches {bad}, worst gap {worst:.1e} (IRR and direct alpha: Excel XIRR, tolerance 1e-6)")
sys.exit(1 if bad else 0)
