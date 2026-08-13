import asyncio

from cineops.jobs import InlineJobRunner


def test_inline_job_runner() -> None:
    async def work() -> str:
        return "complete"

    result = asyncio.run(InlineJobRunner().enqueue(work))
    assert result == "complete"

