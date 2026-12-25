"""The five highest scores."""

import heapq
import random

N = 400000


def make_input(n):
    return (random.Random(0).choices(range(10 * n + 1), k=n),)


def before(scores):
    return sorted(scores, reverse=True)[:5]


def after(scores):
    return heapq.nlargest(5, scores)
