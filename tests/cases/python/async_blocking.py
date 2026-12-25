"""Calls that stop the event loop, and the ones that don't."""

import asyncio
import subprocess
import time
from time import sleep
from time import sleep as pause

import requests

from .requests import get


async def handler(url):
    time.sleep(1)  # expect: blocking-call-in-async
    page = requests.get(url)  # expect: blocking-call-in-async
    subprocess.run(["ls"])  # expect: blocking-call-in-async
    sleep(1)  # expect: blocking-call-in-async
    pause(1)  # expect: blocking-call-in-async
    return page


async def friendly(url):
    await asyncio.sleep(1)
    get(url)  # this package's own, not the library's
    await asyncio.to_thread(time.sleep, 1)
    loop = asyncio.get_running_loop()
    page = await loop.run_in_executor(None, lambda: requests.get(url))

    def in_a_thread():
        time.sleep(1)

    await asyncio.to_thread(in_a_thread)
    return page


def worker(url):
    time.sleep(1)
    return requests.get(url)
