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

    def _is_tixcraft_logged_in(self, page: Page) -> bool:
        """True if we're on tixcraft.com and not on login page."""
        url = page.url.lower()
        return "tixcraft.com" in url and "/login" not in url

    async def _wait_for_login_complete(self, page: Page) -> None:
        """Wait until back on tixcraft.com (after Facebook/Google 授權)."""
        for _ in range(120):  # 60s with 0.5s sleep
            url = page.url.lower()
            if "facebook.com" in url or "facebook.net" in url:
                # 點擊 Facebook「以XXX的身分繼續」按鈕
                continue_btn = page.locator(
                    'button:has-text("繼續"), button:has-text("Continue"), '
                    '[role="button"]:has-text("繼續"), [role="button"]:has-text("Continue"), '
                    'input[value*="繼續"], input[value*="Continue"]'
                )
                if await continue_btn.count() > 0:
                    try:
                        await continue_btn.first.click()
                        await self._emit_log("info", "Clicked Facebook 繼續 (授權)")
                        await asyncio.sleep(2)
                    except Exception:
                        pass
            elif "accounts.google.com" in url:
                # Google 授權：允許/繼續
                allow_btn = page.locator(
                    'button:has-text("允許"), button:has-text("Continue"), '
                    'input[value*="允許"], input[value*="Continue"], '
                    '[role="button"]:has-text("繼續")'
                )
                if await allow_btn.count() > 0:
                    try:
                        await allow_btn.first.click()
                        await self._emit_log("info", "Clicked Google 允許 (授權)")
                        await asyncio.sleep(2)
                    except Exception:
                        pass
            elif self._is_tixcraft_logged_in(page):
                await self._emit_log("info", "Login complete - back on Tixcraft")
                return
            await asyncio.sleep(0.5)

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

                if self._is_tixcraft_logged_in(page):
                    await self._emit_log("info", "Login successful")
                    return True

            await self._emit_log(
                "warning",
                "Auto-login failed, waiting for manual login (60s timeout)...",
            )
            await self._wait_for_login_complete(page)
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
        # Wait for area selection page (選擇區域)
        try:
            await page.wait_for_selector(
                '.zone-list, .ticket-list, [class*="area"], '
                'table, .session-list, tr, [class*="zone"]',
                timeout=10000,
            )
        except Exception:
            await self._emit_log("warning", "Ticket area not loaded")
            return False

        await random_delay("page")
        await human_scroll(page, "down", 300)

        # 拓元/ Ticketmaster: 區域可能是 link、tr、label、checkbox 等
        area_selectors = [
            'a[href*="ticket/area"]',
            'a[href*="area"]',
            'tr[onclick]',
            'tr td',
            'label',
            '.zone-list a',
            'tr a',
            'table tr',
            'li',
            '[class*="zone"]',
            '[class*="area"]',
        ]
        target = None
        for sel in area_selectors:
            areas = page.locator(sel)
            count = await areas.count()
            for i in range(count):
                try:
                    text = (await areas.nth(i).inner_text()).strip()
                except Exception:
                    continue
                if not text or "售完" in text:
                    continue
                # 關鍵字部分匹配，如 "終極獅心" 匹配 "終極獅心瘋-北"
                if keyword and keyword.strip().lower() in text.lower():
                    target = areas.nth(i)
                    await self._emit_log("info", f"Matched area: {text[:60]}")
                    break
            if target:
                break

        if not target and keyword:
            # 嘗試 get_by_text 部分匹配
            kw_el = page.get_by_text(keyword, exact=False)
            if await kw_el.count() > 0:
                for i in range(await kw_el.count()):
                    el = kw_el.nth(i)
                    try:
                        text = (await el.inner_text()).strip()
                        if "售完" not in text and ("剩餘" in text or "票" in text):
                            target = el
                            await self._emit_log("info", f"Matched by text: {text[:60]}")
                            break
                    except Exception:
                        continue

        if not target:
            await self._emit_log("error", f"No area matching keyword '{keyword}'")
            return False

        await human_click(page, target)
        await random_delay("page")

        # 等待選擇張數頁面
        try:
            await page.wait_for_selector(
                'select, table, [class*="ticket"]',
                timeout=10000,
            )
        except Exception:
            pass

        # 選擇單場票數量：優先找含「單場票」的列，或第一個數量 select
        qty_select = page.locator(
            'tr:has-text("單場票") select, '
            'select[name*="ticket"], select.form-select, '
            '#ticketPrice select, select[id*="TicketForm"], '
            'table select'
        )
        if await qty_select.count() > 0:
            try:
                # 優先選單場票列的 select
                single_ticket = page.locator('tr:has-text("單場票") select')
                sel = single_ticket.first if await single_ticket.count() > 0 else qty_select.first
                await sel.select_option(str(quantity))
                await self._emit_log("info", f"Selected quantity: {quantity} for 單場票")
            except Exception as e:
                await self._emit_log("warning", f"Quantity select failed: {e}")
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

        # 拓元驗證碼為 4 碼英文，辨識不足 4 碼時刷新重試
        for attempt in range(8):
            try:
                img_bytes = await captcha_img.first.screenshot()
            except Exception:
                await asyncio.sleep(0.5)
                continue

            if not img_bytes:
                continue

            result = await captcha_solver.async_solve(img_bytes)
            if not result or len(result) < 4:
                # 預處理失敗時，嘗試不預處理
                if result and len(result) < 4:
                    result = await captcha_solver.async_solve(img_bytes, preprocess=False)
                if not result or len(result) < 4:
                    await self._emit_log(
                        "warning",
                        f"Captcha OCR 辨識不足 4 碼: '{result}' (len={len(result or '')}), 刷新重試...",
                    )
                    try:
                        await captcha_img.first.click()
                    except Exception:
                        pass
                    await asyncio.sleep(0.5)
                    continue

            # 若超過 4 碼可能含雜訊，取前 4 碼
            result = result[:4] if len(result) > 4 else result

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
        # 勾選「我已詳細閱讀且同意會員服務條款...」
        agreement = page.locator(
            'label:has-text("會員服務條款") input[type="checkbox"], '
            'label:has-text("契約審閱期") input[type="checkbox"], '
            'div:has-text("會員服務條款") input[type="checkbox"], '
            'input[type="checkbox"][role="checkbox"], '
            'input[type="checkbox"]'
        )
        if await agreement.count() > 0:
            for i in range(await agreement.count()):
                try:
                    box = agreement.nth(i)
                    if await box.is_visible():
                        checked = await box.is_checked()
                        if not checked:
                            await box.check()
                            await self._emit_log("info", "Checked agreement checkbox")
                        break
                except Exception:
                    continue

        # 點擊「確認張數」
        submit_btn = page.locator(
            'button:has-text("確認張數"), '
            'input[value="確認張數"], '
            'button:has-text("確認"), button:has-text("送出"), '
            'input[type="submit"], .btn-primary'
        )

        if await submit_btn.count() > 0:
            await human_click(page, submit_btn.first)
            await self._emit_log("info", "Clicked 確認張數, waiting for result...")
            try:
                # 等待離開選擇張數頁：成功會到購票確認，失敗會顯示驗證碼錯誤
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            return True

        await self._emit_log("error", "Submit button (確認張數) not found")
        return False

    async def check_result(self, page: Page) -> str:
        # 點擊確認張數後會進入 loading，搶到票才顯示購票確認+付款倒數
        await asyncio.sleep(2)
        try:
            # 等待結果頁面：購票確認 或 驗證碼錯誤
            await page.wait_for_function(
                """() => {
                    const t = document.body.innerText;
                    return t.includes('購票確認') || t.includes('驗證碼錯誤') || t.includes('驗證碼不正確');
                }""",
                timeout=8000,
            )
        except Exception:
            pass
        await asyncio.sleep(1)

        try:
            page_text = (await page.inner_text("body")).lower()
        except Exception:
            return "error"

        # 先檢查驗證碼錯誤（仍停留在選擇張數頁）
        captcha_fail_keywords = [
            "驗證碼錯誤", "驗證碼不正確",
            "verification failed", "verify code error",
        ]
        if any(kw in page_text for kw in captcha_fail_keywords):
            return "captcha_fail"

        # 若仍在選擇張數頁（有驗證碼輸入框）且無購票確認 → 可能驗證碼錯或未跳轉
        if "請輸入驗證碼" in page_text and "選擇張數" in page_text:
            if "購票確認" not in page_text:
                return "captcha_fail"

        if is_sold_out(page_text):
            return "sold_out"

        # 成功：必須在購票確認頁且有付款倒數（請於 X分X秒 內完成）
        success_indicators = [
            ("購票確認", "分內完成"),
            ("購票確認", "付款倒數"),
            ("購票確認", "付款方式"),
            ("購票會員聯絡資訊", "分內完成"),
        ]
        for a, b in success_indicators:
            if a in page_text and b in page_text:
                return "success"

        current_url = page.url.lower()
        if "checkout" in current_url or "payment" in current_url:
            return "success"

        return "error"
