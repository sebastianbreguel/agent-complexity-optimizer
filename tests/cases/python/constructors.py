"""Connections, clients and pools: one for all the items, or one per item."""

import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import boto3
import requests
from django.db.models.signals import post_save


def one_per_item(rows, urls, path, load):
    for row in rows:
        connection = sqlite3.connect(path)  # expect: construct-in-loop
        connection.execute("insert into t values (?)", row)  # expect: io-or-query-in-loop
        s3 = boto3.client("s3")  # expect: construct-in-loop
        s3.upload_file(row.path, "bucket", row.key)
    for url in urls:
        session = requests.Session()  # expect: construct-in-loop
        print(session)
        asyncio.run(load(url))  # expect: construct-in-loop
        with ThreadPoolExecutor() as pool:  # expect: construct-in-loop
            print(pool)


def one_per_database(paths, regions):
    for path in paths:
        print(sqlite3.connect(path))
    for region in regions:
        print(boto3.client("s3", region_name=region))


def one_for_all(rows, path):
    connection = sqlite3.connect(path)
    for row in rows:
        signal.connect(row)
        post_save.connect(notify)
        print(connection, row)


def commits(rows, session, connection):
    for row in rows:
        session.add(row)
        session.commit()  # expect: io-or-query-in-loop
    for user in rows:
        user.active = False
        user.save()  # expect: io-or-query-in-loop
        if user.orders.filter(status="open"):  # expect: io-or-query-in-loop
            print(user)
        user.avatar.save("avatar.png")
    session.commit()
