# flint: native
# typing and __future__ imports only shape annotations, so the program still compiles whole.
from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import typing


def total(xs: List[int]) -> int:
    return sum(xs)


def pairs(d: Dict[str, int]) -> List[Tuple[str, int]]:
    return sorted(d.items())


def first(xs: typing.List[str], default: Optional[str] = "none") -> str:
    return xs[0] if xs else default


print(total([1, 2, 3]))
print(pairs({"b": 2, "a": 1}))
print(first(["x", "y"]), first([]))
