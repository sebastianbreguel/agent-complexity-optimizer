"""Attach each order to its user."""

N = 2000


def make_input(n):
    users = [{"id": index, "name": f"user {index}"} for index in range(n)]
    orders = [{"id": index, "user_id": (index * 7) % (n + 1)} for index in range(n)]
    return orders, users


def before(orders, users):
    pairs = []
    for order in orders:
        for user in users:
            if user["id"] == order["user_id"]:
                pairs.append((order["id"], user["name"]))
    return pairs


def after(orders, users):
    user_by_id = {user["id"]: user for user in users}
    pairs = []
    for order in orders:
        user = user_by_id.get(order["user_id"])
        if user is not None:
            pairs.append((order["id"], user["name"]))
    return pairs
