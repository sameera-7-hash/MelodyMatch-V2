"""Evaluation on REAL labelled hums.

    python -m eval.run_real_eval --db data/melody.db --hums-dir data/hums

Reads data/hums/labels.csv (written by scripts/record_hums.py) and the SQLite catalogue, runs
the production pipeline (analyse_query + Matcher, current Config) on every hum and writes
eval/results/real_results.{md,json}.

Positives = hums whose song_id is in the catalogue: top-1, top-3, MRR, stage-1 accuracy, and a
max_cost sweep (correct accepted / wrong accepted).
Negatives = hums labelled out-of-catalogue whose id is not in the DB: how often each max_cost
would falsely accept them.

If there are no labelled hums it says so and exits with code 2. It never substitutes synthetic
data. Synthetic results come only from eval/run_eval.py and are labelled as such.
"""
import argparse
import csv
import datetime as _dt
import json
import math
import os
import sys
import time

import numpy as np

from mm2.config import Config
from mm2.dsp.io import AudioDecodeError, load_audio_file
from mm2.pipeline import Matcher, analyse_query
from mm2.store import SongStore

EXIT_NO_DATA = 2
DEFAULT_SWEEP = (0.4, 0.6, 0.8, 1.0, 1.2, 1.4)
UNMEASURED = "Real-hum accuracy remains UNMEASURED. No synthetic data was used as a substitute."


class NoData(Exception):
    pass


def wilson(k: int, n: int, z: float = 1.96):
    """95% Wilson score interval for k successes out of n."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def read_labels(hums_dir: str):
    path = os.path.join(hums_dir, "labels.csv")
    if not os.path.isdir(hums_dir):
        raise NoData(f"hums folder {hums_dir} does not exist")
    if not os.path.exists(path):
        raise NoData(f"{path} not found")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("file") and r.get("song_id")]
    if not rows:
        raise NoData(f"{path} has no labelled hums")
    return rows


def summarise(pos, neg, sweep, max_cost, catalog_size, rerank_k):
    """Metrics from per-query rows.

    pos rows need: rank, stage1_rank, top_cost, status.  neg rows need: top_cost, status.
    rank is catalog_size + 1 when the true song was not returned (outside the stage-2 shortlist
    or no candidates at all), as in eval/run_eval.py.
    """
    out = {"positives": {"n": len(pos)}, "negatives": {"n": len(neg)}, "sweep": []}
    if pos:
        r = np.array([p["rank"] for p in pos])
        s1 = np.array([p["stage1_rank"] for p in pos])
        k1 = int((r == 1).sum())
        out["positives"].update({
            "top1": k1 / len(pos), "top1_ci95": wilson(k1, len(pos)),
            "top3": float((r <= 3).mean()), "mrr": float((1.0 / r).mean()),
            "stage1_top1": float((s1 == 1).mean()),
            f"stage1_recall_at_{rerank_k}": float((s1 <= rerank_k).mean()),
            "not_returned": int((r > catalog_size).sum()),
            "status_at_current_config": _counts(p["status"] for p in pos),
        })
    if neg:
        costs = [n["top_cost"] for n in neg]
        finite = [c for c in costs if np.isfinite(c)]
        out["negatives"].update({
            "median_top_cost": float(np.median(finite)) if finite else None,
            "status_at_current_config": _counts(n["status"] for n in neg),
        })
    for thr in sorted(set(sweep) | {max_cost}):
        row = {"max_cost": thr, "is_current": thr == max_cost}
        if pos:
            row["correct_accepted"] = float(np.mean([p["rank"] == 1 and p["top_cost"] <= thr for p in pos]))
            row["wrong_accepted"] = float(np.mean([p["rank"] != 1 and p["top_cost"] <= thr for p in pos]))
        if neg:
            row["negative_false_accept"] = float(np.mean([n["top_cost"] <= thr for n in neg]))
        out["sweep"].append(row)
    return out


def _counts(values):
    c = {}
    for v in values:
        c[v] = c.get(v, 0) + 1
    return c


def _status(outcome) -> str:
    """Same mapping as the API's `status` field."""
    if not outcome.accepted:
        return "no_match"
    return "ambiguous" if outcome.ambiguous else "success"


