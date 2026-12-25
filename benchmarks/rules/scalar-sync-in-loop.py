"""Read a NumPy column into Python. On a GPU each `.item()` also waits for the device."""

import numpy as np

N = 1000000


def make_input(n):
    return (np.arange(n) * 3,)


def before(values):
    total = 0
    for index in range(len(values)):
        total += values[index].item()
    return total


def after(values):
    total = 0
    for value in values.tolist():
        total += value
    return total
