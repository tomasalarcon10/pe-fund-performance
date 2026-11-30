"""Charts (PNG + HTML) and dashboard.html."""
import datetime as dt
import json

import plotly.graph_objects as go

import model as Mo

ROOT = Mo.ROOT
CH = ROOT / "outputs/charts"
NAVY, GOLD, GREEN, RED, TEAL, MUTED = "#1E2761", "#C9A227", "#1E7F5C", "#B3412E", "#2E86AB", "#5B6475"


def lay(fig, title, h=600, w=1150):
    fig.update_layout(title=dict(text=title, x=0.02, font=dict(size=19, color="#1F2430")), height=h, width=w,
                      paper_bgcolor="white", plot_bgcolor="white", font=dict(family="Calibri, Arial", color=MUTED, size=13),
                      legend=dict(orientation="h", y=1.07), margin=dict(l=80, r=40, t=100, b=60))
    fig.update_xaxes(gridcolor="#E3E7EE")
    fig.update_yaxes(gridcolor="#E3E7EE")
    return fig


def save(fig, name):
    CH.mkdir(parents=True, exist_ok=True)
    fig.write_html(CH / f"{name}.html", include_plotlyjs="cdn")
    fig.write_image(CH / f"{name}.png", scale=2)


def run():
    M = json.load(open(ROOT / "outputs/metrics.json"))
    V = M["vintages"]
    vs = list(V)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=vs, y=[V[v]["ks_pme_SP500TR"] for v in vs], name="KS-PME vs S&P 500 TR",
                         marker_color=[GREEN if V[v]["ks_pme_SP500TR"] > 1 else RED for v in vs],
                         text=[f"{V[v]['ks_pme_SP500TR']:.2f}" for v in vs], textposition="outside"))
    fig.add_trace(go.Scatter(x=vs, y=[V[v]["ks_pme_RUT"] for v in vs], name="KS-PME vs Russell 2000", mode="markers",
                             marker=dict(color=NAVY, size=10, symbol="diamond")))
    fig.add_hline(y=1, line=dict(color=MUTED, dash="dot"), annotation_text="= market")
    lay(fig, "Did CalPERS private equity beat the market? Kaplan-Schoar PME by vintage (above 1 = beat it)")
    fig.update_yaxes(title="PME")
    save(fig, "pme_by_vintage")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=vs, y=[V[v]["dpi"] for v in vs], name="DPI (cash returned)", marker_color=NAVY))
    fig.add_trace(go.Bar(x=vs, y=[V[v]["rvpi"] for v in vs], name="RVPI (still on paper)", marker_color=GOLD))
    fig.update_layout(barmode="stack")
    lay(fig, "TVPI by vintage = DPI (realised) + RVPI (unrealised)")
    fig.update_yaxes(title="x cash in")
    save(fig, "tvpi_by_vintage")
    F = [f for f in M["funds"] if "fitted" in f["timing"]]
    fig = go.Figure(go.Scatter(x=[f["net_irr"] * 100 for f in F], y=[f["irr_reconstructed"] * 100 for f in F], mode="markers",
                               marker=dict(color=TEAL, size=6, opacity=0.6), text=[f["fund"] for f in F]))
    fig.add_trace(go.Scatter(x=[-60, 120], y=[-60, 120], mode="lines", line=dict(color=RED, dash="dot"), showlegend=False))
    lay(fig, f"Reconstruction check: {len(F)} funds whose rebuilt cash flows reproduce CalPERS's reported net IRR", h=560)
    fig.update_xaxes(title="Reported net IRR (%)")
    fig.update_yaxes(title="IRR of reconstructed flows (%)")
    save(fig, "reconstruction_check")
    A = [f for f in M["funds"]]
    fig = go.Figure(go.Scatter3d(x=[f["vintage"] for f in A], y=[min(f["tvpi"], 4) for f in A], z=[min(f["ks_pme_SP500TR"], 3) for f in A],
                                 mode="markers", text=[f["fund"] for f in A],
                                 marker=dict(size=[max(3, min(14, f["cash_in"] / 1e8)) for f in A],
                                             color=[min(f["ks_pme_SP500TR"], 2) for f in A], colorscale=[[0, RED], [0.5, "#F4F4F4"], [1, GREEN]],
                                             cmin=0, cmax=2, colorbar=dict(title="PME"))))
    lay(fig, "All 484 funds: vintage, TVPI and PME vs the S&P 500 (size = cash in; capped for display)", h=780)
    fig.update_layout(scene=dict(xaxis_title="Vintage", yaxis_title="TVPI", zaxis_title="PME", camera=dict(eye=dict(x=1.6, y=-1.6, z=0.8))))
    save(fig, "funds_3d")
    idxs = {k: (s, sorted(s)) for k, s in ((k, Mo.index_series(k)) for k in Mo.INDICES)}
    dates = sorted({d for x in V.values() for d, _, _ in x["flows"]} | {Mo.AS_OF.isoformat()})
    lv = {k: {d: Mo.level_on(s, keys, dt.date.fromisoformat(d)) for d in dates} for k, (s, keys) in idxs.items()}
    data = {"vint": {v: {k: x[k] for k in ("funds", "cash_in", "cash_out", "nav", "flows")} for v, x in V.items()},
            "funds": [{"n": f["fund"], "v": f["vintage"], "ci": f["cash_in"], "tv": f["cash_out"] + f["nav"], "irr": f["net_irr"],
                       "pme": f["ks_pme_SP500TR"]} for f in M["funds"]], "lv": lv, "asof": Mo.AS_OF.isoformat()}
    html = (ROOT / "src/dashboard_template.html").read_text(encoding="utf-8")
    (ROOT / "dashboard.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")
    print("charts + dashboard")


if __name__ == "__main__":
    run()
