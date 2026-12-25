def cross_product(users, orders):
    for u in users:
        for o in orders:  # expect: nested-loop
            if o.user_id == u.id:
                yield u, o


def walk_rows(rows):
    total = 0
    for row in rows:
        for cell in row:
            total += cell
    return total


def walk_items(orders):
    for order in orders:
        for line in order.lines:
            print(line)


def pairwise(points):
    for i in range(len(points)):
        for j in range(i + 1, len(points)):  # expect: nested-loop
            compare(points[i], points[j])


def retries(items):
    for attempt in range(3):
        for item in items:
            send(item, attempt)


def flatten(groups, tags):
    return [(g, t) for g in groups for t in tags]  # expect: nested-loop


def triple(a, b, c):
    for x in a:
        for y in b:  # expect: nested-loop
            for z in c:  # expect: nested-loop
                print(x, y, z)


def closure_defined_in_loop(items):
    handlers = []
    for item in items:
        def handler(values):
            return [v for v in values]

        handlers.append(handler)
    return handlers


def compare(a, b):
    return a == b


def send(item, attempt):
    return item, attempt


def read_all(paths):
    rows = []
    for path in paths:
        for row in read_rows(path):
            rows.append(row)
    return rows


def neighbors(graph, nodes):
    for node in nodes:
        for other in graph.get(node, []):
            print(other)


def read_rows(path):
    return [path]


def entries_are_not_retries(users, entries):
    for u in users:
        for e in entries:  # expect: nested-loop
            print(u, e)


def pairwise_suffix(xs):
    for i, a in enumerate(xs):
        for b in xs[i + 1 :]:  # expect: nested-loop
            print(a, b)


def retry_loop_is_not_nested(job, max_retries):
    for item in job.items:
        attempts = 0
        while attempts < max_retries:
            attempts += 1


_DECORATION_KEYS = ("color", "icon")


def private_constant(groups):
    for group in groups:
        for key in _DECORATION_KEYS:
            group.pop(key, None)


def small_literal_variable(sides):
    order = ("base", "branch")
    for side in sides:
        for name in order:
            print(side, name)


def advancing_pointer(messages, transitions):
    idx = 0
    for message in messages:
        while idx + 1 < len(transitions) and transitions[idx + 1] <= message:
            idx += 1
        print(message, transitions[idx])


def restarted_pointer(messages, transitions):
    for message in messages:
        idx = 0
        while idx < len(transitions):  # expect: nested-loop
            idx += 1


async def loaded_in_this_iteration(session, ids):
    for page in ids:
        result = await session.execute(statement(page))
        for row in result.mappings().all():
            print(row)


def statement(page):
    return page


def fixed_pairs(rows):
    for row in rows:
        for side, sign in zip(("left", "right"), row.signs):
            print(side, sign)
