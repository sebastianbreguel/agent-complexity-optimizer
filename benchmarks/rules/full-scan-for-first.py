"""Find the first active user. The match sits a tenth of the way in; when nothing matches, both versions cost the same."""

N = 200000


def make_input(n):
    return ([{"id": index, "active": index >= n // 10} for index in range(n)],)


def before(users):
    return [user for user in users if user["active"]][0] if users else None


def after(users):
    return next((user for user in users if user["active"]), None)
