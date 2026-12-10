#!/usr/bin/env python3
"""Zero-dependency server: static frontend + cached snapshot API.

Frontend loads data/latest.json from cache (zero-latency, no API calls on
page view). Run snapshot.py hourly (cron) to refresh. /api/report.md
generates the weekly Markdown report from the snapshot history.
"""
import json, os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

def load_history():
    rows = []
    if os.path.exists("data/snapshots.jsonl"):
        with open("data/snapshots.jsonl") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows

def report_md():
    hist = load_history()
    if not hist:
        return "# Solana Liquidity Half-Life — Weekly Report\n\nNo snapshots yet. Run `python3 snapshot.py`.\n"
    s = hist[-1]
    lines = ["# Solana Liquidity Half-Life — Weekly Report",
             f"\nSnapshot: {s['taken_at']} · snapshots collected: {len(hist)}",
             "\n## Alive rate by DEX x age cohort (sampled, top-by-liquidity)",
             "\n| DEX | 0-24h | 1-7d | 7-30d |", "|---|---|---|---|"]
    for dex, cohorts in s["buckets"].items():
        cells = []
        for label in ("0-24h", "1-7d", "7-30d"):
            b = cohorts[label]
            cells.append(f"{b['alive']}/{b['sampled']}"
                         + (f" ({b['alive_rate']:.0%})" if b["alive_rate"] is not None else ""))
        lines.append(f"| {dex} | " + " | ".join(cells) + " |")
    lines += ["\n## Sector rotation (24h volume share of sampled top coins)", ""]
    total = sum(v["volume_24h_usd"] for v in s["sectors"].values()) or 1
    for name, v in sorted(s["sectors"].items(),
                          key=lambda kv: -kv[1]["volume_24h_usd"]):
        lines.append(f"- **{name}**: {v['volume_24h_usd']/total:.1%} of sampled volume, "
                     f"mcap 24h {v['mcap_change_24h_pct']:+.2f}%")
    if len(hist) > 1:
        first = hist[0]
        lines += ["\n## Change since first snapshot", ""]
        for dex in s["buckets"]:
            for label in ("0-24h", "1-7d", "7-30d"):
                a, b = first["buckets"][dex][label], s["buckets"][dex][label]
                if a["alive_rate"] is not None and b["alive_rate"] is not None:
                    lines.append(f"- {dex} {label}: alive rate "
                                 f"{a['alive_rate']:.0%} → {b['alive_rate']:.0%}")
    lines += ["\n---",
              "Method: CoinGecko onchain megafilter, top-by-liquidity sample "
              "(3 pages x 20 per bucket), alive = reserve ≥ $1,000 and 24h "
              "volume ≥ $100. Cross-sectional age buckets carry survivorship "
              "bias: older buckets only contain pools that still exist. "
              "Hourly snapshots accumulate into true longitudinal cohort tracking.",
              "\nData by CoinGecko API · Not financial advice."]
    return "\n".join(lines) + "\n"

class H(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/report.md":
            body = report_md().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/":
            self.path = "/public/index.html"
        elif self.path.startswith("/data/"):
            pass
        else:
            self.path = "/public" + self.path
        return super().do_GET()
    def log_message(self, *a):
        pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8787"))
    print(f"http://localhost:{port}")
    ThreadingHTTPServer(("", port), H).serve_forever()
