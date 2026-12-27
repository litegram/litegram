"""In-memory Telegram transport for dispatcher tests."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from litegram.client.session.base import BaseSession
from litegram.exceptions import TelegramBadRequest
from litegram.methods import (
    AnswerCallbackQuery,
    AnswerWidgetQuery,
    DeleteMessage,
    EditMessageReplyMarkup,
    EditMessageText,
    GetChatMember,
    GetFile,
    GetMe,
    SendMessage,
    SendRichMessage,
    SendWidget,
    SetMyName,
    SetMySettings,
)
from litegram.methods.base import Response
from litegram.types import BotFullInfo, Chat, Message, User

from .profile import bot_profile

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from litegram import Bot
    from litegram.methods import TelegramMethod
    from litegram.types import ChatMemberUnion


@dataclass
class Blueprint:
    """Reusable initial state. Each session takes an independent copy."""

    profile: BotFullInfo = field(default_factory=bot_profile)
    users: list[User] = field(default_factory=list)
    chats: list[Chat] = field(default_factory=list)
    members: dict[tuple[int, int], ChatMemberUnion] = field(default_factory=dict)
    files: dict[str, bytes] = field(default_factory=dict)
    timestamp: int = 1_800_000_000


class MemorySession(BaseSession):
    """Record all requests. Unmodelled methods require an explicit response."""

    def __init__(self, blueprint: Blueprint) -> None:
        super().__init__()
        self.profile = blueprint.profile.model_copy(deep=True)
        self.chats = {chat.id: chat.model_copy(deep=True) for chat in blueprint.chats}
        self.users = {user.id: user.model_copy(deep=True) for user in blueprint.users}
        self.members = {key: member.model_copy(deep=True) for key, member in blueprint.members.items()}
        self.files = blueprint.files.copy()
        self.now = blueprint.timestamp
        self.calls: list[TelegramMethod[Any]] = []
        self.overrides: dict[type[TelegramMethod[Any]], Any] = {}
        self.history: dict[int, list[Message]] = {}
        self.callback_mode = "default"
        self._ids = count(1)

    async def close(self) -> None:
        """The in-memory session owns no external resources."""

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        key = urlsplit(url).path.split("/", 3)[-1]
        data = self.files[key]
        for offset in range(0, len(data), chunk_size):
            yield data[offset : offset + chunk_size]

    def append_message(self, bot: Bot, chat_id: int, sender: User, **fields: Any) -> Message:
        chat = self.chats.setdefault(chat_id, Chat(id=chat_id, type="private" if chat_id > 0 else "supergroup"))
        payload = {
            "message_id": next(self._ids),
            "date": self.now,
            "chat": chat.model_dump(exclude_none=True),
            "from": sender.model_dump(exclude_none=True),
            **fields,
        }
        message = Message.model_validate(payload, context={"bot": bot})
        self.history.setdefault(chat_id, []).append(message)
        return message

    async def make_request[T](self, bot: Bot, method: TelegramMethod[T], timeout: int | None = None) -> T:
        self.calls.append(method)
        if type(method) in self.overrides:
            value = self.overrides[type(method)]
            if callable(value):
                value = value(method)
            if inspect.isawaitable(value):
                value = await value
            if isinstance(value, Exception):
                raise value
        else:
            value = self._respond(bot, method)
        if hasattr(value, "model_dump"):
            value = value.model_dump(exclude_none=True)
        response = Response[method.__returning__].model_validate({"ok": True, "result": value}, context={"bot": bot})
        return response.result

    def _respond(self, bot: Bot, method: TelegramMethod[Any]) -> Any:
        if isinstance(method, GetMe):
            return self.profile
        if isinstance(method, (SetMySettings, SetMyName)):
            changes = method.model_dump(exclude_none=True)
            if isinstance(method, SetMyName):
                changes = {"first_name": method.name} if method.name and not method.language_code else {}
            self.callback_mode = changes.get("callback_query_mode", self.callback_mode)
            self.profile = self.profile.model_copy(update={k: v for k, v in changes.items() if k in BotFullInfo.model_fields})
            return True
        if isinstance(method, (AnswerCallbackQuery, AnswerWidgetQuery)):
            return True
        if isinstance(method, GetChatMember):
            return self.members[method.chat_id, method.user_id]
        if isinstance(method, GetFile):
            data = self.files[method.file_id]
            return {
                "file_id": method.file_id,
                "file_unique_id": method.file_id,
                "file_size": len(data),
                "file_path": method.file_id,
            }
        if isinstance(method, (SendMessage, SendWidget, SendRichMessage)) and isinstance(method.chat_id, int):
            fields = method.model_dump(exclude_none=True, warnings=False)
            sender = User(id=bot.id, first_name=self.profile.first_name, is_bot=True, username=self.profile.username)
            payload = {
                k: fields[k]
                for k in ("text", "entities", "message_thread_id", "business_connection_id", "caption")
                if k in fields
            }
            if "inline_keyboard" in fields.get("reply_markup", {}):
                payload["reply_markup"] = fields["reply_markup"]
            if isinstance(method, SendRichMessage):
                rich = fields["rich_message"]
                if "blocks" not in rich:
                    raise NotImplementedError("Use structured blocks or register an explicit SendRichMessage response")
                payload["rich_message"] = rich
            if isinstance(method, SendWidget):
                payload["widget"] = {
                    k: fields[k] for k in ("html", "width", "height", "public_data", "chat_data") if k in fields
                }
            if method.message_thread_id is not None:
                payload["is_topic_message"] = True
            return self.append_message(bot, method.chat_id, sender, **payload)
        if isinstance(method, (EditMessageText, EditMessageReplyMarkup, DeleteMessage)) and isinstance(method.chat_id, int):
            messages = self.history.get(method.chat_id, [])
            for i, message in enumerate(messages):
                if message.message_id != method.message_id:
                    continue
                if isinstance(method, DeleteMessage):
                    messages.pop(i)
                    return True
                changes = {"reply_markup": method.reply_markup, "edit_date": self.now}
                if isinstance(method, EditMessageText):
                    changes.update(text=method.text, entities=method.entities)
                messages[i] = Message.model_validate({**message.model_dump(exclude_none=True), **changes}, context={"bot": bot})
                return messages[i]
            raise TelegramBadRequest(method=method, message="Message not found")
        raise NotImplementedError(f"Register a response with env.on({type(method).__name__}, result)")
