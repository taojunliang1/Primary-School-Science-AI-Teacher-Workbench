"""Keep streaming proxies active while retaining cancellation of the underlying task."""
import asyncio
from contextlib import suppress


async def with_heartbeats(source, interval=15):
    iterator = source.__aiter__()
    pending = None
    try:
        while True:
            if pending is None:
                pending = asyncio.create_task(anext(iterator))
            done, _ = await asyncio.wait({pending}, timeout=interval)
            if not done:
                yield {"type": "heartbeat"}
                continue
            finished, pending = pending, None
            try:
                event = finished.result()
            except StopAsyncIteration:
                pending = None
                break
            pending = None
            yield event
    finally:
        if pending is not None:
            pending.cancel()
            with suppress(asyncio.CancelledError):
                await pending
        await iterator.aclose()
