"""Synthetic end-to-end evaluation.

    python -m eval.run_eval --songs 30 --queries 3 --negatives 10 --seed 0

For each reference style (solo voice via YIN, melody + chord pad via salience) it builds a
catalogue, simulates noisy hums of songs IN the catalogue (positives) and of songs NOT in it
(negatives), runs the real pipeline and reports top-1 / top-3 / MRR, coarse-filter recall@k,
and how the rejection threshold trades missed songs against false accepts.

SYNTHETIC ONLY: it shows the maths works on idealised signals. It is not an accuracy
claim about real voices or real songs. A labelled set of real hums is still required.
"""
import argparse
import json
import os
import time
from dataclasses import replace

import numpy as np

from mm2.config import Config
from mm2.pipeline import Matcher, analyse_query, analyse_reference
from mm2.store import SongStore
from mm2.synth import make_song, render_reference, simulate_hum


def build_catalog(songs, cfg, method, accompaniment):
    store = SongStore(":memory:")
    for s in songs:
        audio = render_reference(s, cfg.sr, accompaniment=accompaniment)
        store.add_song(s.id, s.title, "Synthetic", "", analyse_reference(audio, cfg, method))
    return store


def run_style(name, songs, negatives, cfg, method, accompaniment, n_queries, seed):
    t0 = time.time()
    store = build_catalog(songs, cfg, method, accompaniment)
    t_ref = time.time() - t0
    matcher = Matcher(store, cfg, use_coarse=False)
    matcher.refresh(force=True)
    ids = [s["id"] for s in matcher._songs]
    rng = np.random.default_rng(seed + 1000)

    pos, neg = [], []
    t_q = []
    for s in songs:
        for _ in range(n_queries):
            hum, _info = simulate_hum(rng, s, cfg.sr)
            t1 = time.time()
            qa = analyse_query(hum, cfg)
            out = matcher.match(qa.pitch, top_n=cfg.rerank_k)
            t_q.append(time.time() - t1)
            ranked = [h.id for h in out.hits]
            # a song outside the stage-2 shortlist counts as "not found" (rank beyond the catalogue)
            rank = ranked.index(s.id) + 1 if s.id in ranked else len(ids) + 1
            true_cost = next((h.cost for h in out.hits if h.id == s.id), np.inf)
            s1_rank = out.stage1_ids.index(s.id) + 1 if s.id in out.stage1_ids else len(ids) + 1
            pos.append({"rank": rank, "true_cost": float(true_cost),
                        "top_cost": out.hits[0].cost if out.hits else np.inf,
                        "stage1_rank": s1_rank})
    for s in negatives:
        for _ in range(n_queries):
            hum, _ = simulate_hum(rng, s, cfg.sr)
            out = matcher.match(analyse_query(hum, cfg).pitch, top_n=2)
            neg.append({"top_cost": out.hits[0].cost if out.hits else np.inf})

    ranks = np.array([p["rank"] for p in pos])
    s1 = np.array([p["stage1_rank"] for p in pos])
    finite = [p["true_cost"] for p in pos if np.isfinite(p["true_cost"])]
    res = {
        "style": name, "catalog_size": len(songs), "positive_queries": len(pos),
        "negative_queries": len(neg),
        "top1": float((ranks == 1).mean()), "top3": float((ranks <= 3).mean()),
        "mrr": float((1.0 / ranks).mean()),
        "stage1_top1": float((s1 == 1).mean()),
        "stage1_recall": {k: float((s1 <= k).mean()) for k in (5, cfg.rerank_k, 20)},
        "median_true_cost": float(np.median(finite)) if finite else None,
        "median_negative_top_cost": float(np.median([n["top_cost"] for n in neg])) if neg else None,
        "ref_build_s": round(t_ref, 1), "median_query_s": round(float(np.median(t_q)), 3),
        "thresholds": [],
    }
    for thr in (0.4, 0.6, 0.8, 1.0, 1.2, 1.4):
        ok = np.mean([(p["rank"] == 1) and (p["top_cost"] <= thr) for p in pos])
        wrong = np.mean([(p["rank"] != 1) and (p["top_cost"] <= thr) for p in pos])
        fa = np.mean([n["top_cost"] <= thr for n in neg]) if neg else float("nan")
        res["thresholds"].append({"max_cost": thr, "correct_accepted": float(ok),
                                  "wrong_accepted": float(wrong), "negative_false_accept": float(fa)})
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--songs", type=int, default=30)
    ap.add_argument("--negatives", type=int, default=10)
    ap.add_argument("--queries", type=int, default=3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="eval/results")
    args = ap.parse_args(argv)

    cfg = Config()
    rng = np.random.default_rng(args.seed)
    songs = [make_song(rng, i) for i in range(args.songs)]
    negatives = [make_song(rng, 1000 + i) for i in range(args.negatives)]

    results = [
        run_style("solo voice reference (YIN)", songs, negatives, cfg, "yin", False, args.queries, args.seed),
        run_style("melody + chord pad reference (salience)", songs, negatives, cfg, "salience", True,
                  args.queries, args.seed),
    ]
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "synthetic_results.json"), "w") as fh:
        json.dump({"config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.__dict__.items()},
                   "args": vars(args), "results": results}, fh, indent=2)

    lines = ["# Synthetic evaluation (NOT real humming)", "",
             f"{args.songs} catalogue songs, {args.queries} simulated hums per song, "
             f"{args.negatives} out-of-catalogue songs as negatives, seed {args.seed}.", ""]
    for r in results:
        lines += [f"## {r['style']}", "",
                  f"- top-1 {r['top1']:.1%}, top-3 {r['top3']:.1%}, MRR {r['mrr']:.3f} "
                  f"({r['positive_queries']} queries)",
                  f"- stage 1 alone (interval DTW): top-1 {r['stage1_top1']:.1%}; true song inside its "
                  f"top-5 / top-{cfg.rerank_k} / top-20: {r['stage1_recall'][5]:.1%} / "
                  f"{r['stage1_recall'][cfg.rerank_k]:.1%} / {r['stage1_recall'][20]:.1%}",
                  f"- median DTW cost: true song {r['median_true_cost']:.2f}, "
                  f"best song for out-of-catalogue hums {r['median_negative_top_cost']:.2f}",
                  f"- catalogue build {r['ref_build_s']} s, median query {r['median_query_s']} s", "",
                  "| max_cost | correct & accepted | wrong & accepted | out-of-catalogue falsely accepted |",
                  "|---|---|---|---|"]
        lines += [f"| {t['max_cost']} | {t['correct_accepted']:.1%} | {t['wrong_accepted']:.1%} | "
                  f"{t['negative_false_accept']:.1%} |" for t in r["thresholds"]]
        lines.append("")
    text = "\n".join(lines)
    with open(os.path.join(args.out, "synthetic_results.md"), "w") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
