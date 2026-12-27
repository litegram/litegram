from __future__ import annotations

from typing import Annotated, Any

from pydantic import Discriminator, Tag

from .inaccessible_message import InaccessibleMessage
from .message import Message


def _message_kind(value: Any) -> str:
    date = value.get("date") if isinstance(value, dict) else getattr(value, "date", None)
    return "inaccessible" if date == 0 else "message"


type MaybeInaccessibleMessageUnion = Annotated[
    Annotated[Message, Tag("message")] | Annotated[InaccessibleMessage, Tag("inaccessible")],
    Discriminator(_message_kind),
]
