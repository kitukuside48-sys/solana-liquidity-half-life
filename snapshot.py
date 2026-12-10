#!/usr/bin/env python3
"""Hourly snapshot collector for Solana Liquidity Half-Life Observatory.

Sampling design (documented honestly):
- CoinGecko onchain megafilter returns 20 pools/page. For each DEX x age
  cohort bucket we fetch up to PAGES pages sorted by reserve desc, i.e. a
  top-by-liquidity sample of each bucket, NOT a census. Counts are reported
  as "sampled pools meeting the alive threshold", never as total pools.
- Alive definition: reserve_in_usd >= 1000 AND h24 volume >= 100.
  (checks=no_honeypot returns empty on Solana, verified 2026-12-10, so we
  use reserve/volume thresholds instead.)
- Each run appends one JSON snapshot to data/snapshots.jsonl and rewrites
  data/latest.json. Re-running hourly builds the longitudinal series that
  turns cross-sectional age buckets into true cohort tracking over time.

Auth: COINGECKO_API_KEY env var (Analyst plan). In Muse dev environment
the registered connector surrogate is used when the env var is absent.
Never prints the key.
"""
import json, os, sys, time, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone

BASE = "https://pro-api.coingecko.com/api/v3"
DEXES = ["raydium", "orca", "meteora", "pumpswap"]
COHORTS = [("0-24h", 0, 24), ("1-7d", 24, 168), ("7-30d", 168, 720)]
PAGES = 3            # 3 pages x 20 = up to 60 sampled pools per bucket
ALIVE_RESERVE = 1000
ALIVE_VOLUME_H24 = 100
SECTORS = {
    "AI": "artificial-intelligence",
    "DePIN": "depin",
    "Meme": "meme-token",
    "RWA": "real-world-assets-rwa",
}  # solana-ecosystem excluded: it overlaps every sector and dwarfs the share

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        req.add_header("x-cg-pro-api-key", key)
        opener = urllib.request.build_opener()
    else:
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import add_surrogate_to_request
        add_surrogate_to_request(req, "custom.coingecko",
                                 allowed_hosts=["pro-api.coingecko.com"])
        opener = urllib.request.build_opener()
    with opener.open(req, timeout=30) as r:
        return json.loads(r.read())

def fetch_bucket(dex, hmin, hmax):
    pools = []
    for page in range(1, PAGES + 1):
        d = get("/onchain/pools/megafilter", {
            "networks": "solana", "dexes": dex,
            "pool_created_hour_min": hmin, "pool_created_hour_max": hmax,
            "reserve_in_usd_min": 100, "sort": "reserve_in_usd_desc",
            "page": page})
        rows = d.get("data", [])
        for p in rows:
            a = p["attributes"]
            pools.append({
                "address": a["address"], "name": a.get("name"),
                "dex": p["relationships"]["dex"]["data"]["id"],
                "created_at": a.get("pool_created_at"),
                "reserve_usd": float(a.get("reserve_in_usd") or 0),
                "volume_h24": float((a.get("volume_usd") or {}).get("h24") or 0),
                "fdv_usd": float(a.get("fdv_usd") or 0),
            })
        if len(rows) < 20:
            break
        time.sleep(0.4)
    return pools

def alive(p):
    return p["reserve_usd"] >= ALIVE_RESERVE and p["volume_h24"] >= ALIVE_VOLUME_H24

def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2 if n else 0

LIQ_DEXES = ["pumpswap", "meteora-damm-v2"]  # only DEXes liquidity_events tracks on Solana (others 400, verified 2026-12-10)
LIQ_POOLS_PER_DEX = 8

