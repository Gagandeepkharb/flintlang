"""rouge-flint vs rouge-score on real summarization test sets. Scores must be identical (==, same types).

  python bench/bench.py [cnn|arxiv|all]     data is downloaded once into bench/data/ (not committed)

cnn:   CNN/DailyMail 3.0.0 test set, all 11,490 articles: reference = the highlights, prediction = the
       lead-3 baseline (the article's first three sentences, one per line, as rougeLsum expects).
arxiv: arXiv summarization test set, first 2,000 papers: reference = the abstract, prediction = the
       article's leading sentences up to 200 words (long summaries, where the LCS tables dominate).
Each timing is one fresh scorer over the whole set, as an evaluation script runs it.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

from rouge_score import rouge_scorer

import rouge_flint

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
ROWS = "https://datasets-server.huggingface.co/rows?dataset={}&config={}&split=test&offset={}&length=100"
SETS = {
    "cnn": ("abisee/cnn_dailymail", "3.0.0", 11490),
    "arxiv": ("ccdv/arxiv-summarization", "section", 2000),
}
CASES = [
    ("rouge1/2/L/Lsum (HF evaluate default)", ["rouge1", "rouge2", "rougeL", "rougeLsum"], False),
    ("rouge1/2/L/Lsum, use_stemmer=True", ["rouge1", "rouge2", "rougeL", "rougeLsum"], True),
    ("rougeL", ["rougeL"], False),
    ("rougeLsum, use_stemmer=True", ["rougeLsum"], True),
    ("rouge1/2", ["rouge1", "rouge2"], False),
]
SENT_END = re.compile(r"(?<=[.!?])\s+")


def lead3(article):
    return "\n".join(SENT_END.split(article.strip())[:3])


def lead_words(article, words=200):
    out, n = [], 0
    for line in article.split("\n"):
        if n >= words:
            break
        if line.strip():
            out.append(line.strip())
            n += len(line.split())
    return "\n".join(out)


def fetch(url):
    for attempt in range(8):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return [x["row"] for x in json.load(r)["rows"]]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 7:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 2 ** attempt))


def load(name):
    """[(reference, prediction)] for a test set, downloaded once."""
    path = os.path.join(DATA, name + ".json")
    if not os.path.exists(path):
        os.makedirs(DATA, exist_ok=True)
        dataset, config, total = SETS[name]
        pairs = []
        for offset in range(0, total, 100):
            rows = fetch(ROWS.format(dataset, config, offset, min(100, total - offset)))
            if name == "cnn":
                pairs += [(x["highlights"], lead3(x["article"])) for x in rows]
            else:
                pairs += [(x["abstract"], lead_words(x["article"])) for x in rows]
        with open(path + ".tmp", "w") as f:
            json.dump(pairs, f)
        os.replace(path + ".tmp", path)
    with open(path) as f:
        return json.load(f)


def exact(results):
    return [[(k, [(type(x), x) for x in v]) for k, v in r.items()] for r in results]


def run(scorer, pairs):
    t = time.perf_counter()
    out = [scorer.score(ref, pred) for ref, pred in pairs]
    return out, time.perf_counter() - t


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "cnn"
    rouge_flint.RougeScorer(["rouge1", "rouge2", "rougeL", "rougeLsum"]).score("a b\nc", "a\nc b")  # compile once
    rouge_flint.RougeScorer(["rougeLsum"]).score("a b\nc", "a\nc b")
    rouge_flint.RougeScorer(["rougeL"]).score("a b c", "a c b")
    for name in SETS if which == "all" else [which]:
        pairs = load(name)
        words = sum(len(r.split()) + len(p.split()) for r, p in pairs) / (2 * len(pairs))
        sys.stdout.write(f"\n{name}: {len(pairs):,} pairs, {words:.0f} words per summary on average\n")
        sys.stdout.write(f"{'rouge types':40} {'rouge-score':>11} {'rouge-flint':>11} {'speedup':>8}  identical\n")
        for label, types, stem in CASES:
            ref, t_ref = run(rouge_scorer.RougeScorer(types, use_stemmer=stem), pairs)
            got, t_fl = run(rouge_flint.RougeScorer(types, use_stemmer=stem), pairs)
            sys.stdout.write(f"{label:40} {t_ref:10.2f}s {t_fl:10.3f}s {t_ref / t_fl:7.1f}x  {exact(got) == exact(ref)}\n")


if __name__ == "__main__":
    main()