def evaluate(hums_dir: str, db_path: str, cfg: Config):
    rows = read_labels(hums_dir)
    if not os.path.exists(db_path):
        raise NoData(f"catalogue DB {db_path} not found")
    store = SongStore(db_path)
    if store.count() == 0:
        store.close()
        raise NoData(f"catalogue DB {db_path} is empty")
    matcher = Matcher(store, cfg, use_coarse=False)
    matcher.refresh(force=True)
    in_db = {s["id"] for s in matcher._songs}
    n_cat = len(in_db)

    pos, neg, skipped = [], [], []
    for lab in rows:
        sid, fname = lab["song_id"], lab["file"]
        declared = (lab.get("in_catalog") or "yes").strip().lower() in ("yes", "1", "true")
        if sid not in in_db and declared:
            skipped.append({"file": fname, "why": f"labelled in-catalogue but {sid!r} is not in the DB"})
            continue
        path = os.path.join(hums_dir, fname)
        try:
            audio = load_audio_file(path, cfg.sr)
        except (AudioDecodeError, OSError) as exc:
            skipped.append({"file": fname, "why": f"cannot load: {exc}"})
            continue
        t0 = time.perf_counter()
        qa = analyse_query(audio, cfg)
        out = matcher.match(qa.pitch, top_n=cfg.rerank_k)
        dt = time.perf_counter() - t0
        ranked = [h.id for h in out.hits]
        rec = {"file": fname, "song_id": sid, "singer": lab.get("singer", ""),
               "duration_s": round(qa.duration_s, 2), "voiced_steps": int(len(qa.pitch)),
               "reason": out.reason, "status": _status(out),
               "top_id": ranked[0] if ranked else None,
               "top_cost": float(out.hits[0].cost) if out.hits else float("inf"),
               "margin": float(out.margin) if out.hits else None,
               "query_s": round(dt, 3)}
        if sid in in_db:
            rec["rank"] = ranked.index(sid) + 1 if sid in ranked else n_cat + 1
            rec["stage1_rank"] = out.stage1_ids.index(sid) + 1 if sid in out.stage1_ids else n_cat + 1
            rec["true_cost"] = next((float(h.cost) for h in out.hits if h.id == sid), float("inf"))
            if not declared:
                rec["note"] = "labelled out-of-catalogue but now in the DB; counted as positive"
            pos.append(rec)
        else:
            neg.append(rec)
    store.close()
    if not pos and not neg:
        raise NoData("no labelled hum could be evaluated (see skipped list)", skipped)
    return pos, neg, skipped, n_cat


def _fmt(x, pct=True):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "-"
    return f"{x:.1%}" if pct else f"{x:.2f}"


