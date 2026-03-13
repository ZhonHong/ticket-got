from __future__ import annotations

import asyncio
import random
import logging
from playwright.async_api import Page, Locator

from config import settings

logger = logging.getLogger(__name__)


def _bezier_curve(
    start: tuple[float, float], end: tuple[float, float], steps: int = 20
) -> list[tuple[float, float]]:
    """Generate points along a cubic Bezier curve for natural mouse movement."""
    sx, sy = start
    ex, ey = end
    dx, dy = ex - sx, ey - sy

    cp1 = (sx + dx * random.uniform(0.1, 0.4), sy + dy * random.uniform(-0.3, 0.3))
    cp2 = (sx + dx * random.uniform(0.6, 0.9), ey + dy * random.uniform(-0.3, 0.3))

    points = []
    for i in range(steps + 1):
        t = i / steps
        inv = 1 - t
        x = inv**3 * sx + 3 * inv**2 * t * cp1[0] + 3 * inv * t**2 * cp2[0] + t**3 * ex
        y = inv**3 * sy + 3 * inv**2 * t * cp1[1] + 3 * inv * t**2 * cp2[1] + t**3 * ey
        points.append((x, y))
    return points


async def human_move_to(page: Page, target_x: float, target_y: float) -> None:
    """Move mouse to target position along a Bezier curve."""
    current = await page.evaluate(
        "() => ({ x: window._mouseX || 0, y: window._mouseY || 0 })"
    )
    start = (
        current.get("x", random.randint(100, 500)),
        current.get("y", random.randint(100, 400)),
    )
    steps = random.randint(15, 30)
    points = _bezier_curve(start, (target_x, target_y), steps)

    for px, py in points:
        await page.mouse.move(px, py)
        await asyncio.sleep(random.uniform(0.003, 0.015))

    await page.evaluate(
        f"() => {{ window._mouseX = {target_x}; window._mouseY = {target_y}; }}"
    )


async def human_click(page: Page, locator: Locator) -> None:
    """Click an element with human-like mouse movement and timing."""
    try:
        await locator.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass

    box = await locator.bounding_box()
    if not box:
        await locator.click()
        return

    target_x = box["x"] + box["width"] * random.uniform(0.25, 0.75)
    target_y = box["y"] + box["height"] * random.uniform(0.25, 0.75)

    await human_move_to(page, target_x, target_y)
    await asyncio.sleep(random.uniform(0.04, 0.12))
    await page.mouse.click(target_x, target_y)
    await random_delay("click")


async def human_type(page: Page, locator: Locator, text: str) -> None:
    """Type text with randomized per-character delay to mimic human typing."""
    await human_click(page, locator)
    await asyncio.sleep(random.uniform(0.1, 0.3))

    for char in text:
        await page.keyboard.type(char)
        delay = random.uniform(
            settings.human_min_typing_delay, settings.human_max_typing_delay
        )
        if char in (" ", ".", ",", "@"):
            delay *= random.uniform(1.5, 2.5)
        await asyncio.sleep(delay)


async def human_scroll(page: Page, direction: str = "down", distance: int = 0) -> None:
    """Scroll the page in a human-like manner with variable speed."""
    if distance == 0:
        distance = random.randint(200, 600)

    sign = 1 if direction == "down" else -1
    remaining = distance
    while remaining > 0:
        chunk = min(remaining, random.randint(40, 120))
        await page.mouse.wheel(0, chunk * sign)
        remaining -= chunk
        await asyncio.sleep(random.uniform(0.02, 0.08))

    await random_delay("scroll")


async def random_delay(action_type: str = "click") -> None:
    """Wait a randomized amount of time appropriate for the action type."""
    delays = {
        "click": (settings.human_min_click_delay, settings.human_max_click_delay),
        "page": (settings.human_min_page_delay, settings.human_max_page_delay),
        "scroll": (0.3, 0.8),
        "short": (0.1, 0.3),
    }
    lo, hi = delays.get(action_type, (0.3, 1.0))
    await asyncio.sleep(random.uniform(lo, hi))
