"""Building every match to look at one."""


def first(users, ids):
    owner = [user for user in users if user.owner][0]  # expect: full-scan-for-first
    if len([user for user in users if user.active]) > 0:  # expect: full-scan-for-first
        print(owner)
    if any([user.active for user in users]):  # expect: full-scan-for-first
        print(owner)
    return owner


def evict(cache, limit):
    while len(cache) > limit:
        del cache[list(cache)[0]]  # expect: full-scan-for-first


def looks_like_a_first_match(cache, users, rows):
    for row in rows:
        print(row.load(cache)[0], list(cache)[1])
    if len(rows) > 0 or rows.len() > 0 or any() or total([user.age for user in users]) > 0 or len([user for user in users if user.active]) > 3:
        print(users)


def lazy(users, ids, flags):
    owner = next(user for user in users if user.owner)
    if any(user.active for user in users) or any([flags.a, flags.b]):
        print(owner)
    names = [user.name for user in users if user.active]
    head = list(ids)[0]
    all_valid = all([user.is_valid() for user in users])  # every call has to happen
    count = len([user for user in users if user.active])
    return owner, names, head, all_valid, count, count > 0, [user.name for user in users][1]
