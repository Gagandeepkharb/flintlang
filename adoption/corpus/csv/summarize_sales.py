#!/usr/bin/env python3
"""Summarize sales CSVs: revenue per region and top product by units.

Usage: python3 summarize_sales.py [data_dir]   (default: ./data next to this script)
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path


def main():
    data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data"
    revenue = defaultdict(float)
    units = defaultdict(int)
    rows = skipped = 0

    files = sorted(data_dir.glob("*.csv"))
    for path in files:
        with path.open(newline="") as f:
            for i, row in enumerate(csv.DictReader(f), start=2):
                try:
                    region = row["region"].strip()
                    product = row["product"].strip()
                    n = int(row["units"])
                    price = float(row["unit_price"])
                    if not region or not product:
                        raise ValueError("missing region/product")
                except (ValueError, KeyError, TypeError, AttributeError) as e:
                    skipped += 1
                    print(f"skipped {path.name}:{i}: {e}", file=sys.stderr)
                    continue
                rows += 1
                revenue[region] += n * price
                units[product] += n

    print(f"Files: {len(files)}  Rows: {rows}  Skipped: {skipped}\n")
    print("Revenue by region:")
    for region, total in sorted(revenue.items(), key=lambda kv: -kv[1]):
        print(f"  {region:<10} {total:>14,.2f}")
    print("\nUnits by product:")
    for product, n in sorted(units.items(), key=lambda kv: -kv[1]):
        print(f"  {product:<12} {n:>8,}")
    if units:
        top = max(units, key=units.get)
        print(f"\nTop product by units: {top} ({units[top]:,})")


if __name__ == "__main__":
    main()
