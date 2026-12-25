"""Number of ways to climb n steps, one or two at a time."""

import functools

N = 27


def make_input(n):
    return (n,)


def before(steps):
    if steps < 2:
        return 1
    return before(steps - 1) + before(steps - 2)


@functools.cache
def climb(steps):
    if steps < 2:
        return 1
    return climb(steps - 1) + climb(steps - 2)


def after(steps):
    climb.cache_clear()
    return climb(steps)
