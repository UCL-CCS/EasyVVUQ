"""
Summary
-------
This module provides quasi-random samplers based on RandomSampler that cover
the sampling space more evenly than standard pseudo-random sampling. Two
methods are implemented:

https://en.wikipedia.org/wiki/Latin_hypercube_sampling
https://en.wikipedia.org/wiki/Halton_sequence

"""

import chaospy as cp
import numpy as np
from .random import RandomSampler


def _first_primes(n):
    """Return the first ``n`` prime numbers."""
    primes, candidate = [], 2
    while len(primes) < n:
        if all(candidate % p != 0 for p in primes if p * p <= candidate):
            primes.append(candidate)
        candidate += 1
    return tuple(primes)


def _format_sample(vary, values):
    """Build a parameter dictionary from a single sample vector."""
    return {
        name: int(np.round(values[i])) if getattr(dist, 'interpret_as_integer', False)
        else values[i]
        for i, (name, dist) in enumerate(vary.get_items())
    }


class LHCSampler(RandomSampler, sampler_name='lhc_sampler'):
    """Joint Latin Hypercube sampler stratified across equal-probability strata."""

    def __init__(self, vary=None, count=0, max_num=0, analysis_class=None, seed=None):
        if count < 0 or max_num < 0:
            raise ValueError("count and max_num must be non-negative")
        super().__init__(vary=vary, count=count, max_num=max_num, analysis_class=analysis_class)
        self.seed = seed
        self.joint = cp.J(*list(self.vary.get_values()))
        self._samples = None
        self._batch_index = 0
        if self.is_finite() and self.count < self.max_num:
            self._samples = self.joint.sample(
                self.max_num, rule='L', include_axis_dim=True, seed=self.seed
            )

    def _prepare_batch(self, num_samples):
        if not self.is_finite() and num_samples > 0:
            batch_seed = None if self.seed is None else self.seed + self.count
            self._samples = self.joint.sample(
                int(num_samples), rule='L', include_axis_dim=True, seed=batch_seed
            )
            self._batch_index = 0

    def __next__(self):
        if self.is_finite():
            if self.count >= self.max_num:
                raise StopIteration
            values = self._samples[:, self.count]
        else:
            if self._samples is None or self._batch_index >= self._samples.shape[1]:
                raise ValueError(
                    "LHCSampler requires a finite sample count: pass max_num > 0 "
                    "or draw samples via Campaign.draw_samples(num_samples=...)."
                )
            values = self._samples[:, self._batch_index]
            self._batch_index += 1
        self.count += 1
        return _format_sample(self.vary, values)


class HaltonSampler(RandomSampler, sampler_name='halton_sampler'):
    """Joint Halton low-discrepancy sampler using distinct prime bases per dimension."""

    def __init__(self, vary=None, count=0, max_num=0, analysis_class=None):
        if count < 0 or max_num < 0:
            raise ValueError("count and max_num must be non-negative")
        super().__init__(vary=vary, count=count, max_num=max_num, analysis_class=analysis_class)
        self.joint = cp.J(*list(self.vary.get_values()))
        self._dim = len(self.vary.vary_dict)
        self._primes = _first_primes(self._dim)
        self._burnin = max(self._primes)
        self._samples = None
        self._batch_start = count
        if self.is_finite() and self.count < self.max_num:
            self._samples = self._generate_samples(self.count, self.max_num - self.count)

    def _generate_samples(self, start, n):
        n_int = int(n)
        u = cp.create_halton_samples(
            n_int, dim=self._dim, burnin=int(start) + self._burnin, primes=self._primes
        )
        return np.asarray(self.joint.inv(u), dtype=float).reshape(self._dim, n_int)

    def _prepare_batch(self, num_samples):
        if not self.is_finite() and num_samples > 0:
            self._batch_start = self.count
            self._samples = self._generate_samples(self.count, num_samples)

    def __next__(self):
        if self.is_finite() and self.count >= self.max_num:
            raise StopIteration
        local_idx = self.count - self._batch_start
        if self._samples is not None and 0 <= local_idx < self._samples.shape[1]:
            values = self._samples[:, local_idx]
        else:
            values = self._generate_samples(self.count, 1)[:, 0]
        self.count += 1
        return _format_sample(self.vary, values)
