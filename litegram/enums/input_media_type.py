from __future__ import annotations

from enum import StrEnum


class InputMediaType(StrEnum):
    """
    This object represents input media type

    Source: https://core.telegram.org/bots/api#inputmedia
    """

    ANIMATION = "animation"
    AUDIO = "audio"
    DOCUMENT = "document"
    PHOTO = "photo"
    VIDEO = "video"

    LIVE_PHOTO = "live_photo"
    LOCATION = "location"
    VENUE = "venue"
    STICKER = "sticker"
    VOICE_NOTE = "voice_note"
    LINK = "link"
