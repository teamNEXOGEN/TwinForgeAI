"""Latency/throughput check: python scripts/load_test.py --requests 500 --concurrency 20"""
import argparse
import asyncio
import statistics
import time

import httpx


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--requests", type=int, default=300)
    ap.add_argument("--concurrency", type=int, default=20)
    a = ap.parse_args()
    paths = ["/api/state", "/api/forecast", "/api/recommendation", "/api/components"]
    lat, errors, sem = [], 0, asyncio.Semaphore(a.concurrency)
    async with httpx.AsyncClient(base_url=a.base, timeout=10) as c:
        async def one(i):
            nonlocal errors
            async with sem:
                t = time.perf_counter()
                try:
                    r = await c.get(paths[i % len(paths)]); errors += r.status_code != 200
                except httpx.HTTPError:
                    errors += 1
                lat.append((time.perf_counter() - t) * 1000)
        t0 = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(a.requests)))
        wall = time.perf_counter() - t0
    lat.sort()
    print(f"{a.requests} requests, {a.concurrency} concurrent, {wall:.2f}s -> {a.requests / wall:.0f} req/s, errors={errors}")
    print(f"latency ms: mean={statistics.mean(lat):.1f} p50={lat[len(lat) // 2]:.1f} p95={lat[int(len(lat) * .95)]:.1f} max={lat[-1]:.1f}")


asyncio.run(main())
