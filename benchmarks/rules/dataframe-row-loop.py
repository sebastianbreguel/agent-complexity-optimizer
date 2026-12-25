"""Total price of every line of an order."""

import pandas as pd

N = 40000


def make_input(n):
    return (pd.DataFrame({"price": [index % 97 for index in range(n)], "quantity": [index % 7 for index in range(n)]}),)


def before(lines):
    totals = []
    for _, line in lines.iterrows():
        totals.append(int(line["price"] * line["quantity"]))
    return totals


def after(lines):
    return (lines["price"] * lines["quantity"]).tolist()
