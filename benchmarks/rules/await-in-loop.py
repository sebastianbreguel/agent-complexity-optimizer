"""Fetch every page from a service that takes 1 ms to answer, at most 20 requests at once."""

import asyncio

N = 400
CONCURRENT_REQUESTS = 20


def make_input(n):
    return ([f"/pages/{index}" for index in range(n)],)


async def load_page(url):
    await asyncio.sleep(0.001)
    return url.upper()


async def one_by_one(urls):
    pages = []
    for url in urls:
        pages.append(await load_page(url))
    return pages


async def together(urls):
    limit = asyncio.Semaphore(CONCURRENT_REQUESTS)

    async def limited_load(url):
        async with limit:
            return await load_page(url)

    return await asyncio.gather(*map(limited_load, urls))


def before(urls):
    return asyncio.run(one_by_one(urls))


def after(urls):
    return asyncio.run(together(urls))
