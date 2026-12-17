"""Recompute the claims derived from the published summary. Standard library only."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
data = json.loads((root / "records/measurements.json").read_text())
split = json.loads((root / "so101/split.json").read_text())
assert sorted(split["train"] + split["val"] + split["test"]) == list(range(80))
assert [len(split[k]) for k in ("train", "val", "test")] == [64, 8, 8]
assert sorted(split["train"]) == sorted(x["id"] for x in data["training"])
assert split["test"] == [x["id"] for x in data["pregrasp_pan"]]
wrong = [p["id"] for p in data["pregrasp_pan"] if p["model"] * p["recorded"] < 0]
assert wrong == [36, 65]
mae = data["test_mae"]
increase = mae["model"] / mae["teacher"] - 1
assert data["test_steps"] == 4604 and round(increase * 100) == 58
print("test steps", data["test_steps"], "MAE increase", f"{increase:.2%}", "opposite pan", wrong)
matched = [r["matched_x"] for r in data["training"]
           if r["matched_x"] is not None and 9.8 <= r["matched_g"] <= 10.8]
assert (len(matched), min(matched), max(matched)) == (34, 62, 70)
assert [r["id"] for r in data["training"] if r["reopen"]] == [15]
a, b = data["samples"]
assert round(a["g"], 2) == round(b["g"], 2) == 10.34
assert (a["x"], b["x"]) == (67, 49.5)
print("matched", len(matched), "range", min(matched), max(matched), "gap", a["x"] - b["x"])
assert [r["writes"] for r in data["trials"]] == [29, 240, 567, 1719, 4213]
assets = root.parents[1] / "docs/assets/jepa-20261216"
for r in data["trials"]:
    assert r["pairs"] == (r["writes"] + 5) // 6
    if "clip_s" in r:
        assert (assets / f"trial-{r['id']}.mp4").stat().st_size > 0
    print("trial", r["id"], "writes", r["writes"], "pairs", r["pairs"])
