#!/usr/bin/env python3
"""Monty Hall simulation: compare always-switch vs always-stay."""
import random
import sys


def play(rng):
    """Return (stay_wins, switch_wins) for one game."""
    car = rng.randrange(3)
    pick = rng.randrange(3)
    # Host opens a goat door that isn't the player's pick.
    host = rng.choice([d for d in range(3) if d != pick and d != car])
    switch = next(d for d in range(3) if d != pick and d != host)
    return pick == car, switch == car


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1_000_000
    rng = random.Random()
    stay = switch = 0
    for _ in range(n):
        s, w = play(rng)
        stay += s
        switch += w
    print(f"Games:  {n:,}")
    print(f"Stay:   {stay:,} wins ({stay / n:.2%})")
    print(f"Switch: {switch:,} wins ({switch / n:.2%})")


if __name__ == "__main__":
    main()
