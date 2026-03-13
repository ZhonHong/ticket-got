from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional, Callable, Awaitable

from playwright.async_api import Page

from models.schemas import TaskConfig, TaskStatus
from core.browser import browser_manager
from core.retry import RetryEngine, is_sold_out
from core.humanize import random_delay

logger = logging.getLogger(__name__)


def _notify_desktop(title: str, message: str) -> None:
    """Send a desktop notification (macOS / Linux / Windows)."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen([
                "osascript", "-e",
                f'display notification "{message}" with title "{title}" sound name "Glass"',
            ])
        elif sys.platform == "linux":
            subprocess.Popen(["notify-send", title, message])
        elif sys.platform == "win32":
            # PowerShell toast notification
            ps = (
                f'[System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms");'
                f'$n=New-Object System.Windows.Forms.NotifyIcon;'
                f'$n.Icon=[System.Drawing.SystemIcons]::Information;'
                f'$n.Visible=$true;'
                f'$n.ShowBalloonTip(5000,"{title}","{message}",'
                f'[System.Windows.Forms.ToolTipIcon]::Info)'
            )
            subprocess.Popen(["powershell", "-Command", ps])
    except Exception as e:
        logger.debug("Desktop notification failed: %s", e)


def _play_alert_sound() -> None:
    """Play a system alert sound to grab user attention."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
        elif sys.platform == "linux":
            subprocess.Popen(["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"])
        elif sys.platform == "win32":
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception as e:
        logger.debug("Alert sound failed: %s", e)


