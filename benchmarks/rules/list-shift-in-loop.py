"""Walk a queue in arrival order."""

from collections import deque

N = 80000


def make_input(n):
    return (list(range(n)),)


def before(items):
    queue = list(items)
    total = 0
    while queue:
        total += queue.pop(0)
    return total


def after(items):
    queue = deque(items)
    total = 0
    while queue:
        total += queue.popleft()
    return total
