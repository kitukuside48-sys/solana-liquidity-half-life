import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from snapshot import alive, median
from server import report_md

def test_alive_threshold():
    assert alive({"reserve_usd": 1000, "volume_h24": 100})
    assert not alive({"reserve_usd": 999, "volume_h24": 5000})
    assert not alive({"reserve_usd": 5000, "volume_h24": 99})

def test_median():
    assert median([1, 2, 3]) == 2
    assert median([1, 2, 3, 4]) == 2.5
    assert median([]) == 0

def test_latest_snapshot_shape():
    p = os.path.join(os.path.dirname(__file__), "..", "data", "latest.json")
    if not os.path.exists(p):
        return
    s = json.load(open(p))
    assert set(s["buckets"]) == {"raydium", "orca", "meteora", "pumpswap"}
    for cohorts in s["buckets"].values():
        assert set(cohorts) == {"0-24h", "1-7d", "7-30d"}
        for b in cohorts.values():
            assert 0 <= b["alive"] <= b["sampled"] <= 60
    assert len(s["scatter"]) > 100
    assert "CoinGecko" in report_md()

if __name__ == "__main__":
    test_alive_threshold(); test_median(); test_latest_snapshot_shape()
    print("all tests passed")
