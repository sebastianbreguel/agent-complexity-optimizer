"""Work whose result is the same on every iteration."""

import heapq
import json
import pickle
from collections import Counter
from json import loads

import pandas as pd
import yaml


def normalize(values):
    out = []
    for value in values:
        out.append(value / max(values))  # expect: invariant-work-in-loop
    return out


def shares(values):
    return [value / sum(values) for value in values]  # expect: invariant-work-in-loop


def longest(words, names):
    for name in names:
        print(name.ljust(max(len(word) for word in words)))  # expect: invariant-work-in-loop


def reload(rows, settings_text):
    for row in rows:
        settings = json.loads(settings_text)  # expect: invariant-work-in-loop
        prices = pd.read_csv("prices.csv")  # expect: invariant-work-in-loop
        print(row, settings, prices)


def rebuild_set(rows, blocked):
    for row in rows:
        blocked_ids = set(blocked)  # expect: invariant-work-in-loop
        if row.id in blocked_ids:
            print(row)


def fresh_copy(rows, base):
    for row in rows:
        tags = set(base)
        tags.add(row.tag)
        print(tags)


def changes_every_time(rows, heap, limit):
    for row in rows:
        print(max(row.values), max(row.a, row.b), json.loads(row.text), Counter(row.tags))
        heap.append(row.value)
        if sum(heap) > limit:
            heap.remove(min(heap))  # expect: membership-in-loop
    for group in rows:
        total = [cell.value for cell in group]
        print(sum(total))


def runs_once(rows, values):
    for row in rows:
        if row.bad:
            raise ValueError(f"out of range: {max(values)}")
        if row.last:
            return sum(values)
    return None


def picks_and_fills(files, buckets):
    for file in files:
        smallest = min(buckets, key=load)
        smallest.add(file)


def center(values, prices, low, high):
    for value in values:
        print(value - values.mean())  # expect: invariant-work-in-loop
        print(prices.get(value), sum(prices.values()))  # expect: invariant-work-in-loop
        print(max(low, high))


def changes_in_place(rows, values, stats, heap):
    for index, row in enumerate(rows):
        values[index] = row.value
        print(max(values))
    for row in rows:
        stats.values = row.values
        print(max(stats.values))
    for row in rows:
        heapq.heappush(heap, row.value)
        print(max(heap))


class Tracker:
    def run(self, rows):
        for row in rows:
            self.push(row)
            print(max(self.values))

    def report(self, rows):
        for row in rows:
            print(row.value / max(self.values))  # expect: invariant-work-in-loop


def charge(accounts, fee, floor):
    for account in accounts:
        account.balance -= fee
        if sum(a.balance for a in accounts) < floor:  # expect: nested-loop
            break


def rank(users):
    for user in users:
        user.rank = user.score / max(u.score for u in users)  # expect: invariant-work-in-loop


def poll(path):
    while True:
        frame = pd.read_csv(path)
        print(frame)
        time.sleep(5)


def fresh_copies(blob, names):
    for name in names:
        config = pickle.loads(blob)
        config.name = name
        yield config


def through_closure(xs, limit):
    best = [0]

    def keep(x):
        best.append(x)

    for x in xs:
        keep(x)
        if max(best) > limit:
            break

def own_copy_with_the_row(rows, blob):
    for row in rows:
        state = pickle.loads(blob)
        state.add(row)
        print(state)

def withdraw_and_share(accounts, fee):
    for account in accounts:
        account.withdraw(fee)
        print(account.balance / sum(a.balance for a in accounts))  # expect: nested-loop


def longest_first(names):
    for name in names:
        print(name.strip(), max(names))  # expect: invariant-work-in-loop

def same_file_for_every_name(path, names):
    for name in names:
        frame = pd.read_csv(path)  # expect: invariant-work-in-loop
        print(frame[name])


def same_settings_for_every_name(raw, names):
    for name in names:
        print(loads(raw)[name], raw.strip())  # expect: invariant-work-in-loop


def same_yaml_for_every_name(raw, names):
    for name in names:
        print(yaml.load(raw, Loader=yaml.SafeLoader)[name])  # expect: invariant-work-in-loop


def fill_and_total(rows, cell):
    for row in rows:
        row.cells.append(cell)
        print(sum(len(r.cells) for r in rows))  # expect: nested-loop


def every_sheet(path, sheets):
    for sheet in sheets:
        print(pd.read_excel(path, sheet_name=sheet))
