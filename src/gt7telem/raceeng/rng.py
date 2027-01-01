"""SplitMix64 + Box-Muller: the same stream in Python and Kotlin, so a fixed seed gives the same probabilities."""

from __future__ import annotations

import math

_M = (1 << 64) - 1


class Rng:
    def __init__(self, seed: int):
        self.s = seed & _M
        self._spare = None

    def uniform(self) -> float:
        self.s = (self.s + 0x9E3779B97F4A7C15) & _M
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _M
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _M
        z ^= z >> 31
        return (z >> 11) / float(1 << 53)

    def normal(self) -> float:
        if self._spare is not None:
            v, self._spare = self._spare, None
            return v
        u = 1.0 - self.uniform()
        v = self.uniform()
        r = math.sqrt(-2.0 * math.log(u))
        self._spare = r * math.sin(2.0 * math.pi * v)
        return r * math.cos(2.0 * math.pi * v)
