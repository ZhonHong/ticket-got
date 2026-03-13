from __future__ import annotations

import asyncio
import io
import re
import logging
from typing import Optional, Callable, Awaitable

import ddddocr
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance

from config import settings

logger = logging.getLogger(__name__)


class CaptchaSolver:
    def __init__(self):
        self._ocr: Optional[ddddocr.DdddOcr] = None

    def _get_ocr(self) -> ddddocr.DdddOcr:
        if self._ocr is None:
            self._ocr = ddddocr.DdddOcr(show_ad=False)
        return self._ocr

    def _preprocess_image(self, image_bytes: bytes) -> bytes:
        """Enhance captcha image for better OCR accuracy."""
        img = Image.open(io.BytesIO(image_bytes)).convert("L")

        img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)

        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.8)

        img_array = np.array(img)
        threshold = np.mean(img_array) * 0.85
        img_array = ((img_array > threshold) * 255).astype(np.uint8)
        img = Image.fromarray(img_array)

        img = img.filter(ImageFilter.MedianFilter(size=3))

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def solve(self, image_bytes: bytes, preprocess: bool = True) -> str:
        """Solve a captcha image and return the recognized text."""
        try:
            if preprocess:
                processed = self._preprocess_image(image_bytes)
            else:
                processed = image_bytes

            result = self._get_ocr().classification(processed)
            result = result.strip()
            logger.info("Captcha OCR result: '%s'", result)
            return result
        except Exception as e:
            logger.error("Captcha OCR error: %s", e)
            return ""

    def solve_math(self, image_bytes: bytes) -> Optional[str]:
        """Solve a math-based captcha (e.g. '3 + 5 = ?')."""
        raw_text = self.solve(image_bytes)
        return self.evaluate_math_expression(raw_text)

    @staticmethod
    def evaluate_math_expression(text: str) -> Optional[str]:
        """Parse and evaluate a math expression from OCR text."""
        text = text.replace("x", "*").replace("X", "*").replace("×", "*")
        text = text.replace("÷", "/").replace("—", "-")

        match = re.search(r"(\d+)\s*([+\-*/])\s*(\d+)", text)
        if not match:
            logger.warning("Could not parse math captcha: '%s'", text)
            return None

        a, op, b = int(match.group(1)), match.group(2), int(match.group(3))
        ops = {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b != 0 else 0}
        answer = str(ops.get(op, 0))
        logger.info("Math captcha: %d %s %d = %s", a, op, b, answer)
        return answer

    async def async_solve(self, image_bytes: bytes, preprocess: bool = True) -> str:
        """Async wrapper that runs OCR in a thread to avoid blocking the event loop."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.solve, image_bytes, preprocess)

    async def async_solve_math(self, image_bytes: bytes) -> Optional[str]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.solve_math, image_bytes)

    async def async_solve_with_retry(
        self,
        get_image_fn: Callable[[], Awaitable[Optional[bytes]]],
        max_retries: int = 0,
        is_math: bool = False,
        min_length: int = 2,
    ) -> Optional[str]:
        """Async retry wrapper: call get_image_fn() to fetch fresh captcha each attempt."""
        if max_retries <= 0:
            max_retries = settings.captcha_max_retries

        for attempt in range(max_retries):
            image_bytes = await get_image_fn()
            if not image_bytes:
                logger.warning("Empty captcha image on attempt %d", attempt + 1)
                continue

            if is_math:
                result = await self.async_solve_math(image_bytes)
            else:
                result = await self.async_solve(image_bytes)

            if result and len(result) >= min_length:
                return result

            logger.info(
                "Captcha attempt %d/%d failed (result='%s'), retrying...",
                attempt + 1, max_retries, result,
            )

        logger.error("Captcha solving exhausted all %d retries", max_retries)
        return None


captcha_solver = CaptchaSolver()
