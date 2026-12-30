#!/usr/bin/env python3
"""Backtest a 20/50-day SMA crossover vs buy & hold.

Usage: python3 backtest.py [prices.csv] [--cash 10000] [--fast 20] [--slow 50]

Rules: long-only, all-in when fast SMA > slow SMA, otherwise cash (0% interest).
The signal is computed from day t's close and acted on at day t's close
only for the NEXT day's return (no lookahead). No fees/slippage/taxes.
Buy & hold buys at the first close and holds to the last.
"""
import argparse, csv

def sma(xs, n, i):
    return sum(xs[i - n + 1:i + 1]) / n

def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv", nargs="?", default="prices.csv")
    p.add_argument("--cash", type=float, default=10000)
    p.add_argument("--fast", type=int, default=20)
    p.add_argument("--slow", type=int, default=50)
    a = p.parse_args()

    with open(a.csv) as f:
        px = [float(r["close"]) for r in csv.DictReader(f)]

    equity, peak_s, mdd_s = a.cash, a.cash, 0.0
    bh_peak, mdd_b = a.cash, 0.0
    in_pos, trades = False, 0
    start = a.slow - 1  # first day both SMAs exist
    for i in range(start, len(px)):
        if i > start:
            r = px[i] / px[i - 1]
            if in_pos:
                equity *= r
        want = sma(px, a.fast, i) > sma(px, a.slow, i)
        if want != in_pos:
            trades += 1
            in_pos = want
        peak_s = max(peak_s, equity)
        mdd_s = max(mdd_s, 1 - equity / peak_s)
        bh = a.cash * px[i] / px[start]
        bh_peak = max(bh_peak, bh)
        mdd_b = max(mdd_b, 1 - bh / bh_peak)

    bh_final = a.cash * px[-1] / px[start]
    print(f"Days: {len(px)} (trading starts day {start + 1}, when the {a.slow}-day SMA exists)")
    print(f"{'':22}{'Crossover':>12}{'Buy & hold':>12}")
    print(f"{'Final value':22}{equity:>12,.2f}{bh_final:>12,.2f}")
    print(f"{'Return':22}{equity / a.cash - 1:>12.1%}{bh_final / a.cash - 1:>12.1%}")
    print(f"{'Max drawdown':22}{mdd_s:>12.1%}{mdd_b:>12.1%}")
    print(f"Position changes (crossover): {trades}")

if __name__ == "__main__":
    main()
