from unittest.mock import Mock

import httpx
import pytest

from scripts import eval_intents as runner


def limit(header):
    headers = {} if header is None else {"Retry-After": header}
    return runner.FirstTurnLimit(httpx.Response(429, headers=headers))


def test_resume(monkeypatch):
    run = Mock(side_effect=[limit("864"), {"status": "CHECKED"}])
    pause = Mock()
    monkeypatch.setattr(runner, "run_case", run)
    monkeypatch.setattr(runner, "sleep", pause)
    case = {"id": 12}
    result = runner.run_with_wait(None, case, 2)
    assert result == {"status": "CHECKED", "provider_waits_seconds": [869]}
    pause.assert_called_once_with(869)
    assert run.call_count == 2
    assert all(call.args[1] == case for call in run.call_args_list)


@pytest.mark.parametrize("header", [None, "bad", "-2", "0", "1801"])
def test_resume_rejects_unknown_or_excessive_wait(monkeypatch, header):
    pause = Mock()
    monkeypatch.setattr(runner, "run_case", Mock(side_effect=limit(header)))
    monkeypatch.setattr(runner, "sleep", pause)
    with pytest.raises(runner.FirstTurnLimit):
        runner.run_with_wait(None, {"id": 3}, 2)
    pause.assert_not_called()


@pytest.mark.parametrize("retries", [0, 2])
def test_resume_bound(monkeypatch, retries):
    run = Mock(side_effect=limit("30"))
    pause = Mock()
    monkeypatch.setattr(runner, "run_case", run)
    monkeypatch.setattr(runner, "sleep", pause)
    with pytest.raises(runner.FirstTurnLimit):
        runner.run_with_wait(None, {"id": 3}, retries)
    assert run.call_count == retries + 1 and pause.call_count == retries


def test_no_replay_of_other_failures(monkeypatch):
    run = Mock(side_effect=RuntimeError("checkout error"))
    monkeypatch.setattr(runner, "run_case", run)
    with pytest.raises(RuntimeError):
        runner.run_with_wait(None, {"id": 3}, 2)
    assert run.call_count == 1
