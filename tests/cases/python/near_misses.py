"""Code that looks like a finding and isn't, next to the version that is."""

import functools
import itertools
import json
import operator

import numba
import numpy as np
import requests
import toolz

SIZES = [1, 2, 3]


def orderings(points, sizes, names):
    for order in itertools.permutations(points):  # expect: nested-loop
        print(order)
    for pair in itertools.combinations(["base", "head"], 2):
        print(pair)
    for point, side in itertools.product(points, ("left", "right")):
        print(point, side)
    for left, right in itertools.product(points, repeat=2):  # expect: nested-loop
        print(left, right)
    for pair in itertools.combinations(iterable=points, r=2):
        print(pair)
    for signs in itertools.product((1, -1), repeat=2):
        print(signs)


class Report:
    def __init__(self, title):
        self.text = f"{title}\n"
        self.rows = []

    def render(self, rows):
        for row in rows:
            self.text += row.name  # expect: string-concat-in-loop
            row.text += "!"
            row.text = f"{row.text}?"

    def number(self, rows):
        for row in rows:
            self.rows[len(self)] = row


def text_outside_a_loop(part):
    text = ""
    text += part
    parts = text.split()
    parts = parts + [part]
    session = requests.Session()
    return session, list(parts)[0]


def multiplied(rows):
    line = ("-",)
    for row in rows:
        line *= 2
        cells = row.cells + [line]
        cells = cells + [row]
        row.cells = row.cells + [line]
        card = dict(row)
        card["tags"] = [*card["tags"], line]
        seen = set()
        print(seen)
        del row


def trims(xs, queue, rows, done):
    while xs:
        xs = xs[1::2]
    while queue:
        head = queue[1:]
        print(head)
    while rows:
        rows = rows[1:3]
    while done:
        window = xs.load()
        window = window[1:]
    del xs[0]
    for row in rows:
        del row[0]
        xs = xs[2]


def flattens(tables, lists, xs):
    total = np.sum(xs, (0, 1))
    joined = functools.reduce(lambda done, part: done.append(part) or done, lists, [])
    merged = functools.reduce(tables.merge, lists, [])
    grouped = sum(lists, start=[])  # expect: quadratic-accumulation
    largest = functools.reduce(max, lists)
    count = functools.reduce(operator.add, lists, 0)
    chained = functools.reduce(operator.add, lists, [])  # expect: quadratic-accumulation
    called = functools.reduce(lambda done, part: tables.merge(done, part), lists, [])
    folded = tables.fold(lambda done, part: done + part, lists, [])
    printed = print(lists, [])
    return total, joined, merged, grouped, largest, count, chained, called, folded, printed


def one_row_at_a_time(df, rows):
    for row in rows:
        print(row, df.iloc[0])
        print(row.frame.iloc[row.position])
    for position in (0, 1):
        print(df.iloc[position], df.iloc[()])
    for row in rows:
        df.loc[len(rows)] = row


def rebuilt(rows, ids, blocked):
    limits = [1, 2]
    for row in rows:
        allowed = set(["a", "b"])
        seen = list(ids)
        mine = set(row.ids)
        if row.kind in set(["a", "b"]) or row.kind in set(row.kinds) or row.kind in sorted(blocked)[0]:  # expect: sort-in-loop
            print(allowed, seen, mine)
        if row.kind in str(blocked) or row.kind in dict(first=1):
            print(row)
        print(max([1, 2]), max(limits), max(blocked.load()), max(SIZES))
        print(json.loads(s=row.text), json.loads(blocked.read()))


def one_client(urls):
    for url in urls:
        if url.ready:
            return requests.Session().get(url)


def retried(url, read_next):
    for attempt in range(3):
        client = requests.Session()
        print(client.get(url), json.loads(read_next()))


@numba.njit(cache=True)
def compiled(size):
    def fill(out):
        for i in range(size):
            out[i] = i * 2

    fill(np.empty(size))


def fills_once(size):
    grid = np.empty((size, size))
    for i in range(size):  # expect: array-element-loop
        for j in range(size):  # expect: nested-loop
            grid[i, j] = i * j


def rows_and_files(images, users, commands, repository_data, client, texts):
    for image in images:
        image.save("thumbnail.png")
        image.tags.filter(lambda tag: tag.active)
        image.filter(size=2)
        image.tags.first(size=2)
    for command in commands:
        command.build().execute()
        print(repository_data.find_one("title"))  # expect: io-or-query-in-loop
        print(texts.scalar(command))
        print(client.query(command))  # expect: io-or-query-in-loop
        print(User.objects.find_one(command))  # expect: io-or-query-in-loop
        print(texts.execute("select 1"))  # expect: io-or-query-in-loop
        if command.last:
            return client.query(command)
    for user in users:
        repository_data.save()


def own_sizes(rows, load):
    for row in rows:
        cells = load(row)
        for i in range(len(cells)):
            print(i)
        for i in range(1, len(rows)):  # expect: nested-loop
            print(i)
        for i in range(row.count()):
            print(i)
        for i in range(row.start, len(rows)):  # expect: nested-loop
            print(i)
        page = load()
        for i in range(len(page)):
            print(i)


def known_types(items, wanted, left, right):
    both = left + right
    shared = left.keys() - right
    names = wanted.intersection(left)
    for item in items:
        print(item in both)  # expect: membership-in-loop
        print(item in shared, item in names)


def memoize(function):
    return function


@memoize
def paths(row, column):
    return paths(row - 1, column) + paths(row, column - 1)


def cached(ttl):
    return memoize


@toolz.memoize
def routes(n):
    return routes(n - 1) + routes(n - 2)


@cached(ttl=60)
def steps(n):
    return steps(n - 1) + steps(n - 2)

def sides_of_rows(rows):
    sides = ("left", "right")
    print([(side, row) for side, row in product(sides, rows)])
    print([pair for pair in combinations(sides, 2)])
