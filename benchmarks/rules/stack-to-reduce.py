"""Largest value of two images, pixel by pixel."""

import numpy as np

N = 4000000


def make_input(n):
    return (np.arange(n) * 7) % 1009, (np.arange(n) * 11) % 1013


def before(left, right):
    return np.vstack([left, right]).max(axis=0)


def after(left, right):
    return np.maximum(left, right)
