"""Keep the rows whose id is not blocked."""

N = 8000


def make_input(n):
    return list(range(n)), list(range(0, 2 * n, 2))


def before(row_ids, blocked):
    kept = []
    for row_id in row_ids:
        if row_id not in blocked:
            kept.append(row_id)
    return kept


def after(row_ids, blocked):
    blocked_ids = set(blocked)
    kept = []
    for row_id in row_ids:
        if row_id not in blocked_ids:
            kept.append(row_id)
    return kept
