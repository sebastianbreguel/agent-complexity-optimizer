"""Replace each id through a lookup table and shift the ones outside it."""

import numpy as np

N = 400000


def make_input(n):
    return (np.arange(n) * 7) % (n + 1), np.arange(n // 2 + 1)[::-1].copy()


def before(ids, new_ids):
    out = np.empty(len(ids), dtype=np.int64)
    for index in range(len(ids)):
        if ids[index] < len(new_ids):
            out[index] = new_ids[ids[index]]
        else:
            out[index] = ids[index] + 1
    return out.tolist()


def after(ids, new_ids):
    inside = ids < len(new_ids)
    out = ids + 1
    out[inside] = new_ids[ids[inside]]
    return out.tolist()
