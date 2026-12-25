"""Arrays filled element by element from Python, and loops where that is needed or already compiled."""

import numba
import numpy as np


def weigh(values, weights):
    out = np.zeros(len(values))
    for i in range(len(values)):  # expect: array-element-loop
        out[i] = values[i] * weights[i]
    return out


def remap(tree, new_ids, shift):
    for i, (left, right, distance) in enumerate(tree):  # expect: array-element-loop
        if left < shift:
            tree[i, 0] = new_ids[left]
        else:
            tree[i, 0] = left + shift
    return tree


def degrees(head, tail, weights, n):
    total = np.zeros(n)
    for i in range(len(head)):  # expect: array-element-loop
        j = head[i]
        total[j] += weights[i] * weights[i]
        total[tail[i]] += weights[i]
    return total


def running_sum(values):
    out = np.zeros(len(values))
    total = 0.0
    for i in range(len(values)):
        total += values[i]
        out[i] = total
    return out


def smooth(values, alpha):
    out = np.zeros(len(values))
    for i in range(1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def previous(values):
    out = np.zeros(len(values))
    last = 0.0
    for i in range(len(values)):
        out[i] = last
        last = values[i]
    return out


def roots(values, table):
    out = np.zeros(len(values))
    for i in range(len(values)):  # expect: array-element-loop
        out[i] = np.sqrt(values[i]) + int(values[i])
    ordered = np.sort(values)
    for i in range(len(values)):  # expect: array-element-loop
        ordered[i] = table.scale[i] * 2
    return out, ordered


def exponential_average(values):
    out = np.zeros(len(values))
    level = 0.0
    for i in range(len(values)):
        level = level * 0.9 + values[i]
        out[i] = level * 2
    return out


def not_one_element_per_iteration(values, shop, k):
    out = np.zeros(len(values))
    for i in range(len(values)):
        if values[i] < 0:
            break
        out[i] = values[i] * 2
    for i, value in enumerate(values):
        out[i] = value
    for i in range(len(values)):
        out[0] = values[i] * 2
    for i in range(len(values)):
        out[k] = values[i] * 2
    counts = shop.empty(len(values))
    for i in range(len(values)):
        counts[i] = values[i] * 2
    cells = {}
    for i in range(len(values)):
        cells[i, 0] = values[i] * 2
    return out, counts, cells


@numba.njit(cache=True)
def compiled(values):
    out = np.zeros(len(values))
    for i in range(len(values)):
        out[i] = values[i] * 2
    return out


def score_each(items, model):
    out = np.zeros(len(items))
    for i, item in enumerate(items):
        out[i] = model.score(item)
    channels = np.zeros((3, 4))
    for channel in range(3):
        channels[channel] = channel * 2
    rows = np.empty((len(items), 4))
    for i, item in enumerate(items):
        rows[i] = item
        rows[i, :] = item * 2
    distances = {}
    for a, b in items:
        distances[a, b] = 1
    return out, channels, distances
