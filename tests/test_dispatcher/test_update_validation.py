from __future__ import annotations

import pytest
from pydantic import ValidationError

from litegram import Dispatcher
from litegram.dispatcher.event.bases import UNHANDLED
from litegram.dispatcher.event.handler import FilterObject
from litegram.filters import and_f
from litegram.filters.callback_data import CallbackData
from litegram.test import BotTestEnvironment
from litegram.webhook.litestar_server import SimpleRequestHandler, webhook_handler


async def test_root_and_nested_filters():
    dp = Dispatcher()
    dp.update.filter(lambda update: {"source": "root"} if update.message.text == "allow" else False)

    @dp.message(and_f(lambda message, source: {"key": source}, lambda message, key: key == "root"))
    async def matched(message, key):
        return key

    async with BotTestEnvironment(dp) as env:
        assert await env.user(1).send("deny") is UNHANDLED
        assert await env.user(1).send("allow") == "root"


async def test_reject_coroutine_as_filter_result():
    async def denied():
        return False

    with pytest.raises(TypeError, match="awaitable"):
        await FilterObject(lambda event: denied()).call(True)


def test_ambiguous_callback():
    class Entry(CallbackData, prefix="record", sep="--"):
        first: str
        second: str

    with pytest.raises(ValueError, match="ambiguous"):
        Entry(first="x-", second="y").pack()
    valid = Entry(first="x", second="y-")
    assert Entry.unpack(valid.pack()) == valid


@pytest.mark.parametrize("event", ["message", "edited_message", "business_message", "edited_business_message"])
@pytest.mark.parametrize("key_on_sender", [True, False])
async def test_sender_chat_fsm(bot, event, key_on_sender):
    dp = Dispatcher(fsm_key_on_sender_chat=key_on_sender)

    @dp.observers[event]()
    async def matched(message, state, event_context):
        assert event_context.sender_chat.id == -70
        assert event_context.user_id == 1
        return state.key.user_id

    result = await dp.feed_raw_update(
        bot,
        {
            "update_id": 7,
            event: {
                "date": 123,
                "message_id": 1,
                "chat": {"type": "supergroup", "id": -5},
                "from": {"id": 1, "first_name": "Admin", "is_bot": False},
                "sender_chat": {"id": -70, "type": "channel"},
            },
        },
    )
    assert result == (-70 if key_on_sender else 1)


@pytest.mark.parametrize("background", [True, False])
@pytest.mark.parametrize("native", [True, False])
async def test_webhook_invalid_update(bot, caplog, background, native):
    dp = Dispatcher()
    seen = []
    raw = {"update_id": 7, "message": {"text": "sensitive input"}}

    class Request:
        headers = {}

        async def json(self):
            return raw

    @dp.errors()
    async def error(event):
        seen.append(event)

    if native:
        response = await webhook_handler(raw, Request(), dp, bot, handle_in_background=background)
    else:
        response = await SimpleRequestHandler(dp, bot, handle_in_background=background).handle(Request())
    if background:
        await response.background()
    else:
        assert response == {}
    assert len(seen) == 1
    assert isinstance(seen[0].exception, ValidationError)
    assert seen[0].update.update_id == 7 and seen[0].update.message is None
    assert "sensitive input" not in caplog.text
    assert caplog.text.count("validation errors") == 1


async def test_guest_context_uses_separate_storage(bot):
    from litegram.fsm.storage.base import DefaultKeyBuilder
    from litegram.fsm.strategy import FSMStrategy

    dp = Dispatcher(fsm_strategy=FSMStrategy.USER_IN_TOPIC)

    @dp.message()
    async def regular(message, state):
        await state.set_state("private")
        return state.key

    @dp.guest_message()
    async def guest(message, state, raw_state):
        assert raw_state is None
        return state.key

    fields = {
        "date": 123,
        "message_id": 1,
        "chat": {"type": "supergroup", "id": -5},
        "from": {"id": 1, "first_name": "Sam", "is_bot": False},
        "message_thread_id": 7,
        "is_topic_message": True,
    }
    regular_key = await dp.feed_raw_update(bot, {"update_id": 1, "message": fields})
    guest_key = await dp.feed_raw_update(bot, {"update_id": 2, "guest_message": fields})
    assert DefaultKeyBuilder().build(regular_key) == "fsm:-5:7:1"
    assert DefaultKeyBuilder().build(guest_key) == "fsm:guest:-5:7:1"
    assert DefaultKeyBuilder(with_guest=False).build(guest_key) == "fsm:-5:7:1"


async def test_positional_only_event_does_not_hide_injected_context(bot):
    async def check(event, /, bot):
        return bot.id

    assert await FilterObject(check).call(True, bot=bot) == bot.id
