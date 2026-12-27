from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from litegram.methods import GetMe
from litegram.test import bot_profile
from litegram.types import BotFullInfo

if TYPE_CHECKING:
    from tests.mocked_bot import MockedBot


class TestGetMe:
    @pytest.mark.anyio
    async def test_bot_method(self, bot: MockedBot):
        prepare_result = bot.add_result_for(GetMe, ok=True, result=bot_profile(id=42, first_name="Test"))
        response: BotFullInfo = await bot.get_me()
        bot.get_request()
        assert response == prepare_result.result

    @pytest.mark.anyio
    async def test_me_property(self, bot: MockedBot):
        response: BotFullInfo = await bot.me()
        assert isinstance(response, BotFullInfo)
        assert response == bot._me
