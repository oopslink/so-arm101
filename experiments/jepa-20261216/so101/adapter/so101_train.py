"""Train the repository's platonic_intact on the paired SO-101 recordings, offline."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from dataset import (
    SEEN_FAST_PREFIXES,
    SEEN_SLOW_PREFIXES,
    EpisodeRecord,
    SigLIPEmbedder,
)
from train import train_single_mode

ROOT = Path(__file__).resolve().parents[2]
DATA = Path.home() / "lerobot/datasets/qiaomuyu_search_dual_v1_80_fixed"
RUNS = ROOT / "runs/intact"
AXES = [
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
]


def text_features(task):
    cache = RUNS / "siglip.pt"
    if cache.exists():
        text = torch.load(cache, weights_only=True)
        if task not in text["text_emb_map"]:
            raise ValueError("different task in language cache")
        return text
    encoder = SigLIPEmbedder(str(RUNS / "weights/siglip"))
    keys = [p + task for p in ["", *SEEN_FAST_PREFIXES, *SEEN_SLOW_PREFIXES]]
    emb = encoder.encode_texts(keys)
    w, u = encoder.build_lexical_action_subspace()
    assert emb.shape == (len(keys), 768) and torch.isfinite(emb).all()
    text = {"text_emb_map": dict(zip(keys, emb, strict=True)), "w_lex": w, "u_act": u}
    torch.save(text, cache.with_suffix(".tmp"))
    cache.with_suffix(".tmp").replace(cache)
    return text


def corpus():
    meta = json.loads((DATA / "meta/info.json").read_text())
    assert meta["fps"] == 30 and meta["features"]["observation.state"]["names"] == [
        k + ".pos" for k in AXES
    ]
    (task,) = pd.read_parquet(DATA / "meta/tasks.parquet").index.tolist()
    splits = json.loads((ROOT / "so101/split.json").read_text())
    df = pd.read_parquet(DATA / "data").sort_values("index")
    ids = df.episode_index.to_numpy()
    assert (
        sorted(i for group in splits.values() for i in group)
        == list(range(80))
        == np.unique(ids).tolist()
    )
    frames = np.load(ROOT / "so101/frames.npy", mmap_mode="c")
    assert frames.shape == (len(df), 2, 128, 128, 3) and frames.dtype == np.uint8
    assert np.array_equal(df["index"], np.arange(len(df))) and np.all(np.diff(ids) >= 0)
    q = np.stack(df["observation.state"]).astype(np.float32)
    assert np.isfinite(q).all()
    mask = np.isin(ids, splits["train"])
    fit = q[mask]
    mean, sd = (
        fit.mean(0, dtype=np.float64).astype("f"),
        fit.std(0, dtype=np.float64).astype("f"),
    )
    delta = np.diff(q, axis=0, append=q[-1:])
    delta[np.r_[np.diff(ids) != 0, True]] = 0
    scale = np.max(abs(delta[mask]), axis=0)
    assert (scale > 0).all() and (sd > 0).all()
    pr = (q - mean) / sd

    def episode(i):
        a, b = np.searchsorted(ids, [i, i + 1])
        assert np.array_equal(df.frame_index.values[a:b], np.arange(b - a))
        views = frames[a:b].transpose(1, 0, 4, 2, 3)
        return EpisodeRecord(
            "so101",
            0,
            0,
            str(DATA),
            str(i),
            task,
            views[0],
            views[1],
            pr[a:b],
            delta[a:b] / scale,
        )

    text = text_features(task)
    adapter = {
        "axes": AXES,
        "fps": 30,
        "task": task,
        "text": text["text_emb_map"][task],
        "scale": torch.from_numpy(scale),
        "limits": torch.from_numpy(np.stack([fit.min(0), fit.max(0)])),
        "splits": splits,
        "action": "measured_delta_v1",
    }
    data = {
        **text,
        "proprio_dim": 6,
        "single_act_dim": 6,
        "proprio_mean": torch.from_numpy(mean),
        "proprio_std": torch.from_numpy(sd),
        **{
            key + "_episodes": [episode(i) for i in splits[key]]
            for key in ["train", "val"]
        },
    }
    return data, adapter


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--steps", type=int, default=2200)
    p.add_argument("--batch-size", type=int, default=128)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    data, metadata = corpus()
    print(metadata["task"], metadata["scale"], flush=True)
    torch.save(metadata, args.out / "adapter.pt")
    result = train_single_mode(
        "platonic_intact", data, args.out, steps=args.steps, batch_size=args.batch_size
    )
    (args.out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
