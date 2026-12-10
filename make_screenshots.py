#!/usr/bin/env python3
"""Render README screenshots from data/latest.json (matplotlib, dark theme)."""
import json, math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

s = json.load(open("data/latest.json"))
plt.rcParams.update({"figure.facecolor": "#0d1117", "axes.facecolor": "#161b22",
                     "text.color": "#e6edf3", "axes.labelcolor": "#8b949e",
                     "xtick.color": "#8b949e", "ytick.color": "#8b949e",
                     "axes.edgecolor": "#21262d"})
COLORS = {"raydium": "#14f195", "orca": "#ffd60a",
          "meteora": "#9945ff", "pumpswap": "#ff6b6b"}
COHORTS = ["0-24h", "1-7d", "7-30d"]

fig, ax = plt.subplots(figsize=(10, 4.2))
for j, dex in enumerate(s["buckets"]):
    rates = [(s["buckets"][dex][c]["alive_rate"] or 0) * 100 for c in COHORTS]
    x = [i + (j - 1.5) * 0.19 for i in range(3)]
    ax.bar(x, rates, width=0.18, label=dex, color=COLORS[dex])
    for xi, r in zip(x, rates):
        ax.text(xi, r + 2, f"{r:.0f}%", ha="center", fontsize=9)
ax.set_xticks(range(3), COHORTS); ax.set_ylabel("alive rate % (sampled)")
ax.set_title("Alive rate by DEX x age cohort — Solana Liquidity Half-Life")
ax.legend(frameon=False, loc='upper left'); ax.set_ylim(0, 115)
fig.tight_layout(); fig.savefig("screenshots/1-alive-rate.png", dpi=130)

fig, ax = plt.subplots(figsize=(7, 4.6))
for alive, color, label in [(True, "#14f195", "alive"), (False, "#8b949e", "below threshold")]:
    pts = [p for p in s["scatter"] if p["alive"] == alive and p["reserve_usd"] > 0]
    ax.scatter([p["age_h"] + 1 for p in pts], [p["reserve_usd"] for p in pts],
               s=9, alpha=0.65, color=color, label=f"{label} ({len(pts)})")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("pool age (hours)"); ax.set_ylabel("reserve USD")
ax.set_title("Pool age vs liquidity decay (680 sampled pools)")
ax.legend(frameon=False)
fig.tight_layout(); fig.savefig("screenshots/2-decay-scatter.png", dpi=130)

rows = sorted(s["sectors"].items(), key=lambda kv: -kv[1]["volume_24h_usd"])
total = sum(v["volume_24h_usd"] for _, v in rows)
fig, ax = plt.subplots(figsize=(7, 4.2))
ax.barh([n for n, _ in rows][::-1],
        [v["volume_24h_usd"] / total * 100 for _, v in rows][::-1], color="#9945ff")
for i, (n, v) in enumerate(rows[::-1]):
    ax.text(v["volume_24h_usd"] / total * 100 + 0.6, i,
            f"{v['volume_24h_usd']/total:.1%}  mcap24h {v['mcap_change_24h_pct']:+.2f}%",
            va="center", fontsize=10)
ax.set_xlabel("share of sampled 24h volume %")
ax.set_title("Sector rotation — AI / DePIN / Meme / RWA")
fig.tight_layout(); fig.savefig("screenshots/3-sector-rotation.png", dpi=130)
liq = s.get("liquidity_events", {}).get("by_dex", {})
if liq:
    dexes = list(liq)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = range(len(dexes))
    ax.bar([i - 0.2 for i in x], [liq[d]["add_usd"] for d in dexes],
           width=0.4, label="added", color="#14f195")
    ax.bar([i + 0.2 for i in x], [liq[d]["remove_usd"] for d in dexes],
           width=0.4, label="removed", color="#ff6b6b")
    for i, d in enumerate(dexes):
        ax.text(i - 0.2, liq[d]["add_usd"], f"${liq[d]['add_usd']:,.0f}",
                ha="center", va="bottom", fontsize=9)
        ax.text(i + 0.2, liq[d]["remove_usd"], f"${liq[d]['remove_usd']:,.0f}",
                ha="center", va="bottom", fontsize=9)
    ax.set_xticks(list(x), dexes); ax.set_ylabel("USD (events ≤ $2M)")
    ax.set_title("Liquidity removal autopsy — sampled young pools")
    ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig("screenshots/4-liquidity-removals.png", dpi=130)
print("wrote screenshots")
