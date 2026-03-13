from __future__ import annotations

import asyncio
import time
import random
import logging
from typing import Callable, Awaitable, Optional

from config import settings

logger = logging.getLogger(__name__)

SOLD_OUT_KEYWORDS = [
    "售完", "sold out", "已售罄", "暫無票", "目前沒有可售票",
    "已結束", "尚未開賣", "not available", "已搶完", "無票",
    "沒有符合", "no tickets", "額滿", "已額滿", "暫無場次",
]


def is_sold_out(text: str) -> bool:
    """Check if page text indicates tickets are sold out."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in SOLD_OUT_KEYWORDS)


class RetryEngine:
    def __init__(
        self,
        max_attempts: int = 0,
        base_delay: float = 0,
        max_delay: float = 0,
        jitter: float = 0,
        timeout: float = 0,
    ):
        self.max_attempts = max_attempts or settings.retry_max_attempts
        self.base_delay = base_delay or settings.retry_base_delay
        self.max_delay = max_delay or settings.retry_max_delay
        self.jitter = jitter or settings.retry_jitter
        self.timeout = timeout
        self._should_stop = False
        self.attempt_count = 0

    def stop(self) -> None:
        self._should_stop = True

    def reset(self) -> None:
        self._should_stop = False
        self.attempt_count = 0

    def _compute_delay(self, attempt: int) -> float:
        delay = min(self.base_delay * (1.5 ** attempt), self.max_delay)
        jitter_amount = delay * self.jitter
        delay += random.uniform(-jitter_amount, jitter_amount)
        return max(0.1, delay)

    async def run(
        self,
        action: Callable[[], Awaitable[bool]],
        on_retry: Optional[Callable[[int], Awaitable[None]]] = None,
    ) -> bool:
        """
        Execute action repeatedly until it returns True or retries are exhausted.
        action() should return True on success, False to retry.
        """
        self.reset()
        start_time = time.monotonic()

        for attempt in range(self.max_attempts):
            if self._should_stop:
                logger.info("Retry stopped by user at attempt %d", attempt)
                return False

            if self.timeout > 0 and (time.monotonic() - start_time) > self.timeout:
                logger.error("Retry timed out after %.1fs", self.timeout)
                return False

            self.attempt_count = attempt + 1

            try:
                success = await action()
                if success:
                    logger.info("Action succeeded on attempt %d", attempt + 1)
                    return True
            except Exception as e:
                logger.warning("Attempt %d error: %s", attempt + 1, e)

            delay = self._compute_delay(attempt)
            logger.info(
                "Retry %d/%d, waiting %.2fs...",
                attempt + 1, self.max_attempts, delay,
            )

            if on_retry:
                await on_retry(attempt + 1)

            await asyncio.sleep(delay)

        logger.error("Exhausted all %d retry attempts", self.max_attempts)
        return False
