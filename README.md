# Solana Liquidity Half-Life Observatory

How long does new Solana DEX liquidity actually live? This research-media
dashboard snapshots CoinGecko onchain pool data every hour, buckets pools by
DEX (Raydium / Orca / Meteora / PumpSwap) and age cohort (0–24h, 1–7d,
7–30d), and measures what share still holds real liquidity — plus pool-age
vs liquidity decay and sector rotation (AI / DePIN / Meme / RWA).

Built for the CoinGecko × Superteam **Long Tail** hackathon, **Analytics,
Data & Media** track. It is a standalone project: macro cohort research and
shareable insight cards, not a single-token report.

![Alive rate by DEX and age cohort](screenshots/1-alive-rate.png)
![Pool age vs liquidity decay](screenshots/2-decay-scatter.png)
![Sector rotation](screenshots/3-sector-rotation.png)
![Liquidity removal autopsy](screenshots/4-liquidity-removals.png)

## Run it

Zero dependencies for the app itself (Python 3.10+ standard library).
matplotlib is only needed to regenerate README screenshots.

```bash
cp .env.example .env        # put your CoinGecko Analyst key in .env
export $(cat .env | xargs)  # or set COINGECKO_API_KEY in your shell
python3 snapshot.py         # collect one snapshot (~50s, ~40 API calls)
python3 server.py           # http://localhost:8787
```

Hourly collection (turns cross-sections into longitudinal cohort tracking):

```cron
0 * * * * cd /path/to/superteam-analytics && COINGECKO_API_KEY=... python3 snapshot.py
```

Tests: `python3 test/test_snapshot.py`

## What you get

- **Alive-rate funnel** — share of sampled pools per DEX × age cohort with
  reserve ≥ $1,000 and 24h volume ≥ $100.
- **Decay scatter** — every sampled pool, age vs reserve (log/log).
- **Sector rotation** — 24h volume share and mcap-weighted 24h change for
  AI / DePIN / Meme / RWA sampled top coins.
- **Share cards** — one-click 1200×675 PNG export per chart with the
  headline finding and CoinGecko attribution baked in.
- **Liquidity removal autopsy** — add/remove liquidity events on sampled
  young PumpSwap and Meteora DAMM v2 pools (the only Solana DEXes the
  Analyst-only `liquidity_events` endpoint tracks; others return HTTP 400,
  verified 2026-12-10), with largest removals named. Events valued above
  $2M are excluded as implausible meme-token pricing and counted separately
  (a $56M single remove was observed live).
- **Weekly report** — auto-generated Markdown at `/api/report.md`, including
  change since the first snapshot.

First live snapshot (2026-12-10): PumpSwap newborn pools sampled 100% alive
but only 27% at 1–7d; Orca 1–7d pools sampled just 3% alive; Meteora's
7–30d survivors sampled 77% alive. Sector volume share: AI 33.5%,
RWA 29.5%, Meme 28.4%, DePIN 8.6%.

## Method, sampling, and survivorship bias (read this)

- CoinGecko onchain megafilter returns **20 pools per page**. Per DEX × age
  bucket we fetch the **top 3 pages by reserve** (≤60 pools/bucket,
  12 buckets, ~680 pools/snapshot). This is a top-by-liquidity **sample,
  not a census**; alive rates are upper bounds, and we label them "sampled"
  everywhere.
- Age buckets are **cross-sectional**: a 7–30d bucket only contains pools
  that still exist, so it cannot by itself prove a cohort's survival rate —
  that is survivorship bias, and the UI says so. The hourly collector is
  the fix: accumulated snapshots become **longitudinal** cohort tracking,
  and the weekly report diffs against the first snapshot.
- Alive = reserve ≥ $1,000 **and** 24h volume ≥ $100. We verified
  2026-12-10 that `checks=no_honeypot` returns empty on Solana, so we use
  reserve/volume thresholds instead of that check.
- Sector shares use the top-20 sampled coins per CoinGecko category
  (`/coins/megafilter`); categories overlap, so shares are indicative.
  `solana-ecosystem` is excluded because it overlaps every sector.

## How CoinGecko API is used

Analyst-plan endpoints, all verified live 2026-12-10:

- `GET /onchain/pools/megafilter?networks=solana&dexes=…&pool_created_hour_min/max=…&reserve_in_usd_min=100&sort=reserve_in_usd_desc&page=…`
  — the cohort engine: DEX × age-bucket pool sampling with reserve, volume,
  creation time, FDV.
- `GET /coins/megafilter?vs_currency=usd&category=…` — sector rotation
  (AI / DePIN / Meme / RWA volume share and mcap change).
- Pool OHLCV (`/onchain/networks/solana/pools/{pool}/ohlcv/minute`) verified
  for decay-curve drill-downs.
- `GET /onchain/networks/solana/pools/{pool}/liquidity_events` — Analyst-only
  add/remove liquidity events with USD amounts and tx hashes. Verified live
  2026-12-10 on PumpSwap and Meteora DAMM v2 pools; Raydium/Orca/Meteora
  (non-DAMM-v2) return HTTP 400 "Liquidity events are not tracked for this
  network or DEX".
- `GET /onchain/networks/solana/new_pools` verified live 2026-12-10
  (20 newest pools/page with creation time, reserve, volume) as the
  longitudinal cohort seed source.

Data is cached to `data/latest.json` + `data/snapshots.jsonl`; page views
make zero API calls. Attribution "Data by CoinGecko API" appears in the
footer, share cards, and weekly report.

## How Solana is used

The entire dataset is Solana onchain DEX structure: Raydium, Orca, Meteora
and PumpSwap pools, their reserves, volumes and ages, read through
CoinGecko's Solana network (`networks=solana`) onchain data. The product
answers a Solana-native question — which venues' new liquidity survives —
that only exists because of Solana's launchpad/DEX fragmentation.

## Layout

- `snapshot.py` — hourly collector (sampling design in its docstring)
- `server.py` — zero-dependency server + `/api/report.md`
- `public/index.html` — dashboard (canvas charts, no CDN, share-card export)
- `data/` — `latest.json` cache + `snapshots.jsonl` history
- `make_screenshots.py` — README screenshots from the latest snapshot
- `test/test_snapshot.py` — threshold/median/snapshot-shape tests

Data by CoinGecko API · Not financial advice.
