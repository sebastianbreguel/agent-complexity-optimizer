"""Sum an array with a compiled kernel. Compiling costs the same whatever the input size, so small calls lose the most."""

import numba
import numpy as np

N = 1000000


def make_input(n):
    return (np.arange(n),)


def before(values):
    @numba.njit(cache=False)
    def total(xs):
        result = 0
        for x in xs:
            result += x
        return result

    return int(total(values))


@numba.njit(cache=False)
def shared_total(xs):
    result = 0
    for x in xs:
        result += x
    return result


def after(values):
    return int(shared_total(values))
