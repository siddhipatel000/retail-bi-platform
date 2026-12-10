"""Build a single self-contained interactive HTML dashboard (Plotly) from the reports."""
import html
import json
import sqlite3

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import ANALYSIS_YEAR, DB_PATH, OUT, REPORTS

BLUE, ORANGE, RED, GREY = "#2563eb", "#f59e0b", "#dc2626", "#9ca3af"
LAYOUT = dict(template="plotly_white", margin=dict(l=50, r=20, t=50, b=40), height=420,
              font=dict(family="Inter, -apple-system, Segoe UI, sans-serif", size=12))


def r(name, **kw):
    return pd.read_csv(REPORTS / name, **kw)


def money(x):
    return f"${x / 1e6:,.1f}M" if abs(x) >= 1e6 else f"${x / 1e3:,.0f}K"


def table(df, money_cols=(), pct_cols=()):
    head = "".join(f"<th>{html.escape(str(c)).replace('_', ' ')}</th>" for c in df.columns)
    rows = []
    for _, row in df.iterrows():
        cells = []
        for c, v in row.items():
            if c in money_cols:
                txt, cls = money(v), " class='neg'" if v < 0 else ""
            elif c in pct_cols:
                txt, cls = f"{v:+.1f}%" if "growth" in c or "yoy" in c else f"{v:.1f}%", ""
            else:
                txt, cls = html.escape(str(v)), ""
            cells.append(f"<td{cls}>{txt}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<div class='tbl'><table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"


def fig_html(fig, first=False):
    fig.update_layout(**LAYOUT)
    return fig.to_html(full_html=False, include_plotlyjs=True if first else False,
                       config={"displaylogo": False, "responsive": True})


SIMULATOR = """
<div class="sim">
  <div class="controls">
    <label>Store <select id="simStore"></select></label>
    <label>Customer traffic <span id="v_traffic"></span><input type="range" id="traffic" min="-30" max="30" value="0" step="1"></label>
    <label>Prices <span id="v_price"></span><input type="range" id="price" min="-10" max="10" value="0" step="1"></label>
    <label>Rent <span id="v_rent"></span><input type="range" id="rent" min="-50" max="20" value="0" step="5"></label>
    <label>Staff hours <span id="v_hours"></span><input type="range" id="hours" min="-40" max="20" value="0" step="5"></label>
    <label>Product cost / waste <span id="v_cogs"></span><input type="range" id="cogs" min="-5" max="5" value="0" step="0.5"></label>
    <button id="simReset" type="button">Reset</button>
  </div>
  <div><table id="simTable"></table><p id="simVerdict" class="verdict"></p>
  <p class="hint">Assumptions: half of staff cost moves with traffic; product cost moves with units sold; price changes don't change traffic.</p></div>
</div>
<style>
.sim{display:grid;grid-template-columns:320px 1fr;gap:24px;background:#f9fafb;border-radius:10px;padding:16px}
@media(max-width:900px){.sim{grid-template-columns:1fr}}
.sim label{display:block;font-size:13px;font-weight:600;margin-bottom:12px} .sim label span{float:right;color:#2563eb}
.sim input[type=range]{width:100%} .sim select{width:100%;padding:6px;margin-top:4px}
.sim button{padding:6px 14px;border:1px solid #d1d5db;border-radius:6px;background:#fff;cursor:pointer}
#simTable td.num{text-align:right;font-variant-numeric:tabular-nums} .verdict{font-size:16px;font-weight:700;margin:10px 0 4px}
.hint{color:#6b7280;font-size:12px}
</style>
<script>
(function(){
  const data = __DATA__;
  const $ = id => document.getElementById(id);
  const sel = $("simStore");
  data.slice().sort((a,b)=>(a.revenue-a.cogs-a.labor-a.occupancy-a.other)-(b.revenue-b.cogs-b.labor-b.occupancy-b.other))
      .forEach(d => { const o=document.createElement("option"); o.value=d.store_id;
        const p=d.revenue-d.cogs-d.labor-d.occupancy-d.other; o.textContent=d.store_name+(p<0?"  (losing money)":""); sel.appendChild(o); });
  const money = v => (v<0?"-":"")+"$"+Math.abs(Math.round(v)).toLocaleString();
  const pct = v => (v>0?"+":"")+v+"%";
  function pnl(d, t, pr, rent, hrs, cg){
    const rev = d.revenue*(1+t)*(1+pr);
    const cogs = d.cogs*(1+t) + cg*rev;
    const labor = d.labor*(0.5+0.5*(1+t))*(1+hrs);
    const occ = d.occupancy + (d.occupancy*0.85)*rent;   // ~85% of occupancy cost is rent
    const lines = {Revenue:rev, "Product cost":-cogs, "Staff cost":-labor, "Rent & utilities":-occ, "Other overhead":-d.other};
    lines["Net profit"] = rev-cogs-labor-occ-d.other; return lines;
  }
  function update(){
    const d = data.find(x => x.store_id == sel.value);
    const t=+$("traffic").value/100, pr=+$("price").value/100, rent=+$("rent").value/100, hrs=+$("hours").value/100, cg=+$("cogs").value/100;
    $("v_traffic").textContent=pct(+$("traffic").value); $("v_price").textContent=pct(+$("price").value);
    $("v_rent").textContent=pct(+$("rent").value); $("v_hours").textContent=pct(+$("hours").value);
    $("v_cogs").textContent=(cg>0?"+":"")+$("cogs").value+" pts";
    const base=pnl(d,0,0,0,0,0), now=pnl(d,t,pr,rent,hrs,cg);
    let h="<tr><th></th><th>2025 actual</th><th>Your scenario</th><th>Change</th></tr>";
    for (const k in base){ const b=k==="Net profit"?"<b>":"", e=k==="Net profit"?"</b>":"";
      h+=`<tr><td>${b}${k}${e}</td><td class="num">${b}${money(base[k])}${e}</td><td class="num">${b}${money(now[k])}${e}</td><td class="num">${money(now[k]-base[k])}</td></tr>`; }
    const m=100*now["Net profit"]/now.Revenue;
    h+=`<tr><td>Net margin</td><td class="num">${(100*base["Net profit"]/base.Revenue).toFixed(1)}%</td><td class="num">${m.toFixed(1)}%</td><td></td></tr>`;
    $("simTable").innerHTML=h;
    const v=$("simVerdict"); v.textContent = now["Net profit"]>=0 ? "Profitable in this scenario" : "Still losing money in this scenario";
    v.style.color = now["Net profit"]>=0 ? "#16a34a" : "#dc2626";
  }
  ["traffic","price","rent","hours","cogs"].forEach(id => $(id).addEventListener("input", update));
  sel.addEventListener("change", update);
  $("simReset").addEventListener("click", () => { ["traffic","price","rent","hours","cogs"].forEach(id => $(id).value=0); update(); });
  update();
})();
</script>
"""


def build():
    pnl = r("store_pnl_2025.csv")
    prods = r("product_performance_2025.csv")
    ops = r("ops_scorecard.csv")
    backtest = r("forecast_backtest.csv")
    outlook = r("demand_outlook_by_store.csv")
    staff = r("staffing_review_2025.csv")
    wait = r("wait_time_by_staffing_status.csv", index_col=0)
    plan = r("staffing_plan_weekly_q1_2026.csv")
    fc = r("demand_forecast_daily_q1_2026.csv", parse_dates=["date"])
    con = sqlite3.connect(DB_PATH)
    daily = pd.read_sql("SELECT d.date, d.store_id, d.transactions, s.format FROM daily_store_sales d "
                        "JOIN stores s USING (store_id)", con, parse_dates=["date"])

    # ---- KPIs
    revenue, profit = pnl.revenue.sum(), pnl.net_profit.sum()
    losing = pnl[pnl.net_profit < 0]
    growth = 100 * (outlook.forecast_q1_2026.sum() / outlook.actual_q1_2025.sum() - 1)
    best = backtest.iloc[0]
    naive = backtest[backtest.model == "Seasonal naive"].iloc[0]
    kpis = [("Revenue " + str(ANALYSIS_YEAR), money(revenue)),
            ("Net profit", money(profit)),
            ("Net margin", f"{100 * profit / revenue:.1f}%"),
            ("Stores losing money", f"{len(losing)} of {len(pnl)}"),
            ("Q1 2026 demand vs Q1 2025", f"{growth:+.1f}%"),
            ("Forecast error (WAPE)", f"{best['WAPE %']:.1f}%")]
    kpi_html = "".join(f"<div class='kpi'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for l, v in kpis)

    # ---- 1. profitability
    p = pnl.sort_values("net_profit")
    f1 = go.Figure(go.Bar(x=p.store_name, y=p.net_profit, marker_color=[RED if v < 0 else BLUE for v in p.net_profit],
                          customdata=p[["net_margin_pct", "main_issue"]].fillna(""),
                          hovertemplate="%{x}<br>Net profit $%{y:,.0f}<br>Margin %{customdata[0]:.1f}%"
                                        "<br>%{customdata[1]}<extra></extra>"))
    f1.update_layout(title=f"Net profit by store, {ANALYSIS_YEAR}", yaxis_title="Net profit ($)", xaxis_tickangle=-60)
    losing_tbl = table(losing[["store_name", "format", "revenue", "net_profit", "net_margin_pct",
                               "main_issue", "evidence", "recommendation"]],
                       money_cols=("revenue", "net_profit"), pct_cols=("net_margin_pct",))

    # ---- 2. products
    f2 = make_subplots(rows=1, cols=2, subplot_titles=("Retail", "Restaurant"), horizontal_spacing=0.18)
    for i, fmt in enumerate(["Retail", "Restaurant"], start=1):
        d = prods[prods.format == fmt].sort_values("revenue")
        f2.add_trace(go.Bar(y=d.product_name, x=d.revenue, orientation="h", marker_color=BLUE if i == 1 else ORANGE,
                            customdata=d[["units", "yoy_growth_pct", "margin_pct"]],
                            hovertemplate="%{y}<br>Revenue $%{x:,.0f}<br>Units %{customdata[0]:,.0f}"
                                          "<br>YoY %{customdata[1]:+.1f}%<br>Margin %{customdata[2]:.0f}%<extra></extra>",
                            showlegend=False), 1, i)
    f2.update_layout(title=f"Revenue by product, {ANALYSIS_YEAR}")
    movers = pd.concat([prods.nlargest(3, "yoy_growth_pct"), prods.nsmallest(2, "yoy_growth_pct")])
    movers_tbl = table(movers[["product_name", "format", "revenue", "yoy_growth_pct", "margin_pct"]],
                       money_cols=("revenue",), pct_cols=("yoy_growth_pct", "margin_pct"))

    # ---- 3. demand + forecast (dropdown: all stores or one store)
    hist = daily[daily.date >= "2025-09-01"]
    f3 = go.Figure()
    options = [("All stores", None)] + [(n, s) for s, n in pnl.sort_values("store_id")[["store_id", "store_name"]].values]
    for k, (label, sid) in enumerate(options):
        h = hist if sid is None else hist[hist.store_id == sid]
        f_ = fc if sid is None else fc[fc.store_id == sid]
        h, f_ = h.groupby("date").transactions.sum(), f_.groupby("date").forecast_transactions.sum()
        f3.add_trace(go.Scatter(x=h.index, y=h.values, name="Actual", line=dict(color="#111827", width=1.3), visible=k == 0))
        f3.add_trace(go.Scatter(x=f_.index, y=f_.values, name="Forecast", line=dict(color=BLUE, width=1.6, dash="dot"),
                                visible=k == 0))
    buttons = [dict(label=label, method="update",
                    args=[{"visible": [j // 2 == k for j in range(2 * len(options))]},
                          {"title": f"Daily transactions: {label}"}]) for k, (label, _) in enumerate(options)]
    f3.update_layout(title="Daily transactions: All stores", yaxis_title="Transactions",
                     updatemenus=[dict(buttons=buttons, x=1, xanchor="right", y=1.15, yanchor="top")])

    mon = daily.groupby([daily.date.dt.to_period("M").astype(str), "format"]).agg(
        tx=("transactions", "sum"), n=("store_id", "nunique"))
    mon = (mon.tx / mon.n).unstack()
    f4 = go.Figure([go.Scatter(x=mon.index, y=mon[f], name=f, mode="lines+markers", line=dict(color=c))
                    for f, c in [("Retail", BLUE), ("Restaurant", ORANGE)]])
    f4.update_layout(title="Monthly transactions per store (seasonality)", yaxis_title="Transactions")
    model_tbl = table(backtest)
    up = outlook.merge(pnl[["store_id", "store_name"]]).sort_values("growth_pct", ascending=False)
    outlook_tbl = table(pd.concat([up.head(5), up.tail(5)])[["store_name", "actual_q1_2025", "forecast_q1_2026",
                                                              "growth_pct", "peak_week"]], pct_cols=("growth_pct",))

    # ---- 4. staffing
    f5 = go.Figure([go.Bar(x=wait.columns, y=wait.loc[f], name=f, marker_color=c)
                    for f, c in [("Retail", BLUE), ("Restaurant", ORANGE)] if f in wait.index])
    f5.update_layout(title="Average customer wait by staffing level", yaxis_title="Minutes", barmode="group", height=360)
    over = staff.head(5)[["store_name", "avg_coverage", "pct_days_overstaffed", "excess_labor_cost"]]
    under = staff.sort_values("pct_days_understaffed", ascending=False).head(5)[
        ["store_name", "avg_coverage", "pct_days_understaffed", "avg_wait_minutes"]]
    plan_week = plan.groupby("store_name").agg(avg_weekly_hours=("recommended_hours", "mean"),
                                               avg_fte=("recommended_fte", "mean"),
                                               q1_labor_budget=("labor_budget", "sum")).round(1).reset_index()
    plan_tbl = table(plan_week.sort_values("q1_labor_budget", ascending=False), money_cols=("q1_labor_budget",))

    # ---- 5. operations
    f6 = go.Figure()
    for fmt, c in [("Retail", BLUE), ("Restaurant", ORANGE)]:
        d = ops[ops.format == fmt]
        f6.add_trace(go.Scatter(x=d.wait_min, y=d.csat, mode="markers", name=fmt,
                                marker=dict(size=11, color=c, line=dict(width=1, color="white")),
                                customdata=d[["store_name", "ops_score"]],
                                hovertemplate="%{customdata[0]}<br>Wait %{x:.1f} min<br>CSAT %{y:.2f}"
                                              "<br>Score %{customdata[1]:.0f}<extra></extra>"))
    f6.update_layout(title="Satisfaction vs. wait time (each dot = a store)", xaxis_title="Avg wait (minutes)",
                     yaxis_title="Avg satisfaction (1-5)")
    needs = ops[ops.needs_improvement][["store_name", "format", "ops_score", "csat", "wait_min", "waste_pct", "issues"]]
    needs_tbl = table(needs)

    # ---- 6. turnaround plan + what-if simulator
    tp = r("turnaround_plan.csv").sort_values("profit")
    f7 = go.Figure([
        go.Bar(y=tp.store_name, x=tp.profit, orientation="h", name=f"{ANALYSIS_YEAR} profit", marker_color=RED),
        go.Bar(y=tp.store_name, x=tp.profit_after_plan, orientation="h", name="After turnaround plan",
               marker_color=BLUE)])
    f7.update_layout(title="Loss-making stores: profit before and after the plan", barmode="group",
                     xaxis_title="Net profit ($)", height=480, yaxis=dict(autorange="reversed"))
    tp_tbl = table(tp[["store_name", "profit", "lease_saving", "staffing_saving", "waste_saving",
                       "profit_after_plan", "sales_increase_to_break_even_pct", "decision"]],
                   money_cols=("profit", "lease_saving", "staffing_saving", "waste_saving", "profit_after_plan"),
                   pct_cols=("sales_increase_to_break_even_pct",))
    fixed = int((tp.profit_after_plan >= 0).sum())
    sim_html = SIMULATOR.replace("__DATA__", json.dumps(r("simulator_base_pnl.csv").to_dict("records")))

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retail & Restaurant BI Dashboard</title>
<style>
body{{margin:0;font-family:Inter,-apple-system,"Segoe UI",sans-serif;background:#f5f6f8;color:#111827}}
header{{background:#111827;color:#fff;padding:28px 40px}} header h1{{margin:0;font-size:24px}}
header p{{margin:6px 0 0;color:#cbd5e1}}
nav{{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e7eb;padding:10px 40px;z-index:10}}
nav a{{margin-right:18px;color:#2563eb;text-decoration:none;font-weight:600;font-size:14px}}
main{{max-width:1200px;margin:0 auto;padding:24px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:24px}}
.kpi{{background:#fff;border-radius:10px;padding:16px;box-shadow:0 1px 2px rgba(0,0,0,.06)}}
.kpi .v{{font-size:24px;font-weight:700}} .kpi .l{{color:#6b7280;font-size:13px;margin-top:4px}}
section{{background:#fff;border-radius:12px;padding:20px 24px;margin-bottom:24px;box-shadow:0 1px 2px rgba(0,0,0,.06)}}
section h2{{margin:0 0 4px;font-size:20px}} .q{{color:#6b7280;margin:0 0 12px}}
h3{{font-size:15px;margin:18px 0 8px}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:20px}} @media(max-width:900px){{.grid2{{grid-template-columns:1fr}}}}
.tbl{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:13px}}
th{{text-align:left;background:#f9fafb;color:#374151;padding:8px;border-bottom:1px solid #e5e7eb;text-transform:capitalize}}
td{{padding:7px 8px;border-bottom:1px solid #f1f5f9;vertical-align:top}} td.neg{{color:{RED};font-weight:600}}
footer{{text-align:center;color:#9ca3af;font-size:12px;padding:20px}}
</style></head><body>
<header><h1>Retail & Restaurant Business Intelligence</h1>
<p>50 locations · 30 retail shops, 20 restaurants · history {daily.date.min():%b %Y} – {daily.date.max():%b %Y} · forecast Q1 2026</p></header>
<nav><a href="#profit">Profitability</a><a href="#products">Products</a><a href="#demand">Demand forecast</a>
<a href="#staffing">Staffing</a><a href="#ops">Operations</a><a href="#whatif">Turnaround & what-if</a></nav>
<main>
<div class="kpis">{kpi_html}</div>

<section id="profit"><h2>1. Which stores are losing money?</h2>
<p class="q">{len(losing)} stores lost a combined {money(-losing.net_profit.sum())} in {ANALYSIS_YEAR}. Each one's main cost problem is
found by comparing its cost ratios with the typical store of the same format.</p>
{fig_html(f1, first=True)}<h3>Loss-making stores: diagnosis and action</h3>{losing_tbl}</section>

<section id="products"><h2>2. Which products sell the most?</h2>
<p class="q">Hover a bar for units, margin and year-over-year growth.</p>
{fig_html(f2)}<h3>Biggest movers vs. {ANALYSIS_YEAR - 1}</h3>{movers_tbl}</section>

<section id="demand"><h2>3. When will demand increase?</h2>
<p class="q">The forecast model was tested on Q4 2025 before being trusted: it cut error from {naive['WAPE %']:.1f}% (copy last year)
to {best['WAPE %']:.1f}%. Pick a store from the menu to see its forecast.</p>
{fig_html(f3)}
<div class="grid2"><div>{fig_html(f4)}</div><div><h3>Model back-test (Q4 2025, lower is better)</h3>{model_tbl}
<h3>Fastest-growing and shrinking stores, Q1 2026 vs Q1 2025</h3>{outlook_tbl}</div></div></section>

<section id="staffing"><h2>4. How much staff should be scheduled?</h2>
<p class="q">Recommended hours = forecast transactions ÷ labor standard (with a minimum crew). Under-staffed days mean longer waits;
over-staffed days are wasted wages.</p>
<div class="grid2"><div>{fig_html(f5)}</div><div><h3>Most over-staffed (2025)</h3>{table(over, money_cols=("excess_labor_cost",))}
<h3>Most under-staffed (2025)</h3>{table(under)}</div></div>
<h3>Q1 2026 staffing plan per store (weekly averages)</h3>{plan_tbl}</section>

<section id="ops"><h2>5. Which locations need operational improvements?</h2>
<p class="q">Score = average of satisfaction, wait time, waste, labor productivity and margin, compared within format (50 = typical store).</p>
{fig_html(f6)}<h3>Stores flagged for improvement</h3>{needs_tbl}</section>

<section id="whatif"><h2>6. How do we turn the losing stores around?</h2>
<p class="q">Three realistic fixes, each based on what peer stores already achieve: renegotiate the lease to peer level at renewal,
stop over-scheduling staff, and cut waste halfway to the typical store. {fixed} of {len(tp)} losing stores get back to profit;
the rest need a sales push or should be considered for closing.</p>
{fig_html(f7)}<h3>Turnaround plan per store</h3>{tp_tbl}
<h3>What-if simulator: try your own plan for any store</h3>{sim_html}</section>
</main><footer>Synthetic data generated for demonstration · built with Python, SQL (SQLite), scikit-learn and Plotly</footer>
</body></html>"""
    (OUT / "dashboard.html").write_text(page, encoding="utf-8")
    print(f"Wrote {OUT / 'dashboard.html'} ({(OUT / 'dashboard.html').stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    build()
