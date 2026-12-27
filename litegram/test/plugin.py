"""Opt-in pytest fixtures. Load with pytest_plugins = ("litegram.test.plugin",)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import pytest_asyncio

from litegram import Dispatcher

from .environment import BotTestEnvironment
from .session import Blueprint

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from .environment import Actor


@pytest.fixture
def bot_blueprint() -> Blueprint:
    return Blueprint()


@pytest.fixture
def bot_dispatcher() -> Dispatcher:
    return Dispatcher()


@pytest_asyncio.fixture
async def bot_env(bot_dispatcher: Dispatcher, bot_blueprint: Blueprint) -> AsyncIterator[BotTestEnvironment]:
    async with BotTestEnvironment(bot_dispatcher, blueprint=bot_blueprint) as env:
        yield env


@pytest.fixture
def bot_user(bot_env: BotTestEnvironment) -> Actor:
    return bot_env.user(1)
