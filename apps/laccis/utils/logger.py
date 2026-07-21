"""
laccis/utils/logger.py — simple module-level logger factory.

The FastAPI source used top-level `print()` statements; this factory keeps the
same messages flowing but routes them through Python's standard `logging` so
Django's log handlers pick them up.
"""

import logging


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("laccis")
