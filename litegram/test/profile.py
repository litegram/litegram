from __future__ import annotations

from typing import Any

from litegram.types import BotFullInfo


def bot_profile(*, id: int = 42, first_name: str = "Test", username: str | None = "test_bot", **settings: Any) -> BotFullInfo:
    """Build a validated getMe response with all optional capabilities disabled by default."""
    defaults = {
        "can_join_groups": True,
        "can_read_all_group_messages": False,
        "supports_guest_queries": False,
        "supports_inline_queries": False,
        "needs_inline_query_location": False,
        "can_connect_to_business": False,
        "has_main_web_app": False,
        "has_topics_enabled": False,
        "allows_users_to_create_topics": False,
        "has_topic_sidebar": False,
        "can_manage_bots": False,
        "supports_join_request_queries": False,
    }
    return BotFullInfo(id=id, is_bot=True, first_name=first_name, username=username, **(defaults | settings))
