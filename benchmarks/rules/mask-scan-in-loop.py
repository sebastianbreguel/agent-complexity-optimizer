"""Sum of the values of each group."""

import numpy as np

N = 40000


def make_input(n):
    groups = max(1, n // 10)
    return (np.arange(n) * 7) % groups, np.arange(n), groups


def before(labels, values, groups):
    totals = []
    for group in range(groups):
        totals.append(int(values[labels == group].sum()))
    return totals


def after(labels, values, groups):
    return np.bincount(labels, weights=values, minlength=groups).astype(np.int64).tolist()
