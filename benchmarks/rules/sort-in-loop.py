"""Median of everything seen so far, one reading at a time."""

import bisect

N = 4000


def make_input(n):
    return ([(index * 7919) % 10007 for index in range(n)],)


def before(readings):
    seen, medians = [], []
    for reading in readings:
        seen.append(reading)
        medians.append(sorted(seen)[len(seen) // 2])
    return medians


def after(readings):
    ordered, medians = [], []
    for reading in readings:
        bisect.insort(ordered, reading)
        medians.append(ordered[len(ordered) // 2])
    return medians
