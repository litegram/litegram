from __future__ import annotations

import inspect
from datetime import UTC, datetime
from pathlib import Path
from traceback import format_exception
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import ValidationError
from scripts.api_tool.gen import config_key
from scripts.api_tool.model import Schema

from litegram import Bot, methods, types
from litegram.__meta__ import __api_version__
from litegram.enums import CallbackQueryMode, ParseMode, TopicIconColor
from litegram.exceptions import TelegramNetworkError
from litegram.test import bot_profile
from litegram.utils.formatting import BankCardNumber, DateTime, Text, TonAddress


def test_schema_matches_public_api():
    root = Path(__file__).resolve().parents[2]
    schema = Schema.load(root / ".api/schema.json")
    assert schema.version == __api_version__ == (root / ".apiversion").read_text().strip()
    for spec in schema.all_objects():
        module = methods if spec.category == "methods" else types
        cls = getattr(module, config_key(spec.name))
        names = {field.alias or name for name, field in getattr(cls, "model_fields", {}).items()}
        expected = {field.name for field in spec.annotations}
        assert expected <= names, spec.name
        if module is methods:
            assert cls.__api_method__ == spec.name
            assert expected <= set(inspect.signature(getattr(Bot, spec.module_name)).parameters), spec.name


async def test_bot_profile_and_settings(httpx_mock):
    profile = bot_profile(id=123, username="Bot", active_usernames=["BOT", "Other", "other"])
    httpx_mock.add_response(json={"ok": True, "result": profile.model_dump()})
    httpx_mock.add_response(json={"ok": True, "result": True})
    httpx_mock.add_response(json={"ok": True, "result": {**profile.model_dump(), "has_topic_sidebar": True}})
    async with Bot("123:test") as bot:
        assert await bot.usernames() == ("Bot", "Other")
        me = await bot.me()
        assert isinstance(me, types.BotFullInfo)
        assert me.bot is bot
        assert me.full_name == "Test"
        assert me.mention_html() == '<a href="tg://user?id=123">Test</a>'
        assert me.mention_markdown("Name") == "[Name](tg://user?id=123)"
        assert await bot.set_my_settings(
            supports_inline_queries=False,
            inline_query_placeholder="",
            inline_feedback_share_denominator=0,
            has_topic_sidebar=True,
            callback_query_mode=CallbackQueryMode.AUTO,
            request_timeout=9,
        )
        assert (await bot.me()).has_topic_sidebar
    first, request, last = httpx_mock.get_requests()
    assert first.url.path == last.url.path == "/bot123:test/getMe"
    assert request.url.path.endswith("/setMySettings")
    assert request.extensions["timeout"]["read"] == 9
    assert parse_qs(request.content.decode(), keep_blank_values=True) == {
        "supports_inline_queries": ["false"],
        "inline_query_placeholder": [""],
        "inline_feedback_share_denominator": ["0"],
        "has_topic_sidebar": ["true"],
        "callback_query_mode": ["auto"],
    }


def test_inviter():
    access = types.WriteAccessAllowed.model_validate({"inviter": {"id": 7, "first_name": "Ada", "is_bot": False}})
    assert isinstance(access.inviter, types.User)
    assert access.inviter.id == 7
    assert "can_join_groups" not in types.User.model_fields


def test_nested_quotes_and_copy():
    block = {"type": "paragraph", "text": [{"type": "bold", "text": "Hello"}]}
    for _ in range(10):
        block = {"type": "expandable_blockquote", "blocks": [block], "credit": "Source"}
    rich = types.RichMessage.model_validate({"blocks": [block]})
    assert isinstance(rich.blocks[0], types.RichBlockExpandableBlockQuotation)
    incoming = rich.to_input()
    assert incoming.blocks
    assert isinstance(incoming.blocks[0], types.InputRichBlockExpandableBlockQuotation)
    assert incoming.model_dump(mode="json", exclude_none=True) == {"blocks": [block]}
    with pytest.raises(ValidationError):
        types.InputRichBlockExpandableBlockQuotation.model_validate({"text": "old"})
    photo = {"file_id": "id", "file_unique_id": "unique", "width": 1, "height": 1}
    rich = types.RichMessage.model_validate({"blocks": [{"type": "photo", "photo": [photo], "has_spoiler": True}]})
    blocks = rich.to_input().blocks
    assert blocks and isinstance(blocks[0], types.InputRichBlockPhoto)
    assert blocks[0].photo.media == "id"
    assert blocks[0].photo.has_spoiler


def test_entities():
    dt = DateTime("date", unix_time=datetime.fromtimestamp(42, UTC), date_time_format="r")
    assert dt.as_html() == '<tg-time unix="42" format="r">date</tg-time>'
    assert dt.as_markdown() == "![date](tg://time?unix=42&format=r)"
    text, entities = Text(dt, BankCardNumber("123"), TonAddress("EQ")).render()
    assert [entity.type for entity in entities] == ["date_time", "bank_card_number", "ton_address"]
    assert Text.from_entities(text, entities).render() == (text, entities)
    assert str(ParseMode.HTML) == "HTML"
    assert str(TopicIconColor.BLUE) == str(TopicIconColor.BLUE.value)


async def test_token_hidden_in_tracebacks(httpx_mock):
    async with Bot("123:private-token") as bot:
        httpx_mock.add_exception(httpx.ConnectError(f"failed for {bot.token}"))
        with pytest.raises(TelegramNetworkError) as request:
            await bot.get_me()
        httpx_mock.add_response(status_code=404)
        with pytest.raises(httpx.HTTPStatusError) as download:
            await bot.download_file("file.jpg")
        for error in [request.value, download.value]:
            assert bot.token not in "".join(format_exception(error))
            assert "123:***" in str(error)