def collect_liquidity_events():
    """Removal-behaviour autopsy: add/remove liquidity events on sampled
    young PumpSwap / Meteora DAMM v2 pools via the Analyst-only
    /pools/{pool}/liquidity_events endpoint."""
    out = {"endpoint": "/onchain/networks/solana/pools/{pool}/liquidity_events",
           "supported_dexes": LIQ_DEXES,
           "note": "Other Solana DEXes return HTTP 400 'Liquidity events are "
                   "not tracked for this network or DEX' (verified 2026-12-10).",
           "by_dex": {}, "largest_removals": []}
    for dex in LIQ_DEXES:
        pools = fetch_bucket(dex, 0, 168)[:LIQ_POOLS_PER_DEX]
        agg = {"pools_checked": 0, "pools_with_events": 0, "add_events": 0,
               "remove_events": 0, "add_usd": 0.0, "remove_usd": 0.0,
               "excluded_implausible_events": 0}
        for p in pools:
            try:
                d = get(f"/onchain/networks/solana/pools/{p['address']}/liquidity_events", {})
            except Exception as e:
                print(f"liquidity_events {dex} {p['address'][:8]} failed: {e}")
                continue
            agg["pools_checked"] += 1
            evs = d.get("data", [])
            if evs:
                agg["pools_with_events"] += 1
            for e in evs:
                a = e["attributes"]
                usd = float(a.get("volume_in_usd") or 0)
                # Sanity filter: meme-token pricing can value one event at
                # tens of millions (observed $56M remove, 2026-12-10).
                # Events above $2M are counted separately, never summed.
                if usd > 2_000_000:
                    agg["excluded_implausible_events"] += 1
                    continue
                if a.get("kind") == "remove":
                    agg["remove_events"] += 1; agg["remove_usd"] += usd
                    out["largest_removals"].append({
                        "dex": dex, "pool": p["address"], "pool_name": p["name"],
                        "time": a.get("block_timestamp"), "usd": round(usd, 2),
                        "tx_hash": a.get("tx_hash")})
                elif a.get("kind") == "add":
                    agg["add_events"] += 1; agg["add_usd"] += usd
            time.sleep(0.4)
        agg["add_usd"] = round(agg["add_usd"], 2)
        agg["remove_usd"] = round(agg["remove_usd"], 2)
        agg["net_usd"] = round(agg["add_usd"] - agg["remove_usd"], 2)
        out["by_dex"][dex] = agg
        print(f"liquidity {dex}: {agg}")
    out["largest_removals"] = sorted(out["largest_removals"],
                                     key=lambda r: -r["usd"])[:8]
    return out

def collect():
    snap = {"taken_at": datetime.now(timezone.utc).isoformat(),
            "method": {"pages_per_bucket": PAGES, "sort": "reserve_in_usd_desc",
                       "alive_reserve_usd": ALIVE_RESERVE,
                       "alive_volume_h24_usd": ALIVE_VOLUME_H24,
                       "note": "top-by-liquidity sample per bucket, not a census"},
            "buckets": {}, "scatter": [], "sectors": {}}
    for dex in DEXES:
        snap["buckets"][dex] = {}
        for label, hmin, hmax in COHORTS:
            pools = fetch_bucket(dex, hmin, hmax)
            al = [p for p in pools if alive(p)]
            snap["buckets"][dex][label] = {
                "sampled": len(pools), "alive": len(al),
                "alive_rate": round(len(al) / len(pools), 4) if pools else None,
                "median_reserve_usd": round(median([p["reserve_usd"] for p in pools]), 2),
                "median_volume_h24": round(median([p["volume_h24"] for p in pools]), 2),
                "total_reserve_usd": round(sum(p["reserve_usd"] for p in pools), 2),
            }
            now = time.time()
            for p in pools:
                try:
                    age_h = (now - datetime.fromisoformat(
                        p["created_at"].replace("Z", "+00:00")).timestamp()) / 3600
                except Exception:
                    continue
                snap["scatter"].append({"dex": dex, "age_h": round(age_h, 1),
                                        "reserve_usd": p["reserve_usd"],
                                        "alive": alive(p), "name": p["name"]})
            print(f"{dex} {label}: sampled={len(pools)} alive={len(al)}")
    for name, cat in SECTORS.items():
        try:
            coins = get("/coins/megafilter",
                        {"vs_currency": "usd", "category": cat})
            vol = sum(c.get("total_volume") or 0 for c in coins)
            mcap = sum(c.get("market_cap") or 0 for c in coins)
            wchg = (sum((c.get("market_cap") or 0) *
                        (c.get("market_cap_change_percentage_24h") or 0)
                        for c in coins) / mcap) if mcap else 0
            snap["sectors"][name] = {"coins_sampled": len(coins),
                                     "volume_24h_usd": round(vol, 2),
                                     "market_cap_usd": round(mcap, 2),
                                     "mcap_change_24h_pct": round(wchg, 3)}
            print(f"sector {name}: vol={vol:,.0f}")
        except Exception as e:
            print(f"sector {name} failed: {e}")
        time.sleep(0.4)
    try:
        snap["liquidity_events"] = collect_liquidity_events()
    except Exception as e:
        print(f"liquidity_events failed: {e}")
        snap["liquidity_events"] = {"error": str(e)}
    return snap

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    snap = collect()
    with open("data/latest.json", "w") as f:
        json.dump(snap, f)
    with open("data/snapshots.jsonl", "a") as f:
        f.write(json.dumps(snap) + "\n")
    try:
        from server import report_md
        with open("report.md", "w") as f:
            f.write(report_md())
        print("regenerated report.md")
    except Exception as e:
        print(f"report.md regeneration failed: {e}")
    print("wrote data/latest.json, scatter points:", len(snap["scatter"]))
