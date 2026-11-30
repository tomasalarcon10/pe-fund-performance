"""PE fund performance: did CalPERS's private equity funds beat the public market? (writes outputs/metrics.json)

Data: CalPERS Private Equity Program fund performance review (every active fund: vintage, committed, cash in, cash
out, cash out + remaining value, net IRR, multiple; as of 31 March 2026) and daily S&P 500 Total Return and Russell
2000 levels from Yahoo Finance.

CalPERS publishes totals, not dated cash flows, and the PME needs dates. So each fund's quarterly cash flows are
reconstructed, consistent with everything CalPERS reports:
- calls: CalPERS's cash in, spread over the first years like the Takahashi-Alexander (Yale) contribution schedule
  (25%, 33%, 50%, 50%... of the remaining commitment each year), cut at the as-of date and scaled to cash in;
- distributions: CalPERS's cash out, spread with a gamma-shaped timing whose scale is solved so the reconstructed
  flows reproduce the fund's reported net IRR exactly (funds without a meaningful IRR use the median timing of
  their vintage, or of all funds);
- the remaining value (NAV) as a final flow on the as-of date.
The totals (cash in, cash out, NAV) match CalPERS's to the dollar, and the IRR matches for every fund the solver can
fit. On those flows: TVPI, DPI, RVPI, IRR, Kaplan-Schoar PME and direct alpha against each index, per fund, per
vintage (pooled) and for the whole program.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AS_OF = dt.date(2026, 3, 31)
SHAPE = 3.0                      # gamma shape for distribution timing
TA_RATES = [0.25, 0.333, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
INDICES = {"SP500TR": "S&P 500 Total Return", "RUT": "Russell 2000 (price)"}


def money(s):
    s = s.replace("$", "").replace(",", "").strip()
    return float(s) if s and s not in ("-", "N/M") else None


def pct(s):
    m = re.match(r"(-?\d+(\.\d+)?)%", s.strip())
    return float(m.group(1)) / 100 if m else None


def parse():
    s = open(ROOT / "data/raw/calpers_pep.html", encoding="utf-8", errors="ignore").read()
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S)
    out = []
    for r in rows:
        c = [html.unescape(re.sub("<[^>]+>", "", x)).strip() for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
        if len(c) != 8 or c[0] == "Fund" or not c[1].isdigit():
            continue
        ci, co, tv = money(c[3]), money(c[4]), money(c[5])
        if not ci or co is None or tv is None:
            continue
        out.append({"fund": c[0], "vintage": int(c[1]), "committed": money(c[2]), "cash_in": ci, "cash_out": co,
                    "total_value": tv, "nav": max(tv - co, 0.0), "net_irr": pct(c[6]), "irr_text": c[6], "multiple_text": c[7]})
    with open(ROOT / "data/funds.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    return out


def index_series(name):
    r = json.load(open(ROOT / f"data/raw/{name}.json"))["chart"]["result"][0]
    out = {}
    for ts, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if c is not None:
            out[dt.datetime.fromtimestamp(ts, dt.UTC).date()] = c
    return out


def quarter_ends(start_year):
    q, out = dt.date(start_year, 3, 31), []
    while q <= AS_OF:
        out.append(q)
        m = q.month + 3
        y = q.year + (m > 12)
        m = m - 12 if m > 12 else m
        q = dt.date(y, m, 31 if m in (3, 12) else 30)
    return out


def level_on(series, keys, d):
    """Index level on the last trading day at or before d (keys sorted)."""
    import bisect
    i = bisect.bisect_right(keys, d) - 1
    return series[keys[i]]


def xirr(flows):
    """IRR of dated flows (actual/365, like Excel XIRR): the root of NPV nearest to 10%, found on a grid then by
    bisection. None if NPV never changes sign."""
    d0 = min(d for d, _ in flows)
    t = [((d - d0).days / 365, a) for d, a in flows if a]

    def npv(r):
        return sum(a / (1 + r) ** x for x, a in t)
    grid = [-0.95 + 0.01 * i for i in range(396)]
    vals = [npv(r) for r in grid]
    roots = [i for i in range(len(grid) - 1) if vals[i] == 0 or vals[i] * vals[i + 1] < 0]
    if not roots:
        return None
    i = min(roots, key=lambda i: abs(grid[i] - 0.10))
    lo, hi, flo = grid[i], grid[i + 1], vals[i]
    for _ in range(100):
        mid = (lo + hi) / 2
        fm = npv(mid)
        if flo * fm <= 0:
            hi = mid
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


def call_weights(n, speed=1.0):
    unf, w = 1.0, []
    for k in range(n):
        y = k // 4
        rate = min(1.0, TA_RATES[min(y, len(TA_RATES) - 1)] * speed) / 4
        c = unf * rate
        w.append(c)
        unf -= c
    s = sum(w)
    return [x / s for x in w]


def dist_weights(n, theta):
    w = [((k + 0.5) ** (SHAPE - 1)) * math.exp(-(k + 0.5) / theta) for k in range(n)]
    s = sum(w)
    return [x / s for x in w]


def flows_for(f, theta, qs, speed=1.0):
    n = len(qs)
    cw, dw = call_weights(n, speed), dist_weights(n, theta)
    fl = [(qs[k], -f["cash_in"] * cw[k], f["cash_out"] * dw[k]) for k in range(n)]
    fl[-1] = (fl[-1][0], fl[-1][1], fl[-1][2] + f["nav"])
    return fl, cw, dw


def net(fl):
    return [(d, c + p) for d, c, p in fl]


def solve(irr, target, grid):
    vals = [irr(x) for x in grid]
    for i in range(len(grid) - 1):
        a, b = vals[i], vals[i + 1]
        if a is not None and b is not None and (a - target) * (b - target) <= 0:
            lo, hi, flo = grid[i], grid[i + 1], a
            break
    else:
        return None
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        v = irr(mid)
        if v is None:
            return None
        if (v - target) * (flo - target) <= 0:
            hi = mid
        else:
            lo, flo = mid, v
    x = math.sqrt(lo * hi)
    v = irr(x)
    return x if v is not None and abs(v - target) < 1e-6 else None


def fit(f, qs, theta_default):
    """Timing that reproduces the reported net IRR: first the distribution timing (theta); if that cannot reach it
    (for example a fund with almost no distributions yet), the speed of the capital calls at a default theta."""
    if f["net_irr"] is None:
        return None, 1.0, "IRR not meaningful (N/M): vintage median timing"
    t = f["net_irr"]
    if f["cash_out"] > 0:
        th = solve(lambda x: xirr(net(flows_for(f, x, qs)[0])), t, [0.5 * 1.15 ** i for i in range(50)])
        if th:
            return th, 1.0, "distribution timing fitted to the reported IRR"
    if theta_default is None:
        return None, 1.0, None
    sp = solve(lambda x: xirr(net(flows_for(f, theta_default, qs, x)[0])), t, [0.05 * 1.12 ** i for i in range(45)])
    if sp:
        return theta_default, sp, "call speed fitted to the reported IRR"
    return None, 1.0, "reported IRR not reachable: vintage median timing"


def pme(fl, idx, keys):
    """Kaplan-Schoar PME and direct alpha (Gredil, Griffiths & Stucke) for dated flows."""
    end = level_on(idx, keys, AS_OF)
    g = [(d, end / level_on(idx, keys, d), c, p) for d, c, p in fl]
    ins = -sum(c * x for _, x, c, _ in g)
    outs = sum(p * x for _, x, _, p in g)
    return outs / ins, xirr([(d, (c + p) * x) for d, x, c, p in g])


def metrics(f, fl, idxs):
    ci, co, nav = f["cash_in"], f["cash_out"], f["nav"]
    m = {"tvpi": (co + nav) / ci, "dpi": co / ci, "rvpi": nav / ci, "irr_reconstructed": xirr(net(fl))}
    for k, (s, keys) in idxs.items():
        ks, da = pme(fl, s, keys)
        m[f"ks_pme_{k}"], m[f"direct_alpha_{k}"] = ks, da
    return m


def pool(fs):
    agg = {}
    for f in fs:
        for d, c, p in f["flows"]:
            a = agg.setdefault(d, [0.0, 0.0])
            a[0] += c
            a[1] += p
    return sorted((dt.date.fromisoformat(d), c, p) for d, (c, p) in agg.items())


def run():
    funds = parse()
    idxs = {k: (s, sorted(s)) for k, s in ((k, index_series(k)) for k in INDICES)}
    import statistics
    fits = {}
    for f in funds:                                   # pass 1: distribution timing where it reproduces the IRR
        qs = quarter_ends(f["vintage"])
        th, sp, how = fit(f, qs, None) if f["cash_out"] > 0 and f["net_irr"] is not None else (None, 1.0, None)
        if th:
            fits.setdefault(f["vintage"], []).append(th)
            f["theta"], f["call_speed"], f["timing"] = th, sp, how
    allmed = statistics.median([x for v in fits.values() for x in v])
    for f in funds:                                   # pass 2: the rest
        if f.get("timing"):
            continue
        qs = quarter_ends(f["vintage"])
        dflt = statistics.median(fits[f["vintage"]]) if f["vintage"] in fits else allmed
        th, sp, how = fit({**f, "cash_out": 0.0} if f["cash_out"] <= 0 else f, qs, dflt)
        f["theta"], f["call_speed"], f["timing"] = th or dflt, sp, how
    for f in funds:
        qs = quarter_ends(f["vintage"])
        f["quarters"] = len(qs)
        fl, cw, dw = flows_for(f, f["theta"], qs, f["call_speed"])
        f["flows"] = [(d.isoformat(), c, p) for d, c, p in fl]
        f.update(metrics(f, fl, idxs))
    vint = {}
    for v in sorted({f["vintage"] for f in funds}):
        fs = [f for f in funds if f["vintage"] == v]
        fl = pool(fs)
        tot = {k: sum(f[k] for f in fs) for k in ("committed", "cash_in", "cash_out", "nav")}
        m = metrics({**tot}, fl, idxs)
        vint[str(v)] = {"vintage": v, "funds": len(fs), **tot, **m,
                        "beat_sp500": m["ks_pme_SP500TR"] > 1, "flows": [(d.isoformat(), c, p) for d, c, p in fl]}
    pfl = pool(funds)
    tot = {k: sum(f[k] for f in funds) for k in ("committed", "cash_in", "cash_out", "nav")}
    prog = {**tot, **metrics(tot, pfl, idxs), "funds": len(funds)}
    fitted = [f for f in funds if "fitted" in f["timing"]]
    summary = {"as_of": AS_OF.isoformat(), "funds": len(funds), "fitted": len(fitted),
               "max_irr_fit_error": max(abs(f["irr_reconstructed"] - f["net_irr"]) for f in fitted),
               "vintages": len(vint), "vintages_beating_sp500": [v for v, x in vint.items() if x["beat_sp500"]],
               "vintages_beating_rut": [v for v, x in vint.items() if x["ks_pme_RUT"] > 1],
               "funds_beating_sp500": sum(f["ks_pme_SP500TR"] > 1 for f in funds),
               "median_ks_pme_sp500": statistics.median(f["ks_pme_SP500TR"] for f in funds),
               "theta_median_quarters": allmed,
               "timing_methods": {h: sum(f["timing"] == h for f in funds) for h in sorted({f["timing"] for f in funds})}}
    M = {"indices": INDICES, "summary": summary, "program": prog, "vintages": vint,
         "funds": [{k: v for k, v in f.items()} for f in funds]}
    json.dump(M, open(ROOT / "outputs/metrics.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in summary.items()}, indent=1))
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in prog.items() if not isinstance(v, list)})


if __name__ == "__main__":
    run()
