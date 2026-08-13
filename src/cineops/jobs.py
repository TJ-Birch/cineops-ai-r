from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class InlineJobRunner:
    """Development runner; replace with a Redis worker without changing callers."""

    async def enqueue(self, job: Callable[[], Awaitable[T]]) -> T:
        return await job()

