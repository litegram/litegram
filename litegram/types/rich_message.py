from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .base import TelegramObject

if TYPE_CHECKING:
    from .input_rich_message import InputRichMessage
    from .rich_block_union import RichBlockUnion


class RichMessage(TelegramObject):
    """
    Rich formatted message.

    Source: https://core.telegram.org/bots/api#richmessage
    """

    blocks: list[RichBlockUnion]
    """Content of the message"""
    is_rtl: bool | None = None
    """*Optional*. :code:`True`, if the rich message must be shown right-to-left"""

    if TYPE_CHECKING:
        # DO NOT EDIT MANUALLY!!!
        # This section was auto-generated via the litegram api tool

        def __init__(
            __pydantic__self__,
            *,
            blocks: list[RichBlockUnion],
            is_rtl: bool | None = None,
            **__pydantic_kwargs: Any,
        ) -> None:
            # DO NOT EDIT MANUALLY!!!
            # This method was auto-generated via the litegram api tool
            # Is needed only for type checking and IDE support without any additional plugins

            super().__init__(blocks=blocks, is_rtl=is_rtl, **__pydantic_kwargs)

    def to_input(self) -> InputRichMessage:
        """Convert nested output blocks to input blocks, reusing Telegram file IDs."""
        from .input_rich_message import InputRichMessage

        def convert(value: Any) -> Any:
            if isinstance(value, list):
                return [convert(item) for item in value]
            if not isinstance(value, dict):
                return value
            item = {key: convert(child) for key, child in value.items()}
            if "blocks" in item:
                item.pop("label", None)
            kind = item.get("type")
            if kind in {"photo", "video", "audio", "animation", "document", "voice_note"} and kind in item:
                media = item[kind]
                if kind == "photo":
                    if not media:
                        raise ValueError("Cannot copy a photo without a file ID")
                    media = media[-1]
                item[kind] = {"type": kind, "media": media["file_id"]}
                if "has_spoiler" in item:
                    item[kind]["has_spoiler"] = item.pop("has_spoiler")
            return item

        return InputRichMessage.model_validate(convert(self.model_dump(exclude_none=True)))
