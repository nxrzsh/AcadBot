import pytest

from app.attendance_math import classes_can_miss, classes_needed, meets_threshold, percentage


@pytest.mark.parametrize(
    "held,attended,expected", [(40, 32, 80.0), (3, 1, 33.3), (40, 40, 100.0), (40, 0, 0.0), (0, 0, None)]
)
def test_percentage_is_rounded_to_one_decimal_and_none_without_classes(held, attended, expected):
    assert percentage(held, attended) == expected


def test_worked_example_can_miss():
    # 32 of 40 is 80%. Missing 2 more gives 32/42 = 76.2% (fine); missing 3 gives 32/43 = 74.4% (not).
    assert classes_can_miss(40, 32, 75) == 2


def test_worked_example_needed():
    # 28 of 40 is 70%. Attending the next 8 gives 36/48 = 75% exactly.
    assert classes_needed(40, 28, 75) == 8


def test_below_threshold_cannot_miss_any_more():
    assert classes_can_miss(40, 28, 75) == 0


def test_already_above_needs_nothing():
    assert classes_needed(40, 35, 75) == 0


def test_threshold_zero_means_no_limit():
    assert classes_can_miss(40, 5, 0) is None
    assert classes_needed(40, 5, 0) == 0


def test_threshold_hundred_means_every_class():
    assert classes_can_miss(40, 40, 100) == 0
    assert classes_needed(40, 40, 100) == 0
    assert classes_needed(40, 39, 100) is None  # a missed class can never be recovered


def test_no_classes_held_yet():
    assert classes_can_miss(0, 0, 75) is None
    assert classes_needed(0, 0, 75) == 0
    assert meets_threshold(0, 0, 75) is None


def test_meets_threshold_is_exact_at_the_boundary():
    assert meets_threshold(40, 30, 75) is True  # exactly 75%
    assert meets_threshold(40, 29, 75) is False
    # 2 of 3 is 66.67%, which must not round up to pass a 67% threshold
    assert meets_threshold(3, 2, 67) is False


@pytest.mark.parametrize("threshold", [0, 1, 33, 50, 75, 90, 99, 100])
def test_formulas_agree_with_plain_loops_for_every_small_case(threshold):
    for held in range(1, 26):
        for attended in range(0, held + 1):
            ok = lambda h, a: a * 100 >= threshold * h  # noqa: E731

            skipped = 0
            while ok(held + skipped + 1, attended):
                skipped += 1
                if skipped > 10_000:
                    break
            expected_miss = None if threshold == 0 else (skipped if ok(held, attended) else 0)
            assert classes_can_miss(held, attended, threshold) == expected_miss, (held, attended, threshold)

            needed = 0
            while not ok(held + needed, attended + needed) and needed <= 10_000:
                needed += 1
            expected_need = None if needed > 10_000 else needed
            assert classes_needed(held, attended, threshold) == expected_need, (held, attended, threshold)
