"""Read status from a toy workload HTTP API; no Kubernetes SDK or blocking I/O."""

import asyncio
import random
from urllib.parse import quote

import httpx

from ai_platform_api.domain import WorkloadState


async def get_workload_state(
    client: httpx.AsyncClient,
    workload_id: str,
    *,
    max_attempts: int = 3,
    backoff: float = 0.1,
) -> WorkloadState:
    """Retry only connection errors, HTTP timeouts, 429 and 503 on this GET.

    max_attempts includes the initial request. The caller owns/reuses the client.
    Use poll_workloads for a total deadline across attempts and backoff; HTTPX's
    per-operation timeout alone is not a total request deadline.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    if backoff < 0:
        raise ValueError("backoff must be nonnegative")

    path = f"/v1/workloads/{quote(workload_id, safe='')}"
    attempt = 0
    delay = min(backoff, 5.0)

    while True:
        attempt += 1
        try:
            response = await client.get(path, timeout=5.0)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in (429, 503):
                raise
            if attempt >= max_attempts:
                raise
        except (httpx.ConnectError, httpx.TimeoutException):
            if attempt >= max_attempts:
                raise
        else:
            # Parsing stays outside the retry handlers: invalid data must fail.
            return WorkloadState(response.json()["state"])

        # Wait a random amount, then double the next wait, up to five seconds.
        await asyncio.sleep(random.uniform(delay / 2, delay))
        delay = min(delay * 2, 5.0)
