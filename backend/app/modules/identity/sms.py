"""Provider-neutral SMS sending. No commercial provider is wired yet (none selected)."""

import logging
from typing import Protocol

logger = logging.getLogger("bbps.sms")


class SmsSender(Protocol):
    def send(self, mobile: str, message: str) -> None: ...


class ConsoleSmsSender:
    """Development sender: delivers nothing and never logs message content (it contains the OTP)."""

    def send(self, mobile: str, message: str) -> None:
        logger.info("SMS to ******%s accepted by console sender (content not logged)", mobile[-4:])


def get_sms_sender() -> SmsSender:
    return ConsoleSmsSender()
