from __future__ import annotations

import pytest

from litegram import Dispatcher, Router
from litegram.dispatcher.event.bases import UNHANDLED
from litegram.exceptions import TelegramBadRequest
from litegram.filters import Command, CommandStart
from litegram.methods import AnswerCallbackQuery, GetMe, GetWebhookInfo, SendMessage, SetMySettings
from litegram.test import Blueprint, BotTestEnvironment, bot_profile
from litegram.types import (
    Chat,
    ChatMemberMember,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichBlockParagraph,
    InputRichMessage,
    Update,
    User,
)
from litegram.utils.deep_linking import create_start_link


async def test_real_dispatcher_and_inline_callback():
    dp = Dispatcher()
    router = Router()
    dp.include_router(router)
    button = InlineKeyboardButton(text="Continue", callback_data="next")

    @router.message(CommandStart())
    async def start(message, command, state):
        await state.update_data(args=command.args)
        return message.answer("Hello", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))

    @router.callback_query()
    async def click(query, state):
        assert (await state.get_data())["args"] == "test"
        assert query.inline_message_id and not query.message
        return query.answer("OK")

    async with BotTestEnvironment(dp) as env:
        actor = env.user(23)
        assert await env.bot.set_my_settings(callback_query_mode="inline", has_topics_enabled=True)
        assert (await env.bot.me()).has_topics_enabled
        message = await actor.follow_deep_link(await create_start_link(env.bot, "test"))
        assert [m.text for m in env.messages(23)] == ["/start test", "Hello"]
        assert message.bot is env.bot
        assert env.handler is start and env.router is router
        assert await actor.click(message.reply_markup.inline_keyboard[0][0])
        assert env.handler is click
        assert [type(call) for call in env.calls] == [SetMySettings, GetMe, SendMessage, AnswerCallbackQuery]
    assert not dp.message.middleware


async def test_blueprint_and_message_lifecycle():
    user = User(id=23, first_name="Sam", is_bot=False)
    blueprint = Blueprint(
        users=[user],
        chats=[Chat(id=-1, type="supergroup")],
        members={(-1, 23): ChatMemberMember(user=user)},
        files={"docs/test": b"bytes"},
        profile=bot_profile(active_usernames=["other_bot", "TEST_BOT"]),
    )
    async with BotTestEnvironment(blueprint=blueprint) as env:

        @env.dispatcher.message(Command("test"))
        async def handler(message):
            return await message.reply("Welcome")

        @env.dispatcher.callback_query()
        async def click(query):
            return query.message.text

        actor = env.user(23, chat_id=-1)
        assert await actor.send("/test@another_bot") is UNHANDLED
        message = await actor.send("/test@Other_Bot")
        assert message.chat.id == -1
        assert message.text == "Welcome"
        assert await actor.click("test") == "Welcome"
        env.advance(3)
        edited = await message.edit_text("edited")
        assert edited.edit_date == blueprint.timestamp + 3
        assert env.messages(-1)[-1].text == "edited"
        await edited.delete()
        with pytest.raises(TelegramBadRequest):
            await edited.delete()
        assert (await env.bot.get_chat_member(chat_id=-1, user_id=23)).user.id == 23
        file = await env.bot.download("docs/test", chunk_size=2)
        assert file and file.read() == b"bytes"
        await env.bot.set_my_name(name="New")
        assert (await env.bot.me()).first_name == "New"
    assert BotTestEnvironment(blueprint=blueprint).messages(-1) == ()
    assert blueprint.profile.first_name == "Test"


async def test_arbitrary_updates_and_overrides():
    async with BotTestEnvironment() as env:

        @env.dispatcher.widget_query()
        async def widget(query):
            return query.answer(data="ok")

        payload = {
            "id": "q",
            "chat_instance": "a",
            "from": {"id": 1, "first_name": "Sam", "is_bot": False},
            "type": {"type": "data"},
            "data": "x",
        }
        assert await env.feed(widget_query=payload)
        assert env.calls[-1].widget_query_id == "q"
        update = Update.model_validate({"update_id": 42, "widget_query": payload})
        assert await env.feed(update)
        with pytest.raises(NotImplementedError, match="GetWebhookInfo"):
            await env.bot.get_webhook_info()

        async def respond(method):
            return {"url": "", "has_custom_certificate": False, "pending_update_count": 0}

        env.on(GetWebhookInfo, respond)
        assert (await env.bot.get_webhook_info()).pending_update_count == 0
        env.on(GetWebhookInfo, RuntimeError("test"))
        with pytest.raises(RuntimeError, match="test"):
            await env.bot.get_webhook_info()
        with pytest.raises(ValueError):
            await env.feed()
        with pytest.raises(ValueError):
            await env.feed(update, widget_query=payload)
        with pytest.raises(ValueError):
            await env.user(1).follow_deep_link("https://t.me/example")
        with pytest.raises(ValueError):
            await env.user(1).click(InlineKeyboardButton(text="url", url="https://example.org"))
        widget_message = await env.bot.send_widget(chat_id=1, html="<b>Test</b>", message_thread_id=7)
        assert widget_message.widget is not None
        assert widget_message.widget.html == "<b>Test</b>"
        assert widget_message.message_thread_id == 7
        rich = await widget_message.answer_rich(InputRichMessage(blocks=[InputRichBlockParagraph(text="rich")]))
        assert rich.rich_message and rich.rich_message.blocks[0].model_dump()["text"] == "rich"
        with pytest.raises(NotImplementedError, match="structured blocks"):
            await widget_message.answer_rich(InputRichMessage(html="<b>hello</b>"))


pytest_plugins = ("litegram.test.plugin",)


async def test_pytest_plugin(bot_env, bot_user, bot_dispatcher):
    @bot_dispatcher.message()
    async def echo(message):
        return message.answer(message.text)

    await bot_user.send("ping")
    assert bot_env.messages(1)[-1].text == "ping"
