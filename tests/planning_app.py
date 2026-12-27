"""The real app with a fake model. An idea with "CRASH" makes the model client fail and quote it."""

from contextlib import asynccontextmanager

from plans import GOOD, FakeLLM
from reviewer_zero.api.main import app

__all__ = ["app"]


class Model(FakeLLM):
    def structured(self, role, schema, system, user, budget, max_tokens=4000):
        if "CRASH" in user:
            raise ValueError(f"could not use {user}")
        return super().structured(role, schema, system, user, budget, max_tokens)


real = app.router.lifespan_context


@asynccontextmanager
async def lifespan(app):
    async with real(app) as state:
        app.state.llm = Model([GOOD] * 9)
        yield state


app.router.lifespan_context = lifespan
