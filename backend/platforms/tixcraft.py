from __future__ import annotations

import asyncio
import logging

from playwright.async_api import Page

from platforms.base import BasePlatform
from core.captcha import captcha_solver
from core.humanize import human_click, human_type, random_delay, human_scroll
from core.retry import is_sold_out

logger = logging.getLogger(__name__)


class TixcraftPlatform(BasePlatform):
    name = "tixcraft"

    BASE_URL = "https://tixcraft.com"
    LOGIN_URL = "https://tixcraft.com/login"

    async def login(self, page: Page, username: str, password: str) -> bool:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded")
        await random_delay("page")

        try:
            email_input = page.locator(
                '#loginEmail, input[name="email"], input[type="email"]'
            )
            pwd_input = page.locator(
                '#loginPwd, input[name="password"], input[type="password"]'
            )

            if await email_input.count() > 0 and await pwd_input.count() > 0:
                await human_type(page, email_input.first, username)
                await random_delay("short")
                await human_type(page, pwd_input.first, password)
                await random_delay("short")

                submit_btn = page.locator(
                    'button[type="submit"], .btn-primary, input[type="submit"]'
                )
                await human_click(page, submit_btn.first)

                try:
                    await page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass

                if "/login" not in page.url:
                    await self._emit_log("info", "Login successful")
                    return True

            await self._emit_log(
                "warning",
                "Auto-login failed, waiting for manual login (60s timeout)...",
            )
            await page.wait_for_url(
                lambda url: "/login" not in url, timeout=60000,
            )
            return True

        except Exception as e:
            await self._emit_log("error", f"Login error: {e}")
            return False

    async def navigate_to_event(self, page: Page, url: str) -> None:
        await page.goto(url, wait_until="domcontentloaded")
        await random_delay("page")

        title = await page.title()
        await self._emit_log("info", f"Navigated to event: {title}")

    async def select_ticket(self, page: Page, keyword: str, quantity: int) -> bool:
        try:
            await page.wait_for_selector(
                '.zone-list, .ticket-list, [class*="area"], table, .session-list',
                timeout=10000,
            )
        except Exception:
            await self._emit_log("warning", "Ticket area not loaded")
            return False

        # Tixcraft uses area links to navigate to ticket selection
        areas = page.locator(
            'a[href*="ticket/area"], .zone-list a, tr a, .ticket-area-item a'
        )
        count = await areas.count()
        await self._emit_log("info", f"Found {count} ticket areas")

        target = None
        for i in range(count):
            text = (await areas.nth(i).inner_text()).strip()
            if not text:
                continue
            if keyword and keyword.lower() in text.lower():
                target = areas.nth(i)
                await self._emit_log("info", f"Matched area: {text}")
                break

        if not target:
            for i in range(count):
                text = (await areas.nth(i).inner_text()).strip()
                href = await areas.nth(i).get_attribute("href") or ""
                if text and "剩餘" not in text:
                    target = areas.nth(i)
                    await self._emit_log(
                        "warning", f"No keyword match, selecting first available: {text}",
                    )
                    break

        if not target:
            return False

        await human_click(page, target)
        await random_delay("page")

        try:
            await page.wait_for_selector(
                'select[name*="ticket"], select.form-select, '
                '#ticketPrice, select[id*="TicketForm"]',
                timeout=8000,
            )
        except Exception:
            pass

        qty_select = page.locator(
            'select[name*="ticket"], select.form-select, '
            '#ticketPrice select, select[id*="ticket_num"]'
        )
        if await qty_select.count() > 0:
            try:
                await qty_select.first.select_option(str(quantity))
                await self._emit_log("info", f"Selected quantity: {quantity}")
            except Exception:
                await self._emit_log("warning", "Could not set quantity via select")
        else:
            qty_input = page.locator(
                'input[name*="ticket"], input[name*="qty"], input[type="number"]'
            )
            if await qty_input.count() > 0:
                await qty_input.first.fill(str(quantity))

        return True

    async def solve_captcha(self, page: Page) -> bool:
        captcha_img = page.locator(
            '#TicketForm_verifyCode-image, img[id*="verify"], '
            'img[alt*="驗證碼"], .captcha-img img'
        )

        if await captcha_img.count() == 0:
            await self._emit_log("info", "No captcha detected")
            return True

        for attempt in range(5):
            try:
                img_bytes = await captcha_img.first.screenshot()
            except Exception:
                await asyncio.sleep(0.5)
                continue

            if not img_bytes:
                continue

            result = await captcha_solver.async_solve(img_bytes)
            if not result or len(result) < 2:
                await self._emit_log(
                    "warning",
                    f"Captcha OCR poor result: '{result}', refreshing...",
                )
                try:
                    await captcha_img.first.click()
                except Exception:
                    pass
                await asyncio.sleep(0.5)
                continue

            captcha_input = page.locator(
                '#TicketForm_verifyCode, input[name*="verify"], '
                'input[name*="captcha"], input[placeholder*="驗證碼"]'
            )
            if await captcha_input.count() > 0:
                await captcha_input.first.fill("")
                await human_type(page, captcha_input.first, result)
                await self._emit_log(
                    "info", f"Captcha attempt {attempt + 1}: entered '{result}'",
                )
                return True

        await self._emit_log("error", "Captcha solving failed after all attempts")
        return False

    async def submit_order(self, page: Page) -> bool:
        submit_btn = page.locator(
            'button[type="submit"], input[type="submit"], .btn-primary, '
            'button:has-text("確認"), button:has-text("送出"), a:has-text("確認")'
        )

        if await submit_btn.count() > 0:
            await human_click(page, submit_btn.first)
            await self._emit_log("info", "Order submitted")
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            return True

        await self._emit_log("error", "Submit button not found")
        return False

    async def check_result(self, page: Page) -> str:
        await asyncio.sleep(2)
        try:
            page_text = (await page.inner_text("body")).lower()
        except Exception:
            return "error"

        success_keywords = [
            "付款", "payment", "結帳", "checkout",
            "信用卡", "完成訂購", "繳費",
        ]
        if any(kw in page_text for kw in success_keywords):
            return "success"

        if is_sold_out(page_text):
            return "sold_out"

        captcha_fail_keywords = [
            "驗證碼錯誤", "驗證碼不正確",
            "verification failed", "verify code error",
        ]
        if any(kw in page_text for kw in captcha_fail_keywords):
            return "captcha_fail"

        current_url = page.url.lower()
        if "checkout" in current_url or "payment" in current_url:
            return "success"

        return "error"
