"""Share of the total for every value."""

N = 4000


def make_input(n):
    return (list(range(1, n + 1)),)


def before(values):
    shares = []
    for value in values:
        shares.append(value / sum(values))
    return shares


def after(values):
    total = sum(values)
    shares = []
    for value in values:
        shares.append(value / total)
    return shares
