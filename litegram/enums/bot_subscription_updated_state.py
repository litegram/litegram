from enum import StrEnum


class BotSubscriptionUpdatedState(StrEnum):
    ACTIVE = "active"
    CANCELED = "canceled"
    FAILED = "failed"
