import pytest

from app.chat_guard import ChatBusy, ChatGuard, ChatRateLimited


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_a_student_can_send_up_to_the_limit_within_the_window(clock):
    guard = ChatGuard(per_minute=3, clock=clock)
    for _ in range(3):
        guard.begin(1)
        guard.end(1)
    with pytest.raises(ChatRateLimited) as stopped:
        guard.begin(1)
    assert stopped.value.retry_after == 60


def test_the_wait_shrinks_and_the_limit_lifts_when_the_oldest_message_ages_out(clock):
    guard = ChatGuard(per_minute=2, clock=clock)
    guard.begin(1); guard.end(1)
    clock.now += 20
    guard.begin(1); guard.end(1)
    clock.now += 10
    with pytest.raises(ChatRateLimited) as stopped:
        guard.begin(1)
    assert stopped.value.retry_after == 30  # the first message leaves the window 30 seconds from now
    clock.now += 30
    guard.begin(1)  # allowed again


def test_the_limit_is_per_student(clock):
    guard = ChatGuard(per_minute=1, clock=clock)
    guard.begin(1); guard.end(1)
    guard.begin(2)  # a different student is not affected


def test_a_second_message_while_one_is_in_flight_is_refused_and_does_not_use_up_the_allowance(clock):
    guard = ChatGuard(per_minute=2, clock=clock)
    guard.begin(1)
    with pytest.raises(ChatBusy):
        guard.begin(1)
    guard.end(1)
    guard.begin(1); guard.end(1)  # the refused attempt did not count: both allowed messages still available


def test_ending_a_message_that_never_began_is_harmless(clock):
    ChatGuard(per_minute=1, clock=clock).end(99)


def test_a_limit_of_zero_means_no_limit(clock):
    guard = ChatGuard(per_minute=0, clock=clock)
    for _ in range(50):
        guard.begin(1)
        guard.end(1)


def test_idle_students_are_forgotten(clock):
    guard = ChatGuard(per_minute=5, clock=clock)
    for user in range(100):
        guard.begin(user); guard.end(user)
    clock.now += 61
    guard.begin(1000); guard.end(1000)
    assert guard.tracked() == 1


def test_a_student_is_busy_only_between_begin_and_end(clock):
    guard = ChatGuard(per_minute=5, clock=clock)
    assert guard.is_busy(1) is False
    guard.begin(1)
    assert guard.is_busy(1) is True and guard.is_busy(2) is False
    guard.end(1)
    assert guard.is_busy(1) is False
