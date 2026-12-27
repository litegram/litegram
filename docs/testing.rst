Testing bots offline
====================

``litegram.test`` runs the real dispatcher against an in-memory Bot API session.
Each environment owns its chat history, method calls and clock. Use a fresh
dispatcher per test for isolated FSM storage.

.. code-block:: python

    from litegram import Dispatcher
    from litegram.filters import CommandStart
    from litegram.test import BotTestEnvironment

    async def test_start():
        dp = Dispatcher()

        @dp.message(CommandStart())
        async def welcome(message):
            return message.answer("Hello")

        async with BotTestEnvironment(dp) as env:
            await env.user(17).send("/start")
            assert env.messages(17)[-1].text == "Hello"
            assert env.handler is welcome
            assert env.calls[-1].chat_id == 17

Use ``Blueprint`` to seed a bot profile, users, chats, memberships, downloadable
files and the starting timestamp. Use ``env.advance(seconds)`` to advance message
timestamps. Actors support ``send``, ``click`` and ``follow_deep_link``.
For any other event, pass its payload to ``env.feed(widget_query=payload)``
or supply a complete update. The environment records the last handler and router.

The session models text messages, widgets, structured rich blocks, edits, deletion,
callback answers, membership lookup, downloads and bot settings. It records
unsupported calls and raises ``NotImplementedError``. Use ``env.on`` to provide a
result, exception or sync/async function taking the request. Returned data is
validated against the method's response type.

.. code-block:: python

    from litegram.methods import GetWebhookInfo

    env.on(GetWebhookInfo, {
        "url": "",
        "has_custom_certificate": False,
        "pending_update_count": 0,
    })

For pytest, install ``litegram[test]`` and add
``pytest_plugins = ("litegram.test.plugin",)`` to the root ``conftest.py``.
The plugin supplies ``bot_env`` and ``bot_user``. Override the ``bot_dispatcher``
and ``bot_blueprint`` fixtures to use your own routes and data.