class BasePlatform(ABC):
    """Abstract base class for all ticketing platform automations."""

    name: str = "base"

    def __init__(self):
        self.page: Optional[Page] = None
        self.task: Optional[TaskConfig] = None
        self.retry_engine = RetryEngine()
        self._status_callback: Optional[Callable[[str, str], Awaitable[None]]] = None
        self._log_callback: Optional[Callable[[str, str, str], Awaitable[None]]] = None

    def set_callbacks(
        self,
        status_cb: Optional[Callable[[str, str], Awaitable[None]]] = None,
        log_cb: Optional[Callable[[str, str, str], Awaitable[None]]] = None,
    ):
        self._status_callback = status_cb
        self._log_callback = log_cb

    async def _emit_status(self, status: str, message: str = "") -> None:
        if self._status_callback:
            await self._status_callback(status, message)

    async def _emit_log(self, level: str, message: str) -> None:
        logger.log(
            getattr(logging, level.upper(), logging.INFO),
            "[%s] %s", self.name, message,
        )
        if self._log_callback:
            await self._log_callback(
                self.task.id if self.task else "", level, message,
            )

    @abstractmethod
    async def login(self, page: Page, username: str, password: str) -> bool:
        """Log into the platform account."""

    @abstractmethod
    async def navigate_to_event(self, page: Page, url: str) -> None:
        """Navigate to the event/ticket page."""

    @abstractmethod
    async def select_ticket(self, page: Page, keyword: str, quantity: int) -> bool:
        """Select ticket type by keyword match and set quantity."""

    @abstractmethod
    async def solve_captcha(self, page: Page) -> bool:
        """Detect, solve, and submit captcha if present."""

    @abstractmethod
    async def submit_order(self, page: Page) -> bool:
        """Submit the ticket order."""

    @abstractmethod
    async def check_result(self, page: Page) -> str:
        """
        Check order result. Returns:
        - 'success': order placed, on payment page
        - 'sold_out': tickets sold out
        - 'captcha_fail': captcha was wrong
        - 'error': unexpected error
        """

    async def run(self, task: TaskConfig, skip_login: bool = False) -> bool:
        """Main entry point: execute the full ticket-grabbing flow."""
        self.task = task
        await self._emit_status(TaskStatus.RUNNING, "Starting...")
        await self._emit_log("info", f"Starting ticket grab for {task.event_url}")

        self.page = await browser_manager.new_page(task.id)

        try:
            if not skip_login:
                # Step 1: Login (or navigate first for platforms that need event page for login)
                # When scheduled: stay on login page, wait, then navigate (don't go to event before login)
                navigate_before_login = (
                    getattr(self, "NAVIGATE_BEFORE_LOGIN", False)
                    and not task.scheduled_at
                )
                if navigate_before_login and task.event_url:
                    await self._emit_log("info", "Navigating to event page first (for login)...")
                    await self.navigate_to_event(self.page, task.event_url)

                await self._emit_log("info", "Logging in...")
                login_ok = await self.login(
                    self.page, task.account.username, task.account.password,
                )
                if not login_ok:
                    await self._emit_status(TaskStatus.FAILED, "Login failed")
                    return False
                await self._emit_log("info", "Login successful")
            else:
                await self._emit_log("info", "Skipping login (user logged in via 開啟網站)")

            navigate_before_login = (
                not skip_login
                and getattr(self, "NAVIGATE_BEFORE_LOGIN", False)
                and not task.scheduled_at
            )

            # Step 2: Wait for scheduled time (if set)
            if task.scheduled_at:
                now = datetime.now(timezone.utc)
                scheduled = task.scheduled_at
                if scheduled.tzinfo is None:
                    scheduled = scheduled.replace(tzinfo=timezone.utc)
                while scheduled > now:
                    remain = (scheduled - now).total_seconds()
                    await self._emit_status(
                        TaskStatus.WAITING,
                        f"等待排程時間 ({scheduled.strftime('%H:%M:%S')})，剩餘 {int(remain)} 秒",
                    )
                    await self._emit_log(
                        "info",
                        f"等待排程時間，剩餘 {int(remain)} 秒",
                    )
                    await asyncio.sleep(min(1.0, remain))
                    now = datetime.now(timezone.utc)
                task.scheduled_at = None
                await self._emit_log("info", "排程時間到，開始轉導至購票頁面")

            # Step 3: Navigate to event (skip if already there from navigate_before_login)
            if not navigate_before_login:
                await self._emit_log("info", "Navigating to event page...")
                await self.navigate_to_event(self.page, task.event_url)
            else:
                await self._emit_log("info", "Already on event page, skipping navigate")

            # Step 4: Attempt ticket grab (with retry)
            async def attempt() -> bool:
                await self._emit_log(
                    "info",
                    f"Selecting ticket (keyword='{task.ticket_keyword}', qty={task.quantity})",
                )
                selected = await self.select_ticket(
                    self.page, task.ticket_keyword, task.quantity,
                )
                if not selected:
                    page_text = await self.page.inner_text("body")
                    if is_sold_out(page_text):
                        await self._emit_log("warning", "Tickets sold out, retrying...")
                        await self._emit_status(TaskStatus.WAITING, "Sold out - retrying")
                        await self.page.reload()
                        await random_delay("page")
                        return False
                    await self._emit_log("error", "Could not find matching ticket")
                    return False

                captcha_ok = await self.solve_captcha(self.page)
                if not captcha_ok:
                    await self._emit_log("warning", "Captcha failed, retrying...")
                    return False

                submitted = await self.submit_order(self.page)
                if not submitted:
                    return False

                result = await self.check_result(self.page)
                if result == "success":
                    return True
                elif result == "sold_out":
                    await self._emit_log("warning", "Sold out after submit, retrying...")
                    await self._emit_status(TaskStatus.WAITING, "Sold out after submit")
                    try:
                        await self.page.go_back()
                    except Exception:
                        await self.page.reload()
                    await random_delay("page")
                    return False
                elif result == "captcha_fail":
                    await self._emit_log("warning", "Captcha incorrect, retrying...")
                    try:
                        await self.page.go_back()
                    except Exception:
                        await self.page.reload()
                    await random_delay("page")
                    return False
                else:
                    await self._emit_log("error", f"Unexpected result: {result}")
                    return False

            async def on_retry(attempt_num: int):
                await self._emit_log("info", f"Retry attempt #{attempt_num}")
                await self._emit_status(
                    TaskStatus.WAITING,
                    f"Retry #{attempt_num}/{self.retry_engine.max_attempts}",
                )

            if task.auto_retry:
                self.retry_engine.max_attempts = task.max_retry
                self.retry_engine.base_delay = task.retry_interval
                success = await self.retry_engine.run(attempt, on_retry)
            else:
                success = await attempt()

            if success:
                await self._emit_status(
                    TaskStatus.SUCCESS,
                    "Ticket secured! Complete payment manually in the browser.",
                )
                await self._emit_log(
                    "info",
                    "SUCCESS - Ticket secured! Browser stays open for manual payment.",
                )
                _notify_desktop(
                    "Ticket-Got: 搶票成功!",
                    f"已搶到 {task.ticket_keyword or '票'} x{task.quantity}，請立即完成付款！",
                )
                _play_alert_sound()
                return True
            else:
                await self._emit_status(TaskStatus.FAILED, "Failed to secure ticket")
                return False

        except Exception as e:
            await self._emit_log("error", f"Unexpected error: {e}")
            await self._emit_status(TaskStatus.FAILED, str(e))
            return False

    async def stop(self) -> None:
        self.retry_engine.stop()
        await self._emit_status(TaskStatus.STOPPED, "Stopped by user")
        await self._emit_log("info", "Task stopped by user")
