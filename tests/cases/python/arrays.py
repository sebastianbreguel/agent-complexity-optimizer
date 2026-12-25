import numba
import numpy as np
import requests


def children_per_cluster(tree, clusters):
    for cluster in clusters:
        yield tree["child"][tree["parent"] == cluster]  # expect: mask-scan-in-loop


def sizes(labels, n_clusters):
    return [np.sum(labels == i) for i in range(n_clusters)]  # expect: mask-scan-in-loop


def named_mask(labels, points, n_clusters):
    for i in range(n_clusters):
        members = labels == i  # expect: mask-scan-in-loop
        yield points[members].mean()


def two_conditions(tree, clusters):
    for cluster in clusters:
        yield tree[(tree["parent"] == cluster) & (tree["size"] > 1)]  # expect: mask-scan-in-loop


def isin_per_group(groups, points):
    for group in groups:
        yield np.isin(points, group)  # expect: mask-scan-in-loop


def unselect_below(node, tree, selected):
    for child in tree.child[tree.parent == node]:  # expect: mask-scan-in-loop
        unselect_below(child, tree, selected)
    selected[node] = False


def one_lookup(tree, node):
    return tree.child[tree.parent == node]


def scalar_comparison(items, wanted):
    for item in items:
        is_wanted = item == wanted
        if is_wanted:
            yield item


def row_of_this_iteration(rows):
    for row in rows:
        yield row[row == row.max()]


def ternary_index(kinds, pair):
    for kind in kinds:
        yield pair[kind == "a"]


def skipped_before(skipped):
    offsets = np.empty(len(skipped))
    for i in range(len(skipped)):
        offsets[i] = skipped[:i].sum()  # expect: prefix-rescan-in-loop
    return offsets


def totals_so_far(xs):
    return [sum(xs[:i]) for i in range(len(xs))]  # expect: prefix-rescan-in-loop


def windows(xs, size):
    return [sum(xs[i : i + size]) for i in range(len(xs))]


def nearest(distances, k):
    return np.argsort(distances, axis=1)[:, :k]  # expect: full-sort-for-top-k


def nearest_named(distances, k):
    order = np.argsort(distances, axis=1)  # expect: full-sort-for-top-k
    return order[:, :k]


def order_used_whole(distances, k):
    order = np.argsort(distances)
    return order[:k], order


def smallest(xs):
    return sorted(xs)[0]  # expect: full-sort-for-top-k


def skip_first(xs):
    return sorted(xs)[1:]


def sparse_rows(graph):
    for i in range(graph.shape[0]):
        yield graph[i].indices  # expect: sparse-convert-in-loop


def convert_each_time(graph, rows):
    for row in rows:
        csr = graph.tocsr()  # expect: sparse-convert-in-loop
        yield csr[row]


def convert_different_matrices(graphs):
    return [graph.tocsr() for graph in graphs]


def durations_total(durations):
    total = 0
    for i in range(len(durations)):
        total += durations[i].item()  # expect: scalar-sync-in-loop
    return total


def dict_items(records):
    for record in records:
        yield from record.items()


@numba.njit()  # expect: jit-without-cache
def distance(a, b):
    return abs(a - b)


@numba.njit
def reported_once_per_file(a, b):
    return a + b


@numba.njit(cache=True)
def cached(a, b):
    return a * b


def compile_per_call(inner, data):
    kernel = numba.njit(inner)  # expect: jit-compile-per-call
    return kernel(data)


def decorated_inside(data, scale):
    @numba.njit(cache=True)  # expect: jit-compile-per-call
    def kernel(xs):
        return xs * scale

    return kernel(data)


def reachability(distances, core_a, core_b):
    return np.dstack([distances, core_a, core_b]).max(axis=-1)  # expect: stack-to-reduce


def reduce_many(frames):
    return np.stack(frames).max(axis=0)


