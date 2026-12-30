#!/usr/bin/env python3
"""Daily active users (UTC) and top purchaser from a JSONL events dump.

Usage: python3 analyze_events.py [events.jsonl] [--exclude USER ...]
"""
import argparse
import json
import sys
from collections import Counter, defaultdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default="events.jsonl")
    ap.add_argument("--exclude", nargs="*", default=[], help="user ids to ignore (e.g. bots)")
    args = ap.parse_args()

    active = defaultdict(set)
    purchases = Counter()
    spend = Counter()
    skipped = 0
    with open(args.path) as f:
        for line in f:
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                day, user = e["ts"][:10], e["user"]
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
            if user in args.exclude:
                continue
            active[day].add(user)
            if e.get("event") == "purchase":
                purchases[user] += 1
                spend[user] += e.get("amount") or 0

    print("Daily active users (UTC, any event counts):")
    for day in sorted(active):
        print(f"  {day}  {len(active[day])}")

    if purchases:
        top = max(purchases.values())
        print(f"\nMost purchases ({top}):")
        for u in sorted(u for u, n in purchases.items() if n == top):
            print(f"  {u}  spend={spend[u]:.2f}")
        print("Runners-up:", ", ".join(f"{u}={n}" for u, n in purchases.most_common(6)[1:]))
    if skipped:
        print(f"\nSkipped {skipped} malformed lines", file=sys.stderr)


if __name__ == "__main__":
    main()
