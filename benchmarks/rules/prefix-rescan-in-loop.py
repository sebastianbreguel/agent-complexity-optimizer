"""Balance after every movement."""

from itertools import accumulate

N = 6000


def make_input(n):
    return ([(index * 37) % 101 - 50 for index in range(n)],)


def before(movements):
    balances = []
    for index in range(len(movements)):
        balances.append(sum(movements[: index + 1]))
    return balances


def after(movements):
    return list(accumulate(movements))
