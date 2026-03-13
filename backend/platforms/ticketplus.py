from __future__ import annotations

import asyncio
import logging
import re

from playwright.async_api import Page

from platforms.base import BasePlatform
from core.captcha import captcha_solver
from core.humanize import human_click, human_type
from core.retry import is_sold_out

logger = logging.getLogger(__name__)


def _normalize_phone(raw: str) -> str:
    """
    Normalize phone input for Ticket Plus.
    Accepts: 0912345678, +886912345678, 886912345678
    Returns: 0912345678 (local format without country code)
    """
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if digits.startswith("+886"):
        return "0" + digits[4:]
    if digits.startswith("886") and len(digits) > 9:
        return "0" + digits[3:]
    return digits


class TicketPlusPlatform(BasePlatform):
    name = "ticketplus"

    # Login must happen on event/activity page; 會員登入 button is visible there
    NAVIGATE_BEFORE_LOGIN = True

    BASE_URL = "https://ticketplus.com.tw"
    HOME_URL = "https://ticketplus.com.tw/"

    def _is_404(self, page: Page) -> bool:
        """Check if current page is 404."""
        url = page.url
        return "404" in url or "/pages/404" in url

    async def _ensure_homepage(self, page: Page) -> bool:
        """Navigate to homepage if on 404, return True if OK."""
        if self._is_404(page):
            await self._emit_log("warning", "Detected 404 page, redirecting to homepage")
            await page.goto(self.HOME_URL, wait_until="domcontentloaded")
        return not self._is_404(page)

    async def login(self, page: Page, username: str, password: str) -> bool:
        """
        Ticket Plus login flow:
        - When scheduled: page may be blank → go to homepage for login
        - When not scheduled: page is event URL (NAVIGATE_BEFORE_LOGIN)
        1. Ensure on ticketplus page (homepage if not)
        2. Click 會員登入, fill modal, submit
        """
        url = page.url
        if (
            self._is_404(page)
            or not url
            or "ticketplus.com.tw" not in url
        ):
            await self._emit_log("info", "Going to homepage for login...")
            await page.goto(self.HOME_URL, wait_until="domcontentloaded")

        try:
            # Scroll to top so header 會員登入 is in view
            await page.evaluate("window.scrollTo(0, 0)")

            # 會員登入 button (header only - do NOT include "登入" or we may match modal button)
            header_login = page.locator(
                'button.primary-1--text:has-text("會員登入"), '
                'button.v-btn:has-text("會員登入"), '
                'button:has-text("會員登入"), '
                'a:has-text("會員登入")'
            ).first

            try:
                await header_login.wait_for(state="visible", timeout=5000)
            except Exception:
                pass

            if await header_login.count() > 0:
                # Use JS click to bypass v-overlay__scrim that intercepts pointer events
                await header_login.evaluate("el => el.click()")
                await self._emit_log("info", "Clicked 會員登入, waiting 2s for modal...")
                await asyncio.sleep(2)  # Let modal fully open before filling inputs
            else:
                await self._emit_log("warning", "會員登入 button not found, trying anyway")

            # Wait for the phone number input to appear in the modal
            phone_input = page.locator(
                'input[placeholder*="手機號碼"], '
                'input[name*="phone"], '
                'input[type="tel"], '
                'input[placeholder*="Phone"]'
            )

            try:
                await phone_input.first.wait_for(state="visible", timeout=10000)
            except Exception:
                await self._emit_log(
                    "warning",
                    "Phone input not found, waiting for manual login (60s)...",
                )
                try:
                    await page.wait_for_selector(
                        'input[placeholder*="手機號碼"], input[type="tel"]',
                        state="visible",
                        timeout=60000,
                    )
                except Exception:
                    await self._emit_log("error", "Login modal did not appear")
                    return False

            # Normalize the phone number
            phone = _normalize_phone(username)
            await self._emit_log("info", f"Filling phone number: {phone[:4]}****")

            # Fill phone number
            await human_type(page, phone_input.first, phone)

            # Fill password
            pwd_input = page.locator('input[type="password"]')
            if await pwd_input.count() == 0:
                await self._emit_log("error", "Password field not found in login modal")
                return False

            await human_type(page, pwd_input.first, password)

            # Click the login submit button inside the modal
            # The modal has its own "登入" button distinct from the header one
            modal_submit = page.locator(
                'div[role="dialog"] button:has-text("登入"), '
                '.modal button:has-text("登入"), '
                '[class*="modal"] button:has-text("登入"), '
                '[class*="dialog"] button:has-text("登入"), '
                'form button:has-text("登入"), '
                'button[type="submit"]:has-text("登入")'
            )

            if await modal_submit.count() > 0:
                await human_click(page, modal_submit.first)
            else:
                # Fallback: find the last "登入" button on page (modal one is usually last)
                all_login_btns = page.locator('button:has-text("登入")')
                count = await all_login_btns.count()
                if count > 0:
                    await human_click(page, all_login_btns.nth(count - 1))
                else:
                    await self._emit_log("error", "Login submit button not found")
                    return False

            await self._emit_log("info", "Login form submitted, waiting for response...")
            await asyncio.sleep(2)

            # 帳密送出後可能出現授權按鈕，需點擊才算登入成功
            auth_btn = page.locator(
                'button:has-text("授權"), button:has-text("允許"), '
                'button:has-text("同意"), a:has-text("授權"), '
                'a:has-text("允許"), [role="button"]:has-text("授權")'
            )
            if await auth_btn.count() > 0:
                try:
                    await auth_btn.first.wait_for(state="visible", timeout=5000)
                    await auth_btn.first.click()
                    await self._emit_log("info", "Clicked 授權 button")
                    await asyncio.sleep(2)
                except Exception:
                    pass

            # Wait for modal to close or page to update
            try:
                await page.wait_for_selector(
                    'input[placeholder*="手機號碼"], input[type="tel"]',
                    state="hidden",
                    timeout=15000,
                )
                await self._emit_log("info", "Login modal closed - login successful")
                return True
            except Exception:
                pass

            # Check for 404 after login
            if self._is_404(page):
                await self._emit_log("error", "Login redirected to 404 page")
                await self._ensure_homepage(page)
                return False

            # Alternative: check if we can find a logged-in indicator
            page_text = await page.inner_text("body")
            if "登出" in page_text or "會員" in page_text or "我的" in page_text:
                await self._emit_log("info", "TicketPlus login successful")
                return True

            # Check for error messages
            error_msg = page.locator(
                '[class*="error"], [class*="alert"], '
                'span:has-text("密碼"), span:has-text("錯誤")'
            )
            if await error_msg.count() > 0:
                err_text = await error_msg.first.inner_text()
                await self._emit_log("error", f"Login error message: {err_text}")
                return False

            await self._emit_log("warning", "Login status unclear, proceeding...")
            return True

        except Exception as e:
            await self._emit_log("error", f"TicketPlus login error: {e}")
            return False

    async def navigate_to_event(self, page: Page, url: str) -> None:
        if not url:
            await self._emit_log("info", "No event URL, staying on current page")
            return
        if page.url == url:
            await self._emit_log("info", "Already on event page")
            return

        # Ensure we're on homepage before navigating to order URL (avoid 404)
        if self._is_404(page):
            await self._emit_log("warning", "On 404 before navigate, going to homepage first")
            await page.goto(self.HOME_URL, wait_until="domcontentloaded")
            await asyncio.sleep(0.5)

        await page.goto(url, wait_until="domcontentloaded")

        if self._is_404(page):
            await self._emit_log(
                "error",
                "Event URL returned 404 - URL may be invalid or order expired. Redirecting to homepage.",
            )
            await page.goto(self.HOME_URL, wait_until="domcontentloaded")

        await self._emit_log("info", "Navigated to TicketPlus event page")

    async def select_ticket(self, page: Page, keyword: str, quantity: int) -> bool:
        """
        Ticket Plus ticket selection is a two-layer UI:
        Layer 1: Click ticket area row (e.g. "全區(VIP票)") to expand it
        Layer 2: Use +/- buttons to set quantity, then click "下一步"
        """
        if self._is_404(page):
            await self._emit_log("error", "Cannot select ticket: page is 404. Event URL may be invalid or expired.")
            return False

        # If we're on the event page (not yet on ticket selection), click "立即購票"
        buy_btn = page.locator(
            'button:has-text("立即購票"), a:has-text("立即購票"), '
            'button:has-text("購票"), a:has-text("購票")'
        )
        if await buy_btn.count() > 0:
            page_text = await page.inner_text("body")
            if "票區一覽" not in page_text and "選擇票區" not in page_text:
                await human_click(page, buy_btn.first)
                await self._emit_log("info", "Clicked buy button")

                phone_input = page.locator(
                    'input[placeholder*="手機號碼"], input[type="tel"]'
                )
                if await phone_input.count() > 0:
                    await self._emit_log(
                        "warning",
                        "Login modal appeared - need to re-login",
                    )
                    return False

        # Wait for the ticket area list to load ("票區一覽")
        try:
            await page.wait_for_function(
                """() => {
                    const body = document.body.innerText;
                    return body.includes('票區一覽') || body.includes('選擇票區')
                        || body.includes('NT.') || body.includes('NT$');
                }""",
                timeout=15000,
            )
        except Exception:
            await self._emit_log("warning", "Ticket area list did not load")
            return False

        # 進入頁面後先向下滾動 500px，確保票區可見
        await page.mouse.wheel(0, 500)

        # --- Layer 1: Find and click the ticket area row ---
        # Ticket Plus shows area rows like: "● 全區(VIP票) 熱賣中 NT.2,600"
        matched_area = None
        if keyword:
            # Try to find a clickable area that contains both keyword and "NT."
            keyword_locator = page.get_by_text(re.compile(rf".*{re.escape(keyword)}.*", re.IGNORECASE))
            kw_count = await keyword_locator.count()
            await self._emit_log("info", f"Found {kw_count} elements matching keyword '{keyword}'")

            for i in range(kw_count):
                el = keyword_locator.nth(i)
                if await el.is_visible():
                    text = (await el.inner_text()).strip()
                    await self._emit_log("info", f"  Candidate {i}: '{text[:80]}'")
                    # Prefer the one that looks like a ticket area (contains NT. or 票)
                    if "nt." in text.lower() or "票" in text:
                        matched_area = el
                        break
                    if matched_area is None:
                        matched_area = el

        if not matched_area:
            # Fallback: find first area that contains "熱賣中" (on sale)
            on_sale = page.locator('text=熱賣中')
            if await on_sale.count() > 0:
                # Click the parent/sibling area row
                matched_area = on_sale.first.locator('..')
                await self._emit_log("warning", f"No keyword match, clicking first '熱賣中' area")
            else:
                # Last resort: find anything with "NT."
                nt_el = page.get_by_text(re.compile(r"NT[\.\$]"))
                if await nt_el.count() > 0:
                    matched_area = nt_el.first
                    await self._emit_log("warning", "Fallback: clicking first element with NT price")
                else:
                    await self._emit_log("error", "Could not find any ticket area")
                    return False

        # Click the area row to expand it (Layer 1 → Layer 2)
        await human_click(page, matched_area)
        await self._emit_log("info", "Clicked ticket area row")

        # --- Layer 2: Set quantity with +/- buttons ---
        active_scope = '.v-expansion-panel:has(.v-expansion-panel-header--active)'
        plus_btn = page.locator(f'{active_scope} button.light-primary-2')
        if await plus_btn.count() == 0:
            plus_btn = page.locator(f'{active_scope} button:has(.mdi-plus)')
        minus_btn = page.locator(f'{active_scope} button.grey-1')
        if await minus_btn.count() == 0:
            minus_btn = page.locator(f'{active_scope} button:has(.mdi-minus)')
        if await plus_btn.count() == 0:
            await self._emit_log("error", "Could not locate '+' button")
            return False

        # Read quantity ONLY from the -/number/+ control, NOT from price (2,600) or 剩餘 2
        current_qty = await page.evaluate("""() => {
            const plusBtn = document.querySelector(
                '.v-expansion-panel:has(.v-expansion-panel-header--active) button.light-primary-2'
            ) || document.querySelector(
                '.v-expansion-panel:has(.v-expansion-panel-header--active) button:has(.mdi-plus)'
            );
            if (!plusBtn) return 0;
            const container = plusBtn.parentElement;
            if (!container) return 0;
            const text = container.innerText;
            const m = text.match(/[−\\-]\\s*(\\d+)\\s*\\+/);
            return m ? parseInt(m[1]) : 0;
        }""")
        await self._emit_log("info", f"Current quantity: {current_qty}")

        clicks_needed = quantity - current_qty
        if clicks_needed > 0:
            for _ in range(clicks_needed):
                await human_click(page, plus_btn.first)
            await self._emit_log("info", f"Clicked + {clicks_needed} times")
        elif clicks_needed < 0 and await minus_btn.count() > 0:
            for _ in range(-clicks_needed):
                await human_click(page, minus_btn.first)
            await self._emit_log("info", f"Clicked - {-clicks_needed} times")
        else:
            await self._emit_log("info", f"Quantity already {current_qty}, no change needed")

        # --- Click "下一步" (Next Step) ---
        next_btn = page.locator(
            'button:has-text("下一步"), '
            'a:has-text("下一步"), '
            'button:has-text("Next")'
        )

        if await next_btn.count() > 0:
            for _ in range(30):
                is_disabled = await next_btn.first.get_attribute("disabled")
                classes = (await next_btn.first.get_attribute("class") or "").lower()
                if not is_disabled and "disabled" not in classes:
                    break
                await asyncio.sleep(0.05)

            await human_click(page, next_btn.first)
            await self._emit_log("info", "Clicked '下一步' (Next)")
        else:
            await self._emit_log("warning", "'下一步' button not found")

        return True

    async def solve_captcha(self, page: Page) -> bool:
        captcha_img = page.locator(
            'img[src*="captcha"], img[alt*="驗證碼"], '
            '.captcha img, img[class*="captcha"]'
        )

        if await captcha_img.count() == 0:
            recaptcha = page.locator(
                'iframe[src*="recaptcha"], .g-recaptcha, #recaptcha'
            )
            if await recaptcha.count() > 0:
                await self._emit_log(
                    "warning",
                    "Google reCAPTCHA detected - please solve manually in the browser",
                )
                try:
                    await page.wait_for_function(
                        "() => !document.querySelector('.g-recaptcha-response') "
                        "|| document.querySelector('.g-recaptcha-response').value.length > 0",
                        timeout=60000,
                    )
                except Exception:
                    pass
                return True

            await self._emit_log("info", "No captcha detected on TicketPlus")
            return True

        captcha_input = page.locator(
            'input[name*="captcha"], input[name*="verify"], '
            'input[placeholder*="驗證碼"], input[id*="captcha"]'
        )

        if await captcha_input.count() == 0:
            return True

        for attempt in range(5):
            try:
                img_bytes = await captcha_img.first.screenshot()
            except Exception:
                continue

            result = await captcha_solver.async_solve(img_bytes)
            if result and len(result) >= 2:
                await captcha_input.first.fill("")
                await human_type(page, captcha_input.first, result)
                await self._emit_log(
                    "info",
                    f"TicketPlus captcha attempt {attempt + 1}: '{result}'",
                )
                return True

            refresh_btn = page.locator(
                'button[class*="refresh"], a[class*="refresh"], '
                'img[alt*="重新"], button:has-text("重新")'
            )
            if await refresh_btn.count() > 0:
                await human_click(page, refresh_btn.first)
            else:
                try:
                    await captcha_img.first.click()
                except Exception:
                    pass

        await self._emit_log("error", "TicketPlus captcha solving failed")
        return False

    async def submit_order(self, page: Page) -> bool:
        """
        Ticket Plus checkout is a multi-step stepper:
        Step 1 (選擇票區) already handled by select_ticket
        Step 2 (選擇座位) - auto-select or skip
        Step 3 (確認資料) - confirm and submit
        Step 4 (付款結帳) - payment page (we stop here)
        """
        max_steps = 10
        for step in range(max_steps):
            page_text = await page.inner_text("body")

            # Reached payment page — success
            # Exclude step 1 (票區一覽) where "付款結帳" appears in step indicator
            if "票區一覽" not in page_text and "選擇票區" not in page_text:
                if any(kw in page_text for kw in [
                    "信用卡", "付款方式", "繳費", "信用卡號", "有效期限", "安全碼",
                    "payment", "checkout",
                ]):
                    await self._emit_log("info", "Reached payment page")
                    return True

            # Step 2: 選擇座位 — click 電腦選位, then 下一步
            if "選擇座位" in page_text:
                await self._emit_log("info", "On seat selection page (Step 2)")

                auto_seat = page.locator(
                    'label:has-text("電腦選位"), [role="radio"]:has-text("電腦選位"), '
                    'button:has-text("電腦選位"), div:has-text("電腦選位")'
                )
                if await auto_seat.count() > 0:
                    for i in range(await auto_seat.count()):
                        el = auto_seat.nth(i)
                        if await el.is_visible():
                            await human_click(page, el)
                            await self._emit_log("info", "Clicked '電腦選位'")
                            break

                next_btn = page.locator(
                    'button:has-text("下一步"), a:has-text("下一步")'
                )
                if await next_btn.count() > 0:
                    for _ in range(30):
                        classes = (await next_btn.first.get_attribute("class") or "").lower()
                        is_disabled = await next_btn.first.get_attribute("disabled")
                        if not is_disabled and "disabled" not in classes:
                            break
                        await asyncio.sleep(0.05)
                    await human_click(page, next_btn.first)
                    await self._emit_log("info", "Clicked '下一步' on seat selection")
                    continue

            # Step 3: 確認資料 / 購票明細 — must check agreement first, then 下一步
            if "確認資料" in page_text or "確認訂單" in page_text or "購票明細" in page_text:
                await self._emit_log("info", "On confirmation page (Step 3)")

                # Check agreement checkbox (閱讀條款) — input[role="checkbox"]
                checkboxes = page.locator(
                    'input[type="checkbox"][role="checkbox"]:not(:checked), '
                    'input[type="checkbox"]:not(:checked)'
                )
                if await checkboxes.count() > 0:
                    await checkboxes.first.check()
                    await self._emit_log("info", "Checked agreement checkbox (閱讀條款)")
                else:
                    agreement = page.locator(
                        'label:has-text("同意"), label:has-text("會員服務條款"), '
                        '.v-input--checkbox:has-text("同意")'
                    )
                    if await agreement.count() == 0:
                        agreement = page.get_by_text("我已經閱讀並同意", exact=False)
                    if await agreement.count() > 0:
                        for i in range(await agreement.count()):
                            el = agreement.nth(i)
                            if await el.is_visible():
                                await human_click(page, el)
                                await self._emit_log("info", "Checked agreement checkbox (閱讀條款)")
                                break

                # Wait for 下一步 to become enabled, then click
                next_btn = page.locator('button:has-text("下一步")')
                if await next_btn.count() > 0:
                    for _ in range(30):
                        classes = (await next_btn.first.get_attribute("class") or "").lower()
                        is_disabled = await next_btn.first.get_attribute("disabled")
                        if not is_disabled and "disabled" not in classes:
                            break
                        await asyncio.sleep(0.05)
                    await human_click(page, next_btn.first)
                    await self._emit_log("info", "Clicked '下一步' on Step 3")
                    continue

            # Generic: try clicking any "下一步" or "確認" button on the page
            generic_next = page.locator(
                'button:has-text("下一步"), button:has-text("確認"), '
                'button:has-text("送出"), button[type="submit"]'
            )
            if await generic_next.count() > 0:
                is_disabled = await generic_next.first.get_attribute("disabled")
                if not is_disabled:
                    btn_text = await generic_next.first.inner_text()
                    await human_click(page, generic_next.first)
                    await self._emit_log("info", f"Clicked '{btn_text.strip()}'")
                    continue

            await self._emit_log("warning", f"Submit step {step}: no action taken")

        await self._emit_log("error", "Could not complete checkout steps")
        return False

    async def check_result(self, page: Page) -> str:
        try:
            page_text = (await page.inner_text("body")).lower()
        except Exception:
            return "error"

        success_keywords = [
            "付款", "payment", "結帳", "信用卡",
            "完成訂購", "繳費", "checkout",
        ]
        if any(kw in page_text for kw in success_keywords):
            return "success"

        if is_sold_out(page_text):
            return "sold_out"

        if "驗證碼" in page_text and ("錯誤" in page_text or "不正確" in page_text):
            return "captcha_fail"

        current_url = page.url.lower()
        if "checkout" in current_url or "payment" in current_url or "order" in current_url:
            return "success"

        return "error"
