"""Load the users of a list of ids. SQLite in memory: a networked database adds a round trip to every query of `before`."""

import sqlite3

N = 20000
BATCH_SIZE = 500


def make_input(n):
    connection = sqlite3.connect(":memory:")
    connection.execute("create table users (id integer primary key, name text)")
    connection.executemany("insert into users values (?, ?)", [(index, f"user {index}") for index in range(n)])
    return connection, [(index * 7) % (n + 1) for index in range(n)]


def before(connection, ids):
    names = []
    for user_id in ids:
        row = connection.execute("select name from users where id = ?", (user_id,)).fetchone()
        names.append(row[0] if row else None)
    return names


def after(connection, ids):
    name_by_id = {}
    for batch in (ids[start : start + BATCH_SIZE] for start in range(0, len(ids), BATCH_SIZE)):
        slots = ",".join("?" * len(batch))
        name_by_id.update(connection.execute(f"select id, name from users where id in ({slots})", batch))
    return [name_by_id.get(user_id) for user_id in ids]
