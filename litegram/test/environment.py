from __future__ import annotations

from dataclasses import dataclass
from itertools import count
from typing import TYPE_CHECKING, Any, Self
from urllib.parse import parse_qs, urlsplit

from litegram import Bot, Dispatcher
from litegram.methods import TelegramMethod
from litegram.types import InlineKeyboardButton, Message, Update, User

from .session import Blueprint, MemorySession

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

    from litegram import Router


@dataclass(frozen=True)
class Actor:
    """A user driving updates in a private or group chat."""

    env: BotTestEnvironment
    user: User
    chat_id: int

    async def send(self, text: str, **fields: Any) -> Any:
        message = self.env.session.append_message(self.env.bot, self.chat_id, self.user, text=text, **fields)
        return await self.env.feed(message=message)

    async def follow_deep_link(self, url: str) -> Any:
        query = parse_qs(urlsplit(url).query, keep_blank_values=True)
        for key in ("start", "startgroup"):
            if key in query:
                return await self.send(f"/start {query[key][0]}".rstrip())
        raise ValueError("Expected a start or startgroup link")

    async def click(self, button: InlineKeyboardButton | str, *, message: Message | None = None) -> Any:
        payload = button.callback_data if isinstance(button, InlineKeyboardButton) else button
        if payload is None:
            raise ValueError("This button has no callback_data")
        if message is None:
            message = self.env.messages(self.chat_id)[-1]
        query = {
            "id": str(next(self.env.query_ids)),
            "from": self.user,
            "data": payload,
            "chat_instance": str(self.chat_id),
        }
        if self.env.session.callback_mode == "inline":
            query["inline_message_id"] = f"{self.chat_id}:{message.message_id}"
        else:
            query["message"] = message
        return await self.env.feed(callback_query=query)


class BotTestEnvironment:
    """Drive a real dispatcher without connecting to Telegram."""

    def __init__(self, dispatcher: Dispatcher | None = None, *, blueprint: Blueprint | None = None) -> None:
        self.dispatcher = dispatcher if dispatcher is not None else Dispatcher()
        self.session = MemorySession(blueprint or Blueprint())
        self.bot = Bot(token=f"{self.session.profile.id}:TEST", session=self.session)
        self.calls = self.session.calls
        self.query_ids = count(1)
        self._update_ids = count(1)
        self.handler: Callable[..., Any] | None = None
        self.router: Router | None = None

    def user(self, user_id: int, *, chat_id: int | None = None, first_name: str = "User") -> Actor:
        user = self.session.users.setdefault(user_id, User(id=user_id, first_name=first_name, is_bot=False))
        return Actor(self, user, chat_id if chat_id is not None else user_id)

    def messages(self, chat_id: int) -> tuple[Message, ...]:
        """Chronological snapshot of incoming and outgoing messages."""
        return tuple(self.session.history.get(chat_id, ()))

    def advance(self, seconds: int) -> None:
        self.session.now += seconds

    def on(self, method: type[TelegramMethod[Any]], result: Any) -> None:
        """Override a method with a value, exception, or sync/async callback taking the request."""
        self.session.overrides[method] = result

    async def feed(self, update: Update | dict[str, Any] | None = None, **event: Any) -> Any:
        """Dispatch a complete update or any single Update field, including future variants."""
        self.handler = self.router = None
        if update is not None and event:
            raise ValueError("Pass either an update or a single event")
        if update is None:
            if len(event) != 1:
                raise ValueError("Pass a single update event")
            update = {"update_id": next(self._update_ids), **event}
        if isinstance(update, dict):
            # Revalidate nested objects too, so shortcuts use this environment's bot.
            update = Update.model_validate(update)
        result = await self.dispatcher.feed_update(self.bot, update)
        if isinstance(result, TelegramMethod):
            return await self.bot(result)
        return result

    async def _record(self, handler: Any, event: Any, data: dict[str, Any]) -> Any:
        result = await handler(event, data)
        if data.get("bot") is self.bot:
            self.handler = data["handler"].callback
            self.router = data["event_router"]
        return result

    async def __aenter__(self) -> Self:
        await self.dispatcher.emit_startup(**{**self.dispatcher.workflow_data, "bot": self.bot, "dispatcher": self.dispatcher})
        for observer in self.dispatcher.observers.values():
            if observer is not self.dispatcher.update:
                observer.middleware.register(self._record)
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        for observer in self.dispatcher.observers.values():
            if observer is not self.dispatcher.update:
                observer.middleware.unregister(self._record)
        try:
            await self.dispatcher.emit_shutdown(
                **{**self.dispatcher.workflow_data, "bot": self.bot, "dispatcher": self.dispatcher}
            )
        finally:
            await self.session.close()
