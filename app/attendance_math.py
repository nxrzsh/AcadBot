"""Attendance arithmetic. Integers only, so a boundary like exactly 75% is never a rounding accident.

The chat never calculates these; it is handed the results (design 9.4, point 6).
"""


def percentage(held: int, attended: int) -> float | None:
    """Attendance in percent, one decimal. None before any class has been held."""
    if held == 0:
        return None
    return round(attended * 100 / held, 1)


def meets_threshold(held: int, attended: int, threshold: int) -> bool | None:
    """True when attended/held is at least threshold percent. None before any class."""
    if held == 0:
        return None
    return attended * 100 >= threshold * held


def classes_can_miss(held: int, attended: int, threshold: int) -> int | None:
    """How many more classes can be missed and still stay at or above the threshold.

    0 when already below. None when there is no limit (threshold 0) or nothing has been held.
    """
    if held == 0 or threshold == 0:
        return None
    return max((attended * 100 - threshold * held) // threshold, 0)


def classes_needed(held: int, attended: int, threshold: int) -> int | None:
    """How many classes in a row must be attended to reach the threshold. 0 when already there.

    None when it can never be reached (threshold 100 after a missed class).
    """
    shortfall = threshold * held - attended * 100
    if shortfall <= 0:
        return 0
    if threshold >= 100:
        return None
    return -(-shortfall // (100 - threshold))  # ceiling division
