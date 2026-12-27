from __future__ import annotations

import secrets
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from litestar import Request, Response, post
from litestar.background_tasks import BackgroundTask
from litestar.di import NamedDependency  # noqa: TC002 — Litestar resolves annotations at runtime
from litestar.exceptions import HTTPException
from litestar.params import JSONBody  # noqa: TC002 — Litestar resolves annotations at runtime
from litestar.status_codes import HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN, HTTP_404_NOT_FOUND

from litegram import Bot, Dispatcher
from litegram.methods import TelegramMethod
from litegram.types import Update

if TYPE_CHECKING:
    from collections.abc import Iterable

    from litestar import Litestar

    from .security import IPFilter


def setup_application(app: Litestar, dispatcher: Dispatcher, **data: Any) -> None:
    """Connect dispatcher startup and shutdown to a Litestar application's lifecycle."""

    async def startup() -> None:
        await dispatcher.emit_startup(**{**dispatcher.workflow_data, **data, "dispatcher": dispatcher, "app": app})

    async def shutdown() -> None:
        await dispatcher.emit_shutdown(**{**dispatcher.workflow_data, **data, "dispatcher": dispatcher, "app": app})

    app.on_startup.append(startup)
    app.on_shutdown.append(shutdown)


async def _background_update(dispatcher: Dispatcher, bot: Bot, update: Update | dict[str, Any], **kwargs: Any) -> None:
    feed = dispatcher.feed_update if isinstance(update, Update) else dispatcher.feed_raw_update
    result = await feed(bot=bot, update=update, **kwargs)
    if isinstance(result, TelegramMethod):
        await dispatcher.silent_call_request(bot=bot, result=result)


class BaseRequestHandler(ABC):
    def __init__(
        self,
        dispatcher: Dispatcher,
        handle_in_background: bool = False,
        **data: Any,
    ) -> None:
        self.dispatcher = dispatcher
        self.handle_in_background = handle_in_background
        self.data = data

    def register(self, app: Litestar, path: str, *, ip_filter: IPFilter | None = None) -> None:
        """Register a POST route and close its bot sessions on shutdown.

        The optional IP filter checks the immediate peer. Configure trusted
        proxy handling at the ASGI server when running behind a reverse proxy.
        """

        @post(path, status_code=200)
        async def receive(request: Request) -> Any:
            if ip_filter is not None:
                try:
                    allowed = request.client is not None and ip_filter.check(request.client.host)
                except ValueError:
                    allowed = False
                if not allowed:
                    return Response(content="Forbidden", status_code=HTTP_403_FORBIDDEN)
            return await self.handle(request)

        app.register(receive)
        app.on_shutdown.append(self.close)

    @abstractmethod
    async def close(self) -> None:
        pass

    @abstractmethod
    async def resolve_bot(self, request: Request) -> Bot:
        pass

    @abstractmethod
    def verify_secret(self, telegram_secret_token: str, bot: Bot) -> bool:
        pass

    async def _handle_request(self, bot: Bot, update: Update | dict[str, Any]) -> Any:
        result: TelegramMethod[Any] | None = await self.dispatcher.feed_webhook_update(
            bot,
            update,
            **self.data,
        )
        if result:
            return self._format_response(bot=bot, result=result)
        return {}

    def _format_response(self, bot: Bot, result: TelegramMethod[Any]) -> dict[str, Any]:
        data = bot.session.prepare_value(
            result.model_dump(warnings=False),
            bot=bot,
            files={},
            _dumps_json=False,
        )
        return {"method": result.__api_method__, **data}

    async def handle(self, request: Request) -> Any:
        bot = await self.resolve_bot(request)
        if not self.verify_secret(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), bot):
            return Response(content="Unauthorized", status_code=HTTP_401_UNAUTHORIZED)

        update_data = await request.json()
        if self.handle_in_background:
            return Response(
                content={},
                background=BackgroundTask(
                    _background_update,
                    dispatcher=self.dispatcher,
                    bot=bot,
                    update=update_data,
                    **self.data,
                ),
            )

        return await self._handle_request(bot=bot, update=update_data)

    __call__ = handle


class SimpleRequestHandler(BaseRequestHandler):
    def __init__(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        handle_in_background: bool = True,
        secret_token: str | None = None,
        **data: Any,
    ) -> None:
        super().__init__(dispatcher=dispatcher, handle_in_background=handle_in_background, **data)
        self.bot = bot
        self.secret_token = secret_token

    def verify_secret(self, telegram_secret_token: str, bot: Bot) -> bool:
        if self.secret_token:
            return secrets.compare_digest(telegram_secret_token, self.secret_token)
        return True

    async def close(self) -> None:
        await self.bot.session.close()

    async def resolve_bot(self, request: Request) -> Bot:
        return self.bot


class TokenBasedRequestHandler(BaseRequestHandler):
    """Request handler that resolves the bot from a token in the URL path.

    By default the set of acceptable tokens must be provided up front via
    ``bot_tokens``; requests with any other token are rejected with 404 so
    untrusted callers cannot make the handler instantiate arbitrary bots.
    Passing ``accept_any_token=True`` restores the legacy behavior of
    creating (and caching) a bot for every token seen in the URL, which is
    only safe behind a reverse proxy that restricts the path space.
    """

    def __init__(
        self,
        dispatcher: Dispatcher,
        handle_in_background: bool = True,
        bot_settings: dict[str, Any] | None = None,
        bot_tokens: Iterable[str] | None = None,
        accept_any_token: bool = False,
        **data: Any,
    ) -> None:
        super().__init__(dispatcher=dispatcher, handle_in_background=handle_in_background, **data)
        if bot_settings is None:
            bot_settings = {}
        self.bot_settings = bot_settings
        self.accept_any_token = accept_any_token
        self.bots: dict[str, Bot] = {}
        for token in bot_tokens or ():
            self.bots[token] = Bot(token=token, **self.bot_settings)

    def verify_secret(self, telegram_secret_token: str, bot: Bot) -> bool:
        return True

    async def close(self) -> None:
        for bot in self.bots.values():
            await bot.session.close()

    async def resolve_bot(self, request: Request) -> Bot:
        token = request.path_parameters["bot_token"]
        if token not in self.bots:
            if not self.accept_any_token:
                raise HTTPException(status_code=HTTP_404_NOT_FOUND)
            self.bots[token] = Bot(token=token, **self.bot_settings)
        return self.bots[token]


async def webhook_handler(
    data: JSONBody[Update | dict[str, Any]],
    request: Request,
    dispatcher: NamedDependency[Dispatcher],
    bot: NamedDependency[Bot],
    **kwargs: Any,
) -> Any:
    """
    Optimized Litestar-native webhook handler.
    To use this, bot and dispatcher should be provided via DI or app state.
    """
    secret_token = kwargs.get("secret_token")
    if secret_token:
        token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if not token or not secrets.compare_digest(token, secret_token):
            return Response(content="Unauthorized", status_code=HTTP_401_UNAUTHORIZED)

    if kwargs.get("handle_in_background", False):
        return Response(
            content={},
            background=BackgroundTask(
                _background_update,
                dispatcher=dispatcher,
                bot=bot,
                update=data,
            ),
        )

    result = await dispatcher.feed_webhook_update(bot, data)
    if result:
        res_data = bot.session.prepare_value(
            result.model_dump(warnings=False),
            bot=bot,
            files={},
            _dumps_json=False,
        )
        return {"method": result.__api_method__, **res_data}
    return {}
