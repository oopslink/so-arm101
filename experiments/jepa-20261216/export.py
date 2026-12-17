"""Select public measurements and dual-camera evidence from the 2026-12-16 archive."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "docs/assets/jepa-20261216"
TRIALS = ("221141", "222815", "223203", "223400", "223622")


def read(path):
    return json.loads(path.read_text())


def clip(folder, rows, first, last, filename):
    # One paired JPEG every six writes. Preserve observed intervals to 1/1000 s.
    with tempfile.TemporaryDirectory() as tmp:
        listing = Path(tmp) / "frames.ffconcat"
        with listing.open("w") as stream:
            for i in range(first, last + 1, 6):
                file = folder / f"{i:04}.jpg"
                shutil.copyfile(file, Path(tmp) / file.name)
                print(f"file {file.name}\noption framerate 1000", file=stream)
                if i < last:
                    print(f"duration {rows[i+6]['t']-rows[i]['t']:.6f}", file=stream)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(listing), "-an", "-fps_mode", "vfr", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "19", "-movflags", "+faststart",
                        str(ASSETS / filename)], check=True)


def export(runs):
    ASSETS.mkdir(exist_ok=True, parents=True)
    run = runs / "intact/run01"
    result = read(run / "result.json")
    audit = read(run / "audit.json")
    coverage = read(run / "coverage/report.json")
    data = dict(mode=result["mode"], steps=result["history"][-1]["step"],
                train_seconds=result["train_time_sec"], validation=result["val_metrics"],
                test_steps=audit["steps"], test_mae={k: v["mae"] for k,v in audit["scores"].items()},
                trials=[])
    data["pregrasp_pan"] = [
        dict(id=x["episode"], **{key: x["grasp_window"][key]["pan"] for key in ("recorded", "model")})
        for x in audit["episodes"]]
    for number, suffix in enumerate(TRIALS, 1):
        folder = runs / "lerobot_jepa" / ("trial-intact-20261216-" + suffix)
        report = read(folder / "report.json")
        rows = report["rows"]
        assert len(rows) == report["writes"]
        trial = {k: report.get(k) for k in ("writes", "time_limit_s", "max_steps", "control_elapsed_s")}
        trial.update(id=number, last_write_s=rows[-1]["t"], pairs=len(list(folder.glob("[0-9]*.jpg"))))
        data["trials"].append(trial)
        if number in (4, 5):
            first, last = ((1260, 1560) if number == 4 else (2580, 2760))
            clip(folder, rows, first, last, f"trial-{number}.mp4")
            trial["clip_s"] = [rows[i]["t"] for i in (first, last)]
            for i in ([1326, 1404, 1452] if number == 4 else [2664]):
                shutil.copyfile(folder / f"{i}.jpg", ASSETS / f"{number}-{i}.jpg")
    data["training"] = [{k: row[k] for k in ("id", "matched_g", "matched_x", "reopen")}
                        for row in coverage["episodes"] if row["group"] == "train"]
    data["samples"] = [dict(trial=TRIALS.index(x["run"][-6:])+1,
                            **{k: x[k] for k in ("frame", "time", "g", "x")})
                       for x in coverage["real"] if x["frame"] in (1326, 2664)]
    (HERE / "records/measurements.json").write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    export(parser.parse_args().runs)
