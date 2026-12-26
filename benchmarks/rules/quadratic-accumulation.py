"""Join the pages of a paginated result."""

N = 4000


def make_input(n):
    return ([[index, index + 1, index + 2] for index in range(n)],)


def before(pages):
    rows = ()
    for page in pages:
        rows += tuple(page)
    return rows


def after(pages):
    rows = []
    for page in pages:
        rows.extend(page)
    return tuple(rows)
