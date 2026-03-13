from __future__ import annotations

import asyncio
import logging

from playwright.async_api import Page

from platforms.base import BasePlatform
from core.captcha import captcha_solver
from core.humanize import human_click, human_type, random_delay
from core.retry import is_sold_out

logger = logging.getLogger(__name__)


class KhamPlatform(BasePlatform):
    name = "kham"

    BASE_URL = "https://www.kham.com.tw"
    LOGIN_URL = "https://www.kham.com.tw/application/UTK13/UTK1306_.aspx"

    async def login(self, page: Page, username: str, password: str) -> bool:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded")
        await random_delay("page")

        try:
            email_input = page.locator(
                '#MEMBERACCOUNT, input[name*="MEMBERACCOUNT"], '
                'input[name*="account"], input[id*="Account"]'
            )
            pwd_input = page.locator(
                '#MEMBERPASSWORD, input[name*="MEMBERPASSWORD"], '
                'input[name*="password"], input[id*="Password"]'
            )

            if await email_input.count() == 0 or await pwd_input.count() == 0:
                await self._emit_log("warning", "Kham login form not found")
                return False

            await human_type(page, email_input.first, username)
            await random_delay("short")
            await human_type(page, pwd_input.first, password)
            await random_delay("short")

            # Kham login page often has a captcha
            captcha_img = page.locator(
                'img[id*="ValidateImage"], img[src*="ValidateCode"], '
                'img[src*="captcha"], #imgCaptcha'
            )
            if await captcha_img.count() > 0:
                captcha_input = page.locator(
                    'input[name*="VALIDATE"], input[name*="validateCode"], '
                    'input[id*="Validate"], #txtCaptcha'
                )
                if await captcha_input.count() > 0:
                    for attempt in range(5):
                        try:
                            img_bytes = await captcha_img.first.screenshot()
                        except Exception:
                            await asyncio.sleep(0.5)
                            continue

                        result = await captcha_solver.async_solve(img_bytes)
                        if result and len(result) >= 3:
                            await captcha_input.first.fill("")
                            await human_type(page, captcha_input.first, result)
                            await self._emit_log(
                                "info",
                                f"Login captcha attempt {attempt + 1}: '{result}'",
                            )
                            break

                        try:
                            await captcha_img.first.click()
                        except Exception:
                            pass
                        await asyncio.sleep(0.5)

            submit_btn = page.locator(
                'input[type="submit"], input[type="image"][src*="login"], '
                'button:has-text("登入"), a:has-text("登入"), #btnLogin'
            )
            await human_click(page, submit_btn.first)

            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass

            page_text = await page.inner_text("body")
            if "登出" in page_text or "會員" in page_text:
                await self._emit_log("info", "Kham login successful")
                return True

            await self._emit_log("warning", "Login status unclear, proceeding...")
            return True

        except Exception as e:
            await self._emit_log("error", f"Kham login error: {e}")
            return False

    async def navigate_to_event(self, page: Page, url: str) -> None:
        await page.goto(url, wait_until="domcontentloaded")
        await random_delay("page")
        await self._emit_log("info", "Navigated to Kham event page")

    async def select_ticket(self, page: Page, keyword: str, quantity: int) -> bool:
        try:
            await page.wait_for_selector(
                'select[name*="PRICE"], .price-area, table[id*="price"], '
                '.ticket-price, #priceList, .area-list',
                timeout=10000,
            )
        except Exception:
            await self._emit_log("warning", "Price area not loaded")
            return False

        # Try dropdown-based price selection
        price_select = page.locator(
            'select[name*="PRICE"], select[id*="price"], #ddlPrice'
        )
        if await price_select.count() > 0:
            options = price_select.first.locator("option")
            opt_count = await options.count()
            matched = False
            for i in range(opt_count):
                text = (await options.nth(i).inner_text()).strip()
                if keyword and keyword.lower() in text.lower():
                    value = await options.nth(i).get_attribute("value")
                    if value:
                        await price_select.first.select_option(value=value)
                        await self._emit_log("info", f"Selected price area: {text}")
                        matched = True
                        break

            if not matched and opt_count > 1:
                text = (await options.nth(1).inner_text()).strip()
                value = await options.nth(1).get_attribute("value")
                if value:
                    await price_select.first.select_option(value=value)
                    await self._emit_log("warning", f"No keyword match, selected: {text}")

        # Try link-based area selection
        area_links = page.locator(
            'a[href*="price"], .area-item a, .seat-area a, tr td a'
        )
        link_count = await area_links.count()
        if link_count > 0:
            found = False
            for i in range(link_count):
                text = (await area_links.nth(i).inner_text()).strip()
                if keyword and keyword.lower() in text.lower():
                    await human_click(page, area_links.nth(i))
                    await self._emit_log("info", f"Clicked area: {text}")
                    await random_delay("page")
                    found = True
                    break

            if not found:
                text = (await area_links.first.inner_text()).strip()
                await human_click(page, area_links.first)
                await self._emit_log("warning", f"No match, clicked first: {text}")
                await random_delay("page")

        # Set quantity
        qty_select = page.locator(
            'select[name*="QTY"], select[name*="qty"], '
            'select[id*="Qty"], #ddlQty'
        )
        if await qty_select.count() > 0:
            try:
                await qty_select.first.select_option(str(quantity))
                await self._emit_log("info", f"Selected quantity: {quantity}")
            except Exception:
                await self._emit_log("warning", "Could not set quantity via select")
        else:
            qty_input = page.locator(
                'input[name*="qty"], input[name*="QTY"], input[type="number"]'
            )
            if await qty_input.count() > 0:
                await qty_input.first.fill(str(quantity))

        return True

    async def solve_captcha(self, page: Page) -> bool:
        captcha_img = page.locator(
            'img[id*="ValidateImage"], img[src*="ValidateCode"], '
            'img[src*="captcha"], .captcha-image img'
        )

        if await captcha_img.count() == 0:
            return True

        captcha_input = page.locator(
            'input[name*="VALIDATE"], input[name*="validateCode"], '
            'input[id*="Validate"], input[placeholder*="驗證碼"]'
        )

        if await captcha_input.count() == 0:
            return True

        for attempt in range(5):
            try:
                img_bytes = await captcha_img.first.screenshot()
            except Exception:
                await asyncio.sleep(0.5)
                continue

            result = await captcha_solver.async_solve(img_bytes)
            if result and len(result) >= 3:
                await captcha_input.first.fill("")
                await human_type(page, captcha_input.first, result)
                await self._emit_log(
                    "info", f"Kham captcha attempt {attempt + 1}: '{result}'",
                )
                return True

            try:
                await captcha_img.first.click()
            except Exception:
                pass
            await asyncio.sleep(0.5)

        await self._emit_log("error", "Kham captcha solving failed")
        return False

    async def submit_order(self, page: Page) -> bool:
        submit_btn = page.locator(
            'input[type="submit"], input[type="image"], '
            'button:has-text("確認"), a:has-text("確認"), '
            '#btnSubmit, .btn-submit, button:has-text("送出")'
        )

        if await submit_btn.count() > 0:
            await human_click(page, submit_btn.first)
            await self._emit_log("info", "Kham order submitted")
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            return True

        await self._emit_log("error", "Kham submit button not found")
        return False

    async def check_result(self, page: Page) -> str:
        await asyncio.sleep(2)
        try:
            page_text = (await page.inner_text("body")).lower()
        except Exception:
            return "error"

        success_keywords = [
            "付款", "payment", "結帳", "信用卡", "繳費", "訂單成立", "完成",
        ]
        if any(kw in page_text for kw in success_keywords):
            return "success"

        if is_sold_out(page_text):
            return "sold_out"

        if "驗證碼" in page_text and ("錯誤" in page_text or "不正確" in page_text):
            return "captcha_fail"

        return "error"
