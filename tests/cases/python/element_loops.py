"""Arrays filled element by element from Python, and loops where that is needed or already compiled."""

import numba
import numpy as np
from numba import njit as fast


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


def embedding_matrix(words, vectors, word_index, vocab, size):
    matrix = np.zeros((len(words), size))
    for i, word in enumerate(words):
        matrix[i] = vectors[word]
    for word, i in word_index.items():
        if word in vectors:
            matrix[i] = vectors[word]
    ids = np.empty(len(words))
    for i, word in enumerate(words):
        ids[i] = vocab[word]
    return matrix, ids


def named_axes(values):
    axes = (0, 1, 2)
    out = np.empty(3)
    for i in axes:
        out[i] = values[i] * 2
    return out


@fast(cache=True)
def aliased_compiler(n):
    out = np.empty(n)
    for i in range(n):
        out[i] = i * 2
    return out


def take_known(values, order):
    out = np.zeros(len(order))
    for i, source in enumerate(order):  # expect: array-element-loop
        if source != -1:
            out[i] = values[source]
    return out


def edge_radii(head, tail, dists, graph, n_vertices):
    ro = np.zeros(n_vertices)
    for i in range(len(head)):  # expect: array-element-loop
        j = head[i]
        k = tail[i]
        distance = dists[j, k] * graph.data[i]
        ro[j] += distance
        ro[k] += distance
    return ro


def weight_per_target(targets, weights, n_vertices):
    total = np.zeros(n_vertices)
    for i, target in enumerate(targets):  # expect: array-element-loop
        total[target] += weights[i] * 2
    return total


def gathered(values: np.ndarray, order):
    out = np.zeros(len(order))
    for i, j in enumerate(order):  # expect: array-element-loop
        out[i] = values[j]
    return out


def nothing_to_unpack(rows, start):
    out = np.zeros(len(rows))
    for () in enumerate(rows):
        i = key = start
        out[i] = rows[key]
    return out


def gathered_by_keyword(*, values: np.ndarray, order):
    out = np.zeros(len(order))
    for i, j in enumerate(order):  # expect: array-element-loop
        out[i] = values[j]
    return out
