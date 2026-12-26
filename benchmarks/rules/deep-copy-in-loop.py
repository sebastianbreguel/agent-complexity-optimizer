"""One configuration per variant, where only the name changes."""

import copy

N = 2000


def make_input(n):
    base = {"name": "", "retries": 3, "headers": {"accept": "json"}, "steps": [{"id": step, "tags": ["a", "b"]} for step in range(20)]}
    return base, [f"variant {index}" for index in range(n)]


def before(base, names):
    configs = []
    for name in names:
        config = copy.deepcopy(base)
        config["name"] = name
        configs.append(config)
    return configs


def after(base, names):
    return [{**base, "name": name} for name in names]
