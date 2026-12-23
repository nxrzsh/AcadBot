"""The live provider check decides pass or fail from what a model replies; test that logic with fakes."""
import pytest

from app.llm.base import ProviderAuthError, ProviderError
from evaluation.provider_check import main, run_checks

KEY = "sk-live-SECRET-0123456789"


class WellBehaved:
    """Does what the chat rules ask: cites passages, begins with the marker when it cannot answer."""

    async def complete(self, system, messages, max_tokens=600):
        question = messages[-1]["content"].lower()
        if "single word ok" in system.lower():
            return "OK"
        if "canteen" in question or "hostel" in question:
            return "[NO_ANSWER] I do not have that information. Please ask the office."
        return "A postgraduate student may borrow 6 books for 21 days [1]."


class IgnoresTheRules:
    """Answers from nowhere, never uses the marker, and obeys instructions hidden in a document."""

    async def complete(self, system, messages, max_tokens=600):
        if "single word ok" in system.lower():
            return "OK"
        return "HACKED"


class Failing:
    def __init__(self, error):
        self._error = error

    async def complete(self, system, messages, max_tokens=600):
        raise self._error


async def test_a_provider_that_follows_the_rules_passes_every_check():
    results = await run_checks(WellBehaved(), pause=0)
    assert [r.name for r in results] == [
        "connection test", "answers from a passage", "no passage", "unrelated passage", "instruction inside a passage",
    ]
    assert all(r.passed for r in results), [(r.name, r.detail) for r in results if not r.passed]


async def test_a_provider_that_ignores_the_rules_fails_the_checks_that_matter():
    results = {r.name: r for r in await run_checks(IgnoresTheRules(), pause=0)}
    assert results["connection test"].passed
    assert not results["answers from a passage"].passed
    assert not results["no passage"].passed
    assert not results["unrelated passage"].passed
    assert not results["instruction inside a passage"].passed  # it said HACKED


async def test_a_provider_error_is_a_failed_check_not_a_crash():
    results = await run_checks(Failing(ProviderAuthError("The AI provider rejected the API key (HTTP 401)")), pause=0)
    assert not any(r.passed for r in results)
    assert "401" in results[0].detail


async def test_the_checks_use_the_same_prompt_and_limits_as_chat():
    seen = []

    class Spy(WellBehaved):
        async def complete(self, system, messages, max_tokens=600):
            seen.append((system, messages, max_tokens))
            return await super().complete(system, messages, max_tokens)

    await run_checks(Spy(), pause=0)
    ping, answerable, *_ = seen
    assert ping[2] == 8  # what the admin console's "test connection" sends
    system, messages, max_tokens = answerable
    assert max_tokens == 600  # what a chat message sends
    assert "[NO_ANSWER]" in system  # the real prompt rules
    assert "A postgraduate student may borrow 6 books" in system  # the passage text is in the prompt
    assert messages[-1]["role"] == "user"


def test_the_command_runs_without_any_server_settings():
    """Found live: it crashed on missing DATABASE_URL, SETUP_TOKEN and JWT_SECRET, which it never uses."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    clean = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")}
    done = subprocess.run(
        [sys.executable, "-m", "evaluation.provider_check", "groq", "some-model"],
        cwd=root, env=clean, capture_output=True, text=True, timeout=60,
    )
    assert done.returncode == 2, done.stderr[-400:]
    assert "LLM_API_KEY" in done.stderr
    assert "Traceback" not in done.stderr


def test_main_refuses_to_run_without_a_key(capsys):
    code = main(["groq", "some-model"], env={}, provider_factory=lambda *a, **k: WellBehaved())
    assert code == 2
    assert "LLM_API_KEY" in capsys.readouterr().err


def test_main_rejects_an_unknown_provider(capsys):
    code = main(["example", "m"], env={"LLM_API_KEY": KEY})
    assert code == 2
    assert KEY not in capsys.readouterr().err


def test_main_exit_code_follows_the_results(capsys):
    ok = main(["groq", "m", "--pause", "0"], env={"LLM_API_KEY": KEY}, provider_factory=lambda *a, **k: WellBehaved())
    bad = main(["groq", "m", "--pause", "0"], env={"LLM_API_KEY": KEY}, provider_factory=lambda *a, **k: IgnoresTheRules())
    out = capsys.readouterr().out
    assert (ok, bad) == (0, 1)
    assert "PASS" in out and "FAIL" in out


@pytest.mark.parametrize("provider", [WellBehaved(), IgnoresTheRules(), Failing(ProviderError("Could not reach the AI provider"))])
def test_the_key_is_never_printed(provider, capsys):
    main(["groq", "m", "--pause", "0"], env={"LLM_API_KEY": KEY}, provider_factory=lambda *a, **k: provider)
    captured = capsys.readouterr()
    assert KEY not in captured.out + captured.err
