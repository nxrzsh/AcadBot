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


# ---- the staff sign-up limit counts every attempt, not only failures ----------------------


def make_signup(max_per_window=3, window=3600):
    from app.ratelimit import SignupThrottle

    clock = Clock()
    return SignupThrottle(window=window, max_per_ip=max_per_window, clock=clock), clock


def test_signup_attempts_up_to_the_limit_pass_then_the_next_waits():
    throttle, clock = make_signup()
    for _ in range(3):
        assert throttle.retry_after("1.1.1.1") == 0
        throttle.record("1.1.1.1")
    assert throttle.retry_after("1.1.1.1") == 3600
    clock.t += 600
    assert throttle.retry_after("1.1.1.1") == 3000  # counts down, so Retry-After is honest


def test_signup_limit_is_per_address_and_frees_up_after_the_window():
    throttle, clock = make_signup()
    for _ in range(3):
        throttle.record("1.1.1.1")
    assert throttle.retry_after("2.2.2.2") == 0
    clock.t += 3600
    assert throttle.retry_after("1.1.1.1") == 0


def test_signup_limit_of_zero_means_off():
    throttle, _ = make_signup(max_per_window=0)
    for _ in range(50):
        throttle.record("1.1.1.1")
    assert throttle.retry_after("1.1.1.1") == 0


def test_signup_throttle_forgets_old_addresses_so_memory_stays_bounded():
    from app import ratelimit

    throttle, clock = make_signup(max_per_window=1)
    for n in range(ratelimit.MAX_TRACKED_KEYS + 5):
        throttle.record(f"10.0.{n // 250}.{n % 250}")
    clock.t += 3600
    throttle.record("9.9.9.9")  # the clean-up runs on record
    assert len(throttle._hits) <= 2
