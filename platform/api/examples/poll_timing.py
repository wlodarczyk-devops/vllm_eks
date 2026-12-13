"""Run from platform/api: .venv/bin/python examples/poll_timing.py."""

import asyncio
from time import perf_counter

from ai_platform_api.domain import WorkloadState
from ai_platform_api.poller import poll_workloads


async def simulated_status(workload_id: str) -> WorkloadState:
    # Pretend that an HTTP request takes 50 milliseconds.
    await asyncio.sleep(0.05)
    return WorkloadState.RUNNING


async def main() -> None:
    workload_ids = [f"demo-{i}" for i in range(12)]
    for limit in (1, 4):
        started = perf_counter()
        results = await poll_workloads(
            workload_ids, simulated_status,
            concurrency=limit, timeout=5.0,
        )
        elapsed = perf_counter() - started
        assert len(results) == 12
        assert all(state == WorkloadState.RUNNING for state in results.values())
        print(f"calls=12 delay=0.05s limit={limit} elapsed={elapsed:.4f}s")


if __name__ == "__main__":
    asyncio.run(main())
