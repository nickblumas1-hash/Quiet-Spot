"""Synthetic occupancy so areas without a camera still look realistic.

A daily curve (libraries empty overnight, lunch-to-afternoon peak, evening
cram bump), a weekday/weekend factor, and a little noise. Deterministic per
(area, 5-minute slot) so restarts produce the same history.
"""
import math
import random
from datetime import datetime

SLOT_MIN = 5  # minutes between synthetic readings


def _rhythm(area: dict):
    """Each spot keeps its own daily rhythm: some peak at lunch, some in the evening."""
    rng = random.Random(f"rhythm:{area['id']}")
    return rng.uniform(-2.0, 1.5), rng.uniform(0.2, 0.75)  # afternoon peak shift (h), evening weight


def _daily_curve(hour: float, shift: float = 0.0, evening_weight: float = 0.45) -> float:
    """0..1 occupancy shape over a day (local time)."""
    if hour < 7 or hour >= 24:
        return 0.03
    morning = 0.35 / (1 + math.exp(-(hour - 9.5) * 1.6))           # ramp up after 9
    afternoon = 0.65 * math.exp(-((hour - 14.5 - shift) ** 2) / (2 * 2.2 ** 2))
    evening = evening_weight * math.exp(-((hour - 20) ** 2) / (2 * 1.6 ** 2))
    late_drop = 1 / (1 + math.exp((hour - 22.8) * 2.2))           # empties near close
    return min(1.0, (morning + afternoon + evening) * late_drop + 0.03)


def _weekday_factor(dt: datetime) -> float:
    return {4: 0.8, 5: 0.55, 6: 0.75}.get(dt.weekday(), 1.0)  # Fri, Sat, Sun


def _day_factor(area: dict, dt: datetime) -> float:
    """Each day runs a little busier or quieter, so 'compared to usual' varies."""
    return random.Random(f"{area['id']}:{dt.date().isoformat()}").uniform(0.8, 1.2)


def synthetic_count(area: dict, dt: datetime) -> int:
    """Expected head-count for an area at local datetime dt."""
    slot = int(dt.timestamp() // (SLOT_MIN * 60))
    rng = random.Random(f"{area['id']}:{slot}")
    hour = dt.hour + dt.minute / 60
    peak = min(0.97, area["base"] * 1.15)
    ratio = peak * _daily_curve(hour, *_rhythm(area)) * _weekday_factor(dt) * _day_factor(area, dt)
    ratio *= 1 + rng.uniform(-0.08, 0.08)
    return max(0, min(area["capacity"], round(ratio * area["capacity"])))
