"""Recursion that solves the same subproblem again and again, and recursion that doesn't."""

import functools


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)  # expect: exponential-recursion


def fib_positional(n, /):
    if n < 2:
        return n
    return fib_positional(n - 1) + fib_positional(n - 2)  # expect: exponential-recursion


def knapsack(i, capacity, weights, values):
    if i == 0:
        return 0
    if weights[i] > capacity:
        return knapsack(i - 1, capacity, weights, values)
    return max(  # expect: exponential-recursion
        knapsack(i - 1, capacity, weights, values),
        values[i] + knapsack(i - 1, capacity - weights[i], weights, values),
    )


class Grid:
    def paths(self, row, col):
        if row == 0 or col == 0:
            return 1
        return self.paths(row - 1, col) + self.paths(row, col - 1)  # expect: exponential-recursion


@functools.lru_cache(maxsize=None)
def fib_cached(n):
    return n if n < 2 else fib_cached(n - 1) + fib_cached(n - 2)


def fib_memo(n, memo):
    if n in memo:
        return memo[n]
    memo[n] = fib_memo(n - 1, memo) + fib_memo(n - 2, memo)
    return memo[n]


def fib_remembered(n, memo):
    known = memo.get(n)
    if known is None:
        known = fib_remembered(n - 1, memo) + fib_remembered(n - 2, memo)
        memo.update({n: known})
    return known


def fib_cache_argument(n, cache):
    known = cache.get(n)
    if known is None:
        known = fib_cache_argument(n - 1, cache) + fib_cache_argument(n - 2, cache)
        cache.update({n: known})
    return known


def fib_table(n, results):
    if results[n] is None:
        results[n] = fib_table(n - 1, results) + fib_table(n - 2, results)
    return results[n]


def render(node, level):
    return [render(child, level + 1) for child in node.left] + [render(child, level + 1) for child in node.right]


def sizes(tree, n, k, half):
    one_branch = 1 + (sizes(tree, n - 1, k, half) if n % 2 else sizes(tree, n - 2, k, half))
    other_function = sizes(tree, n - 1, k, half) + depth(n - 2)
    halves = sizes(tree, n // 2, k, half) + sizes(tree, n // 2, k, half)
    fields = sizes(tree.left - 1, n, k, half) + sizes(tree.right - 1, n, k, half)
    middle = n // 2
    around_middle = sizes(tree, middle - 1, k, half) + sizes(tree, middle + 1, k, half)
    split = sizes(tree, n - k, k, half) + sizes(tree, n - half, k, half)
    return one_branch + other_function + halves + fields + around_middle + split


def depth(node):
    return 0 if node is None else 1 + max(depth(node.left), depth(node.right))


def power(base, exponent):
    return 1 if exponent == 0 else base * power(base, exponent - 1)


def collatz(n, steps):
    return steps if n == 1 else (collatz(n - 1, steps) if n % 2 else collatz(n // 2, steps + 1))


def height(node, level):
    return max(height(node.left, level + 1), height(node.right, level + 1)) if node else level


def render(node, indent):
    left, right = node.children
    return render(left, indent + 2) + str(node.value) + render(right, indent + 2)


def grid_paths(row_index, column):
    if row_index < 0 or column < 0:
        return 1
    return grid_paths(row_index - 1, column) + grid_paths(row_index, column - 1)  # expect: exponential-recursion


def tilings(node, n):
    return tilings(node.next, n - 1) + tilings(node.next, n - 2)  # expect: exponential-recursion

def packings(n, memory_limit):
    if n < 2:
        return memory_limit
    return packings(n - 1, memory_limit) + packings(n - 2, memory_limit)  # expect: exponential-recursion


def paths(n, unseen):
    if n < 2:
        return unseen
    return paths(n - 1, unseen) + paths(n - 2, unseen)  # expect: exponential-recursion

def words(size, text):
    if size == 0:
        return [text]
    return words(size - 1, text + "a") + words(size - 1, text + "b")


def flooded_area(row, column, filled):
    if (row, column) in filled:
        return 0
    filled.add((row, column))
    return 1 + flooded_area(row + 1, column, filled) + flooded_area(row - 1, column, filled)

def best(day, holding, prices):
    if day == len(prices):
        return 0
    return max(best(day + 1, True, prices), best(day + 1, False, prices))  # expect: exponential-recursion


def paths(size, path):
    if size == 0:
        return [path]
    return paths(size - 1, path + ["a"]) + paths(size - 1, path + ["b"])
