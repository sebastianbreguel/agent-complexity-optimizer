"""Collections that are copied whole to add or drop one element."""

import functools
import itertools

import pandas as pd


def read_all(stream):
    body = b""
    for chunk in stream:
        body += chunk  # expect: string-concat-in-loop
    return body


def tuple_growth(rows):
    out = ()
    for row in rows:
        out += (row,)  # expect: quadratic-accumulation
    return out


def local_text_is_extended_in_place(parts):
    text = ""
    for part in parts:
        text += part
    return text


def restarted_every_iteration(rows):
    for row in rows:
        line = b""
        line += row.head
        print(line)


class Report:
    def __init__(self):
        self.text = ""
        self.items = []
        self.total = 0

    def render(self, rows):
        for row in rows:
            self.text += row.name  # expect: string-concat-in-loop
            self.items = self.items + [row]  # expect: quadratic-accumulation
            self.total += 1


def flatten(lists):
    first = sum(lists, [])  # expect: quadratic-accumulation
    second = functools.reduce(lambda a, b: a + b, lists, [])  # expect: quadratic-accumulation
    total = sum(len(xs) for xs in lists)
    product = functools.reduce(lambda a, b: a * b, lists, 1)
    return first, second, total, product


def append_rows(rows):
    df = pd.DataFrame()
    for row in rows:
        df.loc[len(df)] = row  # expect: quadratic-accumulation
    return df


def rows_by_position(df):
    total = 0
    for i in range(len(df)):
        total += df.iloc[i]["price"]  # expect: dataframe-row-loop
    return total


def drain(xs):
    while xs:
        print(xs[0])
        del xs[0]  # expect: list-shift-in-loop


def drain_by_slice(xs):
    while xs:
        print(xs[0])
        xs = xs[1:]  # expect: list-shift-in-loop


def trims_its_own_line(lines):
    for line in lines:
        if line.startswith(" "):
            line = line[1:]
        print(line)


def slices_by_label(frame, cutoffs):
    for cutoff in cutoffs:
        frame = frame["2024-01-01":]
    return frame


def pairs(points, sizes):
    for a, b in itertools.combinations(points, 2):  # expect: nested-loop
        print(a, b)
    for point, size in itertools.product(points, sizes):  # expect: nested-loop
        print(point, size)
    for point, side in itertools.product(points, ("left", "right")):
        print(point, side)


def columns_and_blocks(df, step):
    for i in range(df.shape[1]):
        print(df.iloc[:, i])
    for start in range(0, len(df), step):
        print(df.iloc[start : start + step])


def drops_batches(ids):
    while ids:
        print(ids[:5000])
        ids = ids[5000:]


class Page:
    def __init__(self):
        self.text = ""


def pages(docs, report):
    for doc in docs:
        page = Page()
        page.text += doc.title
        page.text += doc.body
        report.text += doc.title  # expect: string-concat-in-loop
