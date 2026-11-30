# PE Fund Performance: did CalPERS's private equity beat the market?

This project measures whether CalPERS's private equity funds beat the public market. It covers all 484 funds in CalPERS's Private Equity Program fund performance review (as of 31 March 2026), grouped by vintage, and computes:
- TVPI, DPI, RVPI and IRR;
- the Kaplan-Schoar public market equivalent (PME) and direct alpha against the S&P 500 Total Return index and the Russell 2000.

All numbers come from `outputs/metrics.json`.

![PME by vintage](outputs/charts/pme_by_vintage.png)

## Key results

**The program as a whole: barely ahead of the S&P 500.**

| Measure | Value |
|---|---|
| Capital put in | $130.1bn |
| Cash returned | $78.6bn |
| Still invested (NAV) | $119.6bn |
| TVPI | 1.52x |
| DPI | 0.60x |
| Pooled IRR | 12.8% |
| PME vs S&P 500 Total Return | 1.05 (direct alpha +1.4% a year) |
| PME vs Russell 2000 | 1.19 (+4.8% a year) |

The Russell 2000 here is a price index without dividends, which flatters private equity.

**By vintage.**
- **Mature vintages (2007 to 2022):** only 5 of 15 beat the S&P 500 (2011, 2014, 2015, 2017 and 2018). The worst is 2009, with a PME of 0.69.
- **Pre-2007 vintages:** all beat the index, but the list only contains funds that are still active, so those early vintages are survivors.
- **2023 to 2026 vintages:** they show PMEs above 1, but they are mostly unrealised marks (DPI of 0.05x or less) and too young to judge.

**Fund by fund.** 239 of the 484 funds beat the S&P 500; the median fund's PME is 1.00. Against an S&P 500 index fund, CalPERS's private equity has roughly kept pace, not clearly won.

![TVPI by vintage](outputs/charts/tvpi_by_vintage.png)

## The data problem and how it is solved

CalPERS publishes each fund's totals (cash in, cash out, remaining value, net IRR), not its dated cash flows. The PME needs dates, because it compounds every call and distribution at the index's return from its date to the as-of date. So the quarterly flows are reconstructed, consistent with everything CalPERS reports:

- **Calls.** Each fund's cash in is spread over the quarters since its vintage year, following the Takahashi-Alexander (Yale) contribution schedule (25%, 33%, then 50% of the remaining commitment each year), and scaled to the cash in.
- **Distributions.** Each fund's cash out is spread with a gamma-shaped timing. The remaining value is added on 31 March 2026.
- **Calibration to the reported IRR.**
  - The timing scale is solved so the rebuilt flows reproduce the fund's reported net IRR exactly. This works for 149 funds.
  - Where distribution timing cannot reach the reported IRR (usually funds with almost no distributions yet), the speed of the capital calls is solved instead. This works for 135 more.
  - **284 funds reproduce CalPERS's IRR to within 1e-6.** The other 200 use their vintage's median timing:
    - 82 funds have an IRR that CalPERS marks as not meaningful;
    - 118 cannot be fitted, mostly very young funds or funds with irregular histories.
- **Totals.** Cash in, cash out and NAV match CalPERS to the dollar for every fund.

![Reconstruction check](outputs/charts/reconstruction_check.png)

**PME.** The Kaplan-Schoar PME is the sum of future-valued distributions (including NAV) divided by the sum of future-valued calls. Each flow is grown by the index from its date to 31 March 2026, so a value above 1 means private equity beat the index.

**Direct alpha.** Direct alpha (Gredil, Griffiths & Stucke) is the IRR of those future-valued flows: the annual excess return over the index.

**Vintages.** Vintage figures pool all the fund flows of that vintage.

![3D](outputs/charts/funds_3d.png)

## Files

| Path | What it is |
|---|---|
| `data/raw/calpers_pep.html` | CalPERS's table as published (484 funds) |
| `data/raw/SP500TR.json`, `RUT.json`, `GSPC.json`, `URTH.json` | Daily index data from Yahoo Finance; the model uses the first two |
| `data/funds.csv` | The parsed table |
| `src/model.py` | Parsing, flow reconstruction, IRR, PME, direct alpha, vintage and program pooling |
| `src/build_excel.py` | `excel/PE_Vintage_<year>.xlsx` (flows and index levels as inputs; TVPI, DPI, RVPI, XIRR, KS-PME and direct alpha as formulas; fund list) and `excel/PE_Program.xlsx` |
| `src/charts.py` | Charts and `dashboard.html` (pick a vintage and a benchmark; the PME, IRR and direct alpha recompute in the browser) |
| `tests/` | Model tests, Excel parity and dashboard parity |

## Reproduce

```
pip install -r requirements.txt
python src/model.py && python src/build_excel.py && python src/charts.py
pytest -q tests/test_pe.py
python tests/parity.py        # after recalculating the workbooks (LibreOffice)
node tests/dashboard_test.js  # Playwright
```

## Verification

- **77 tests pass.** They cover:
  - all 484 funds parsed;
  - rebuilt flows match CalPERS's totals;
  - every fitted IRR matches the reported one;
  - PME equals TVPI when the index is flat, and equals 1 with zero direct alpha when the fund exactly replicates the index;
  - a known XIRR;
  - vintages add up to the program.
- **Excel vs Python:** 313 values match, worst gap 4.7e-15. This includes Excel's XIRR for IRR and direct alpha.
- **Dashboard vs Python:** the browser's calculations match on 261 values, worst gap 1.2e-15.

![Dashboard](outputs/dashboard_screenshot.png)

## Limitations

- **Reconstructed timing.** The cash flow timing is reconstructed, not CalPERS's actual timing. It reproduces the reported IRR for 284 of 484 funds; the PME for the other 200 depends on the assumed timing. CalPERS publishes the totals and the IRR only.
- **Active funds only.** Fully liquidated funds are not in the table, so older vintages are incomplete and biased toward survivors.
- **Net returns.** The figures are net of fees, as CalPERS reports them, which is the right comparison for an investor choosing between private equity and an index fund.
- **Unrealised value.** Recent vintages rest mostly on managers' marks (NAV), which tend to lag public markets.
- **Russell 2000 is a price index.** It excludes dividends, so the PME against it is biased upward.

## Sources

- CalPERS, [Private Equity Program fund performance review](https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/pep-fund-performance-print), as of 31 March 2026, downloaded 30 November 2026.
- Yahoo Finance daily index levels (^SP500TR, ^RUT).
- Method references:
  - Kaplan and Schoar (2005), "Private Equity Performance: Returns, Persistence, and Capital Flows";
  - Gredil, Griffiths and Stucke (2014), "Benchmarking Private Equity: The Direct Alpha Method";
  - Takahashi and Alexander (2002), "Illiquid Alternative Asset Fund Modeling".

## Development process and use of AI

I chose the question, the data and the benchmarks. I built this with Claude (Anthropic) as a coding assistant. Claude:
- found the CalPERS table;
- wrote the reconstruction, the PME calculations, the Excel builder, the dashboard and the tests.

CalPERS and Yahoo were blocked in Claude's environment, so I downloaded the data with a script it prepared.

Fixing intermediate results shaped the method:
- **Calls and distributions kept apart.** The first version netted calls and distributions within each quarter, which hides capital calls and breaks the PME.
- **Robust IRR solver.** A naive IRR solver failed on funds with mixed-sign flows. It was replaced with one that finds the root nearest 10%.
- **Spurious IRR matches rejected.** Fits that landed on a different root of the IRR equation are now discarded.
