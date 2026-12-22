from app.ratelimit import LoginThrottle


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make():
    clock = Clock()
    return LoginThrottle(window=60, max_per_user=5, max_per_ip=20, clock=clock), clock


def test_blocks_after_max_failures_for_one_user_and_reports_wait():
    throttle, clock = make()
    for _ in range(5):
        assert throttle.retry_after("1.1.1.1", "A") == 0
        throttle.record_failure("1.1.1.1", "A")
    assert throttle.retry_after("1.1.1.1", "A") == 60
    clock.t += 25
    assert throttle.retry_after("1.1.1.1", "A") == 35
    clock.t += 35
    assert throttle.retry_after("1.1.1.1", "A") == 0  # window passed


def test_other_user_and_other_ip_are_not_blocked():
    throttle, _ = make()
    for _ in range(5):
        throttle.record_failure("1.1.1.1", "A")
    assert throttle.retry_after("1.1.1.1", "B") == 0
    assert throttle.retry_after("2.2.2.2", "A") == 0


def test_ip_limit_applies_across_usernames():
    throttle, _ = make()
    for i in range(20):
        throttle.record_failure("1.1.1.1", f"U{i}")
    assert throttle.retry_after("1.1.1.1", "NEW") > 0


def test_success_clears_the_user_counter():
    throttle, _ = make()
    for _ in range(4):
        throttle.record_failure("1.1.1.1", "A")
    throttle.record_success("1.1.1.1", "A")
    for _ in range(4):
        throttle.record_failure("1.1.1.1", "A")
    assert throttle.retry_after("1.1.1.1", "A") == 0
