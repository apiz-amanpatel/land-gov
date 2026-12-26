"""Simple concurrent latency benchmark for GET /api/v1/parcels?bbox=..."""

import asyncio
import statistics
import time

import httpx

BASE_URL = "http://localhost:8000"
BBOX = "75.79,22.63,75.81,22.65"
CONCURRENCY = 50


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "policy@demo.in", "password": "Demo@12345"},
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        async def one_req() -> float:
            t0 = time.perf_counter()
            r = await client.get(f"/api/v1/parcels?bbox={BBOX}", headers=headers)
            r.raise_for_status()
            return (time.perf_counter() - t0) * 1000.0

        latencies = await asyncio.gather(*(one_req() for _ in range(CONCURRENCY)))
        latencies.sort()
        p95_idx = max(0, int(len(latencies) * 0.95) - 1)
        print(
            f"n={CONCURRENCY} min={latencies[0]:.1f}ms "
            f"median={statistics.median(latencies):.1f}ms "
            f"p95={latencies[p95_idx]:.1f}ms max={latencies[-1]:.1f}ms"
        )


if __name__ == "__main__":
    asyncio.run(main())
