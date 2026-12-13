"""Poll a finite batch once, limiting active I/O and owning all child tasks."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

from ai_platform_api.domain import WorkloadState


async def poll_workloads(
    workload_ids: Sequence[str],
    get_state: Callable[[str], Awaitable[WorkloadState]],
    *,
    concurrency: int = 4,
    timeout: float = 5.0,
) -> dict[str, WorkloadState | None]:
    """Return states, using None for a timed-out workload.

    Queue wait is outside the timeout. Once admitted, the timeout covers the
    entire get_state call, including any retries. Other errors fail the batch.
    Cancelling this coroutine cancels and awaits its children through TaskGroup.
    The callback must use cooperative async I/O and propagate cancellation.
    """
    if concurrency < 1:
        raise ValueError("concurrency must be at least one")
    if timeout <= 0:
        raise ValueError("timeout must be positive")

    semaphore = asyncio.Semaphore(concurrency)
    results: dict[str, WorkloadState | None] = {}

    async def poll_one(workload_id: str) -> None:
        # Wait for a free slot before starting this workload's timeout.
        async with semaphore:
            try:
                async with asyncio.timeout(timeout):
                    results[workload_id] = await get_state(workload_id)
            except TimeoutError:
                results[workload_id] = None

    # Keep the tasks together so completion and cancellation are handled together.
    async with asyncio.TaskGroup() as group:
        for workload_id in workload_ids:
            group.create_task(poll_one(workload_id))

    return results
