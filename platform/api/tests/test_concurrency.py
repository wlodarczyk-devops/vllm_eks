"""Local async tests using asyncio.run; no pytest async plugin or server needed.

Run timeout/cancellation cases individually after recording learner predictions.
"""

import asyncio

import httpx
import pytest

from ai_platform_api.domain import WorkloadState
from ai_platform_api.http_adapter import get_workload_state
from ai_platform_api.poller import poll_workloads


@pytest.mark.parametrize("limit", [1, 2, 4])
def test_concurrency_limit(limit):
    async def scenario():
        active = 0
        peak = 0
        full = asyncio.Event()
        release = asyncio.Event()

        async def status(workload_id):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == limit:
                full.set()
            try:
                await release.wait()
                return WorkloadState.RUNNING
            finally:
                active -= 1

        ids = [str(i) for i in range(8)]
        batch = asyncio.create_task(poll_workloads(ids, status, concurrency=limit))
        await full.wait()
        assert active == limit
        release.set()
        assert await batch == dict.fromkeys(ids, WorkloadState.RUNNING)
        assert peak == limit
        assert active == 0

    asyncio.run(scenario())


def test_empty_batch():
    async def status(workload_id):
        pytest.fail("empty batch must not call the adapter")

    assert asyncio.run(poll_workloads([], status)) == {}


@pytest.mark.parametrize("options", [{"concurrency": 0}, {"timeout": 0}])
def test_invalid_poll_settings(options):
    async def status(workload_id):
        pytest.fail("invalid settings must fail before I/O")

    with pytest.raises(ValueError):
        asyncio.run(poll_workloads(["A"], status, **options))


@pytest.mark.parametrize("code", [429, 503])
def test_transient_status_retry(code, monkeypatch):
    attempts = 0
    delay_ranges = []

    def choose_delay(low, high):
        delay_ranges.append((low, high))
        return 0  # Record the proposed wait without slowing the test down.

    monkeypatch.setattr("ai_platform_api.http_adapter.random.uniform", choose_delay)

    async def handler(request):
        nonlocal attempts
        attempts += 1
        return httpx.Response(code if attempts < 3 else 200, json={"state": "READY"})

    async def scenario():
        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            async def status(workload_id):
                return await get_workload_state(client, workload_id)

            # Exercise the adapter through the poller, including its shared budget.
            return await poll_workloads(["A"], status)

    assert asyncio.run(scenario()) == {"A": WorkloadState.READY}
    assert attempts == 3
    assert delay_ranges == [(0.05, 0.1), (0.1, 0.2)]


@pytest.mark.parametrize("code,expected_attempts", [
    (503, 3), (429, 3), (400, 1), (422, 1), (401, 1), (500, 1),
])
def test_http_error_retry_budget(code, expected_attempts):
    attempts = 0

    async def handler(request):
        nonlocal attempts
        attempts += 1
        return httpx.Response(code)

    async def scenario():
        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            with pytest.raises(httpx.HTTPStatusError):
                await get_workload_state(client, "A", backoff=0)

    asyncio.run(scenario())
    assert attempts == expected_attempts


def test_connection_error_retry():
    attempts = 0

    async def handler(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("injected connection failure", request=request)
        return httpx.Response(200, json={"state": "RUNNING"})

    async def scenario():
        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            assert await get_workload_state(client, "A", backoff=0) == WorkloadState.RUNNING

    asyncio.run(scenario())
    assert attempts == 2


@pytest.mark.parametrize("payload", [{"state": "INVALID"}, {}, "invalid-json"])
def test_invalid_payload_is_not_retried(payload):
    attempts = 0

    async def handler(request):
        nonlocal attempts
        attempts += 1
        if payload == "invalid-json":
            return httpx.Response(200, content=b"not json")
        return httpx.Response(200, json=payload)

    async def scenario():
        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            with pytest.raises((ValueError, KeyError)):
                await get_workload_state(client, "A")

    asyncio.run(scenario())
    assert attempts == 1


def test_timeout_releases_slot_and_queued_work_runs():
    async def scenario():
        started = []
        cleaned = []

        async def status(workload_id):
            started.append(workload_id)
            try:
                if workload_id == "slow":
                    await asyncio.Event().wait()
                return WorkloadState.READY
            finally:
                cleaned.append(workload_id)

        result = await poll_workloads(
            ["slow", "fast"], status, concurrency=1, timeout=0.02,
        )
        assert result == {"slow": None, "fast": WorkloadState.READY}
        assert started == cleaned == ["slow", "fast"]

    asyncio.run(scenario())


def test_cancellation_cleans_active_and_waiting_tasks():
    async def scenario():
        started = []
        cleaned = []
        entered = asyncio.Event()
        baseline = asyncio.all_tasks()

        async def status(workload_id):
            started.append(workload_id)
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.append(workload_id)

        batch = asyncio.create_task(poll_workloads(["A", "B", "C"], status, concurrency=1))
        await entered.wait()
        batch.cancel()
        with pytest.raises(asyncio.CancelledError):
            await batch
        assert started == cleaned == ["A"]
        assert asyncio.all_tasks() == baseline

    asyncio.run(scenario())


def test_timeout_covers_retry_backoff():
    async def scenario():
        attempts = 0

        async def handler(request):
            nonlocal attempts
            attempts += 1
            return httpx.Response(503)

        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            async def status(workload_id):
                return await get_workload_state(client, workload_id, backoff=1.0)

            result = await poll_workloads(
                ["A"], status, timeout=0.02,
            )
        assert result == {"A": None}
        assert attempts == 1

    asyncio.run(scenario())


def test_cancellation_during_retry_backoff(monkeypatch):
    async def scenario():
        attempts = 0
        backing_off = asyncio.Event()
        baseline = asyncio.all_tasks()

        def long_delay(low, high):
            backing_off.set()
            return 60.0  # Parent cancels the real sleep as soon as it starts.

        monkeypatch.setattr("ai_platform_api.http_adapter.random.uniform", long_delay)

        async def handler(request):
            nonlocal attempts
            attempts += 1
            return httpx.Response(503)

        async with httpx.AsyncClient(
            base_url="https://workloads.test", transport=httpx.MockTransport(handler)
        ) as client:
            async def status(workload_id):
                return await get_workload_state(client, workload_id)

            batch = asyncio.create_task(poll_workloads(
                ["A", "B"], status, concurrency=1,
            ))
            await backing_off.wait()
            batch.cancel()
            with pytest.raises(asyncio.CancelledError):
                await batch
        assert attempts == 1
        assert asyncio.all_tasks() == baseline

    asyncio.run(scenario())