def render_md(res) -> str:
    m, P, N = res["meta"], res["metrics"]["positives"], res["metrics"]["negatives"]
    L = ["# Real-hum evaluation", "",
         f"Run {m['run_utc']} on catalogue `{m['db']}` ({m['catalog_size']} songs), hums from "
         f"`{m['hums_dir']}`. Current config: max_cost {m['max_cost']}, rerank_k {m['rerank_k']}.", ""]
    if m["n_positive"] < 50:
        L += [f"**Small sample ({m['n_positive']} in-catalogue hums).** Read the 95% interval, "
              f"not the point estimate.", ""]
    L += ["## In-catalogue hums", ""]
    if P["n"]:
        lo, hi = P["top1_ci95"]
        recall = P["stage1_recall_at_%d" % m["rerank_k"]]
        L += [f"- {P['n']} hums: top-1 {_fmt(P['top1'])} (95% CI {_fmt(lo)}-{_fmt(hi)}), "
              f"top-3 {_fmt(P['top3'])}, MRR {P['mrr']:.3f}",
              f"- stage 1 alone: top-1 {_fmt(P['stage1_top1'])}; true song in stage-1 top-{m['rerank_k']}: "
              f"{_fmt(recall)}",
              f"- true song not returned at all: {P['not_returned']}",
              f"- API status at current config: {P['status_at_current_config']}", ""]
    else:
        L += ["None.", ""]
    L += ["## Out-of-catalogue hums", ""]
    if N["n"]:
        L += [f"- {N['n']} hums; median best-match cost {_fmt(N['median_top_cost'], False)}",
              f"- API status at current config: {N['status_at_current_config']}", ""]
    else:
        L += ["None recorded, so the false-accept rate on real hums is UNMEASURED.", ""]
    L += ["## max_cost sweep", "",
          "| max_cost | correct & accepted | wrong & accepted | out-of-catalogue falsely accepted |",
          "|---|---|---|---|"]
    for t in res["metrics"]["sweep"]:
        cur = " (current)" if t["is_current"] else ""
        L.append(f"| {t['max_cost']}{cur} | {_fmt(t.get('correct_accepted'))} | "
                 f"{_fmt(t.get('wrong_accepted'))} | {_fmt(t.get('negative_false_accept'))} |")
    L += ["", f"Query time (analysis + match): median {m['median_query_s']} s, p95 {m['p95_query_s']} s.", ""]
    if res["skipped"]:
        L += ["## Skipped", ""] + [f"- `{s['file']}`: {s['why']}" for s in res["skipped"]] + [""]
    L += ["## Per hum", "", "| file | song | rank | stage-1 rank | top match | top cost | status |",
          "|---|---|---|---|---|---|---|"]
    for q in res["queries"]["positives"] + res["queries"]["negatives"]:
        L.append(f"| {q['file']} | {q['song_id']} | {q.get('rank', 'n/a (OOC)')} | "
                 f"{q.get('stage1_rank', '-')} | {q['top_id'] or '-'} | {_fmt(q['top_cost'], False)} | "
                 f"{q['status']} ({q['reason']}) |")
    return "\n".join(L) + "\n"


def _json_safe(o):
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    return o


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("MM2_DB", "data/melody.db"))
    ap.add_argument("--hums-dir", default="data/hums")
    ap.add_argument("--out", default="eval/results")
    ap.add_argument("--sweep", type=float, nargs="+", default=list(DEFAULT_SWEEP))
    args = ap.parse_args(argv)
    cfg = Config()

    try:
        pos, neg, skipped, n_cat = evaluate(args.hums_dir, args.db, cfg)
    except NoData as exc:
        print(f"NO REAL HUMS TO EVALUATE: {exc.args[0]}", file=sys.stderr)
        for s in (exc.args[1] if len(exc.args) > 1 else []):
            print(f"  skipped {s['file']}: {s['why']}", file=sys.stderr)
        print("Add labelled hums with `python -m scripts.record_hums --song-id <id> --import <file>`.",
              file=sys.stderr)
        print(UNMEASURED, file=sys.stderr)
        return EXIT_NO_DATA

    qs = [q["query_s"] for q in pos + neg]
    res = {
        "meta": {"run_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "db": args.db, "hums_dir": args.hums_dir, "catalog_size": n_cat,
                 "n_positive": len(pos), "n_negative": len(neg), "max_cost": cfg.max_cost,
                 "rerank_k": cfg.rerank_k, "median_query_s": round(float(np.median(qs)), 3),
                 "p95_query_s": round(float(np.percentile(qs, 95)), 3), "data": "REAL hums"},
        "config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.__dict__.items()},
        "metrics": summarise(pos, neg, args.sweep, cfg.max_cost, n_cat, cfg.rerank_k),
        "skipped": skipped,
        "queries": {"positives": pos, "negatives": neg},
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "real_results.json"), "w", encoding="utf-8") as fh:
        json.dump(_json_safe(res), fh, indent=2)
    text = render_md(res)
    with open(os.path.join(args.out, "real_results.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
