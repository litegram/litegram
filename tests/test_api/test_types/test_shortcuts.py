from __future__ import annotations

import pytest

from litegram import types
from litegram.utils.chat_member import is_chat_member
from litegram.utils.text_decorations import TextDecoration, html_decoration

USER = types.User(id=1, is_bot=False, first_name="Jane")
CHAT = types.Chat(id=-2, type="supergroup")
RICH = types.InputRichMessage(html="<b>hello</b>")


def test_user_and_chat_methods(bot):
    assert USER.model_copy().as_(bot).get_profile_audios(limit=1).user_id == 1
    assert CHAT.model_copy().as_(bot).set_member_tag(1, "Mod").chat_id == -2
    assert types.Contact(phone_number="12", first_name="A", last_name="B").full_name == "A B"
    assert is_chat_member(types.ChatMemberMember(user=USER))
    assert not is_chat_member(types.ChatMemberRestricted.model_construct(is_member=False))
    assert TextDecoration.date_time(html_decoration, "fallback", 42) == "fallback"


def test_join_request_queries(bot):
    request = types.ChatJoinRequest(chat=CHAT, from_user=USER, user_chat_id=1, date=123, query_id="q").as_(bot)
    assert request.answer_query("approved").chat_join_request_query_id == "q"
    assert request.send_webapp("https://example.org").chat_join_request_query_id == "q"
    request = request.model_copy(update={"query_id": None})
    with pytest.raises(ValueError, match="query_id"):
        request.answer_query("approved")
    with pytest.raises(ValueError, match="query_id"):
        request.send_webapp("https://example.org")


def test_guest_and_shared_widget_queries(bot):
    query = types.SharedWidgetQuery(id="q", from_user=USER, widget_id="w", type=types.WidgetQueryTypeData(), data="hi")
    assert query.as_(bot).answer("ok").widget_query_id == "q"
    result = types.InlineQueryResultArticle(
        id="1", title="title", input_message_content=types.InputTextMessageContent(message_text="hi")
    )
    message = types.Message(chat=CHAT, date=123, message_id=1, guest_query_id="id").as_(bot)
    assert message.answer_guest_query(result).guest_query_id == "id"
    with pytest.raises(ValueError, match="guest_query_id"):
        message.model_copy(update={"guest_query_id": None}).answer_guest_query(result)


def test_rich_reply_context(bot):
    message = types.Message(
        chat=CHAT,
        date=123,
        message_id=1,
        is_topic_message=True,
        message_thread_id=9,
        direct_messages_topic=types.DirectMessagesTopic(topic_id=8),
        business_connection_id="business",
    ).as_(bot)
    method = message.reply_rich(RICH)
    assert method.bot is bot
    assert method.message_thread_id == 9 and method.direct_messages_topic_id == 8
    assert method.business_connection_id == "business"
    assert method.reply_parameters and method.reply_parameters.chat_id is None
    inaccessible = types.InaccessibleMessage(chat=CHAT, message_id=7).as_(bot)
    reply = inaccessible.reply_rich(RICH)
    assert reply.reply_parameters and reply.reply_parameters.message_id == 7
    assert reply.bot is bot
    with pytest.raises(ValueError, match="file ID"):
        types.RichMessage(blocks=[types.RichBlockPhoto(photo=[])]).to_input()
    live = types.LivePhoto(file_id="file", file_unique_id="id", height=1, width=1, duration=2)
    with pytest.raises(ValueError, match="static photo"):
        message.model_copy(update={"live_photo": live}).send_copy(123)


@pytest.mark.parametrize(
    ("shortcut", "fields"),
    [
        ("reply", {"text": "text"}),
        ("reply_audio", {"audio": "a"}),
        ("reply_animation", {"animation": "a"}),
        ("reply_document", {"document": "d"}),
        ("reply_contact", {"phone_number": "123", "first_name": "A"}),
        ("reply_location", {"latitude": 1, "longitude": 2}),
        ("reply_photo", {"photo": "a"}),
        ("reply_sticker", {"sticker": "a"}),
        ("reply_venue", {"latitude": 1, "longitude": 2, "title": "A", "address": "B"}),
        ("reply_voice", {"voice": "a"}),
        ("reply_video", {"video": "v"}),
        ("reply_video_note", {"video_note": "v"}),
        ("reply_rich", {"rich_message": RICH}),
    ],
)
def test_ephemeral_reply(shortcut, fields):
    message = types.Message(chat=CHAT, from_user=USER, message_id=0, date=123, ephemeral_message_id=42)
    method = getattr(message, shortcut)(**fields)
    assert method.ephemeral_message_parameters.receiver_user_id == USER.id
    assert method.reply_parameters.ephemeral_message_id == 42
    assert method.reply_parameters.message_id is method.reply_parameters.chat_id is None


def test_ephemeral_edits(bot):
    message = types.Message(chat=CHAT, receiver_user=USER, message_id=0, date=123, ephemeral_message_id=42).as_(bot)
    for method in (
        message.edit_ephemeral_text("edit"),
        message.edit_ephemeral_caption("caption"),
        message.edit_ephemeral_media(types.InputMediaPhoto(media="p")),
        message.edit_ephemeral_reply_markup(),
        message.delete_ephemeral(),
    ):
        assert method.bot is bot
        assert method.chat_id == CHAT.id and method.ephemeral_message_id == 42 and method.receiver_user_id == USER.id
    with pytest.raises(ValueError, match="receiver_user"):
        message.model_copy(update={"receiver_user": None}).delete_ephemeral()


def test_live_photo_types():
    paid = types.PaidMediaInfo.model_validate(
        {
            "star_count": 1,
            "paid_media": [
                {
                    "type": "live_photo",
                    "live_photo": {"file_id": "f", "file_unique_id": "u", "width": 1, "height": 1, "duration": 2},
                }
            ],
        }
    )
    assert isinstance(paid.paid_media[0], types.PaidMediaLivePhoto)
    upload = types.BufferedInputFile(b"data", filename="video.mp4")
    assert types.InputPaidMediaLivePhoto(media=upload, photo="thumb").type == "live_photo"
    assert types.InputMediaLivePhoto(media=upload, photo="thumb").type == "live_photo"


def test_styled_buttons_and_chat_options():
    from litegram.enums import ButtonStyle
    from litegram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

    inline = InlineKeyboardBuilder().button(
        text="yes", callback_data="yes", style=ButtonStyle.SUCCESS, icon_custom_emoji_id="1"
    )
    reply = ReplyKeyboardBuilder().button(text="no", style=ButtonStyle.DANGER)
    assert inline.as_markup().inline_keyboard[0][0].style == "success"
    assert inline.as_markup().inline_keyboard[0][0].icon_custom_emoji_id == "1"
    assert reply.as_markup().keyboard[0][0].style == "danger"
    assert CHAT.get_administrators(return_bots=True).return_bots
    assert CHAT.promote(1, can_manage_tags=True).can_manage_tags
