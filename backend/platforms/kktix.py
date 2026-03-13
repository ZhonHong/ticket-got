from __future__ import annotations

import asyncio
import logging
import re

from playwright.async_api import Page

from platforms.base import BasePlatform
from core.captcha import captcha_solver, CaptchaSolver
from core.humanize import human_click, human_type, random_delay
from core.retry import is_sold_out

logger = logging.getLogger(__name__)


class KKTIXPlatform(BasePlatform):
    name = "kktix"

    LOGIN_URL = "https://kktix.com/users/sign_in"

    async def login(self, page: Page, username: str, password: str) -> bool:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded")
        await random_delay("page")

        try:
            email_input = page.locator(
                '#user_login, input[name="user[login]"], input[type="email"]'
            )
            pwd_input = page.locator(
                '#user_password, input[name="user[password]"], input[type="password"]'
            )

            if await email_input.count() == 0 or await pwd_input.count() == 0:
                await self._emit_log("warning", "Login form not found")
                return False

            await human_type(page, email_input.first, username)
            await random_delay("short")
            await human_type(page, pwd_input.first, password)
            await random_delay("short")

            submit_btn = page.locator(
                'input[type="submit"], button[type="submit"], '
                '.btn-login, button:has-text("登入")'
            )
            await human_click(page, submit_btn.first)

            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass

            if "sign_in" not in page.url:
                await self._emit_log("info", "Login successful")
                return True
            else:
                await self._emit_log("error", "Login failed, still on sign_in page")
                return False

        except Exception as e:
            await self._emit_log("error", f"Login error: {e}")
            return False

    async def navigate_to_event(self, page: Page, url: str) -> None:
        if "/registrations/new" not in url:
            url = url.rstrip("/") + "/registrations/new"

        await page.goto(url, wait_until="domcontentloaded")
        await random_delay("page")
        await self._emit_log("info", "Navigated to KKTIX event registration page")

    async def select_ticket(self, page: Page, keyword: str, quantity: int) -> bool:
        try:
            await page.wait_for_selector(
                '.ticket-unit, .ticket-group, '
                '[ng-repeat*="ticket"], .register-group',
                timeout=15000,
            )
        except Exception:
            await self._emit_log("warning", "Ticket list not loaded")
            return False

        ticket_rows = page.locator(
            '.ticket-unit, .ticket-group, [ng-repeat*="ticket"]'
        )
        count = await ticket_rows.count()
        await self._emit_log("info", f"Found {count} ticket types")

        target_idx = -1
        for i in range(count):
            text = (await ticket_rows.nth(i).inner_text()).strip()
            if keyword and keyword.lower() in text.lower():
                target_idx = i
                await self._emit_log("info", f"Matched ticket type: {text[:60]}")
                break

        if target_idx == -1:
            if count > 0:
                target_idx = 0
                text = (await ticket_rows.first.inner_text()).strip()
                await self._emit_log(
                    "warning", f"No keyword match, selecting first: {text[:60]}",
                )
            else:
                return False

        row = ticket_rows.nth(target_idx)

        qty_input = row.locator(
            'input[type="text"], input[type="number"], input.ng-pristine'
        )
        qty_select = row.locator("select")

        if await qty_select.count() > 0:
            try:
                await qty_select.first.select_option(str(quantity))
            except Exception:
                options = await qty_select.first.locator("option").all_text_contents()
                for opt_text in options:
                    if str(quantity) in opt_text:
                        await qty_select.first.select_option(label=opt_text)
                        break
        elif await qty_input.count() > 0:
            await qty_input.first.fill("")
            await human_type(page, qty_input.first, str(quantity))
        else:
            plus_btn = row.locator('button:has-text("+"), .btn-plus, .plus')
            if await plus_btn.count() > 0:
                for _ in range(quantity):
                    await human_click(page, plus_btn.first)
                    await random_delay("short")

        await self._emit_log("info", f"Set quantity to {quantity}")
        return True

    async def solve_captcha(self, page: Page) -> bool:
        captcha_input = page.locator(
            'input[name*="captcha"], input[placeholder*="驗證碼"], '
            '#custom-captcha-input, .captcha input'
        )

        if await captcha_input.count() == 0:
            await self._emit_log("info", "No captcha detected on KKTIX page")
            return True

        # KKTIX often uses text-based or math captchas displayed inline
        captcha_text = page.locator(
            '.captcha-text, .captcha-question, .custom-captcha-inner'
        )
        if await captcha_text.count() > 0:
            question = (await captcha_text.first.inner_text()).strip()
            await self._emit_log("info", f"KKTIX captcha question: {question}")

            # Try math expression
            math_match = re.search(r"(\d+)\s*([+\-×xX*÷/])\s*(\d+)", question)
            if math_match:
                a = int(math_match.group(1))
                op = math_match.group(2)
                b = int(math_match.group(3))
                op_normalized = (
                    op.replace("×", "*").replace("x", "*")
                    .replace("X", "*").replace("÷", "/")
                )
                ops = {
                    "+": a + b, "-": a - b,
                    "*": a * b, "/": a // b if b != 0 else 0,
                }
                answer = str(ops.get(op_normalized, ""))
                if answer:
                    await captcha_input.first.fill("")
                    await human_type(page, captcha_input.first, answer)
                    await self._emit_log(
                        "info", f"Math captcha: {a} {op} {b} = {answer}",
                    )
                    return True

            # Try "請輸入「xxx」" pattern
            answer_match = re.search(r"請輸入[「\u300c](.+?)[」\u300d]", question)
            if answer_match:
                answer = answer_match.group(1)
                await captcha_input.first.fill("")
                await human_type(page, captcha_input.first, answer)
                await self._emit_log("info", f"Text captcha answered: {answer}")
                return True

            # Fallback: try the entire question as the answer (some events)
            simple_match = re.search(r"答案[:：]?\s*(.+)", question)
            if simple_match:
                answer = simple_match.group(1).strip()
                await captcha_input.first.fill("")
                await human_type(page, captcha_input.first, answer)
                return True

        # Image captcha fallback
        captcha_img = page.locator(
            'img[src*="captcha"], .captcha img, img[alt*="驗證"]'
        )
        if await captcha_img.count() > 0:
            for attempt in range(5):
                try:
                    img_bytes = await captcha_img.first.screenshot()
                except Exception:
                    await asyncio.sleep(0.5)
                    continue

                result = await captcha_solver.async_solve(img_bytes)
                if result and len(result) >= 2:
                    await captcha_input.first.fill("")
                    await human_type(page, captcha_input.first, result)
                    await self._emit_log(
                        "info",
                        f"Image captcha attempt {attempt + 1}: '{result}'",
                    )
                    return True

                try:
                    await captcha_img.first.click()
                except Exception:
                    pass
                await asyncio.sleep(0.5)

        await self._emit_log("warning", "Unable to solve KKTIX captcha")
        return False

    async def submit_order(self, page: Page) -> bool:
        agree_checkbox = page.locator(
            '#person_agree_terms, input[name*="agree"], '
            'input[type="checkbox"][id*="agree"], .agree-terms input'
        )
        if await agree_checkbox.count() > 0:
            if not await agree_checkbox.first.is_checked():
                await human_click(page, agree_checkbox.first)
                await random_delay("short")

        submit_btn = page.locator(
            'button:has-text("下一步"), button:has-text("送出"), '
            '.register-new-next-step-button, button[type="submit"], '
            'input[type="submit"]'
        )

        if await submit_btn.count() > 0:
            for _ in range(5):
                btn = submit_btn.first
                is_disabled = await btn.get_attribute("disabled")
                if is_disabled:
                    await self._emit_log("info", "Submit button disabled, waiting...")
                    await asyncio.sleep(1)
                    continue
                await human_click(page, btn)
                await self._emit_log("info", "Order submitted")
                try:
                    await page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                return True

        await self._emit_log("error", "Submit button not found or always disabled")
        return False

    async def check_result(self, page: Page) -> str:
        await asyncio.sleep(2)
        try:
            page_text = (await page.inner_text("body")).lower()
        except Exception:
            return "error"

        success_keywords = [
            "付款", "payment", "結帳", "完成", "成功", "繳費", "匯款",
        ]
        if any(kw in page_text for kw in success_keywords):
            return "success"

        if is_sold_out(page_text):
            return "sold_out"

        captcha_fail = [
            "驗證碼錯誤", "驗證碼不正確", "答案錯誤", "incorrect",
        ]
        if any(kw in page_text for kw in captcha_fail):
            return "captcha_fail"

        return "error"
