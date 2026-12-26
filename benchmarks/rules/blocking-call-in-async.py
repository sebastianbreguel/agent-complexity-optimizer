"""Requests that arrive together, each one waiting 2 ms on a synchronous call."""

import asyncio
import time

N = 200


def make_input(n):
    return (list(range(n)),)


async def blocking_handler(request):
    time.sleep(0.002)
    return request * 2


async def threaded_handler(request):
    await asyncio.to_thread(time.sleep, 0.002)
    return request * 2


async def serve(handler, requests):
    return await asyncio.gather(*map(handler, requests))


def before(requests):
    return asyncio.run(serve(blocking_handler, requests))


def after(requests):
    return asyncio.run(serve(threaded_handler, requests))