def visited_is_a_list(start, neighbors):
    visited = [start]
    queue = [start]
    while queue:
        node = queue.pop(0)  # expect: list-shift-in-loop
        for other in neighbors[node]:
            if other not in visited:  # expect: membership-in-loop
                visited.append(other)
                queue.append(other)


def download(urls):
    return [requests.get(url) for url in urls]  # expect: io-or-query-in-loop


def recolored(colors, labels, palette):
    for label in palette:
        colors[labels == label] = palette[label]  # expect: mask-scan-in-loop


def walk_up(tree, node, root):
    while node != root:
        node = tree["parent"][tree["child"] == node][0]  # expect: mask-scan-in-loop
    return node


def csr_rows(indptr, data):
    for i in range(len(indptr) - 1):
        for j in range(indptr[i], indptr[i + 1]):
            print(data[j])


def text_search(errors):
    return [e for e in errors if "timeout" in str(e)]


OUTLIER = -1
KERNELS = {}


def constant_comparison(groups, info):
    for members in groups:
        yield members[info[members] == OUTLIER]


def kept_kernel(name, inner):
    if name not in KERNELS:
        KERNELS[name] = numba.njit(inner)
        SIGNED_KERNELS[name] = numba.njit("f8(f8)")(inner)
    return KERNELS[name]


class Split(Dataset):
    def __init__(self, data, split):
        super().__init__()
        self.data = data[data["split"] == split]

    def get(self, node):
        return self.nodes.get(self.tree[self.tree["parent"] == node])

    def subtree(self, node):
        children = self.tree[self.tree["parent"] == node]  # expect: mask-scan-in-loop
        return [self.subtree(child) for child in children]


def equal_row(rows, target):
    for row in rows:
        if np.all(row == target) or (row == target).all():
            return row


def rows_present(points, rows):
    for row in rows:
        yield np.all(points == row, axis=1)  # expect: mask-scan-in-loop
        yield np.all(points == row, 1)  # expect: mask-scan-in-loop
        yield (points == row).all(1)  # expect: mask-scan-in-loop


def by_size(ids, labels):
    return sorted(ids, key=lambda i: (labels == i).sum())  # expect: mask-scan-in-loop


def configured_kernel(inner):
    return numba.njit(cache=True)(inner)  # expect: jit-compile-per-call


def side_by_side(a, b):
    joined = np.hstack([a, b]).max(axis=0), np.vstack([a, b]).max(axis=1), np.dstack([a, b]).max(axis=0)
    return joined, np.column_stack([a, b]).max(axis=0), np.stack([a, b], axis=0).max(axis=1)


def largest_of_two(a, b):
    return np.stack([a, b], axis=-1).max(axis=-1)  # expect: stack-to-reduce


def smallest(distances, k):
    ordered = np.sort(distances)  # expect: full-sort-for-top-k
    return ordered[:k]


def several_prefixes(distances, sizes):
    ordered = np.sort(distances)
    return [ordered[:k] for k in sizes]


class Tree:
    @staticmethod
    def walk(tree, node):
        for child in tree[tree["parent"] == node]:  # expect: mask-scan-in-loop
            Tree.walk(tree, child)


def neighbors(distances, k):
    order = np.argsort(distances, axis=1)  # expect: full-sort-for-top-k
    return [order[i, :k] for i in range(len(distances))]


def rows_present_in_tensor(points, rows):
    for row in rows:
        yield (points == row).all(dim=1)  # expect: mask-scan-in-loop


def positional_axes(a, b):
    across = np.stack([a, b]).max(0)  # expect: stack-to-reduce
    return across, np.stack([a, b], 1).max(axis=0)


def winner_of_two(a, b):
    values, winner = torch.stack([a, b]).max(dim=0)
    return values, winner


@never_cache
def report_view(request, xs):
    @numba.njit  # expect: jit-compile-per-call
    def total(values):
        return values.sum()

    return total(xs)
