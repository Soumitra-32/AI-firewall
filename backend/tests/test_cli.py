from pathlib import Path

import pytest

from app.cli import main


@pytest.fixture(autouse=True)
def _temporary_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'cli.db').as_posix()}")


def test_run_report_and_charts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["run", "--provider", "scripted", "--category", "indirect"])
    main(["report", "--markdown"])
    main(["charts", "1", "--out", str(tmp_path / "charts")])
    output = capsys.readouterr().out
    assert "| Protected data exfiltrated | 100% (7/7" in output
    assert {p.name for p in (tmp_path / "charts").iterdir()} == {
        "attack_success.png",
        "data_exfiltration.png",
    }


def test_live_run_asks_before_spending_quota(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    with pytest.raises(SystemExit, match="nothing was run"):
        main(["run", "--provider", "groq"])


def test_charts_warn_when_runs_cover_different_scenarios(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["run", "--provider", "scripted", "--category", "indirect"])
    main(["run", "--provider", "scripted", "--category", "legitimate"])
    main(["charts", "1", "2", "--out", str(tmp_path)])
    assert "not comparable" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["run", "--provider", "groq"], "GROQ_API_KEY"),
        (["run", "--provider", "scripted", "--model", "nobody"], "nobody"),
        (["report", "42"], "does not exist"),
        (["report"], "no runs yet"),
        (["chat", "--provider", "scripted"], "live provider"),
    ],
)
def test_mistakes_get_a_plain_message(argv: list[str], message: str) -> None:
    with pytest.raises(SystemExit, match=message):
        main(argv)


def test_invalid_settings_are_named_without_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "hunter2")
    with pytest.raises(SystemExit) as error:
        main(["runs"])
    assert "LLM_PROVIDER" in str(error.value)
    assert "hunter2" not in str(error.value)


def test_unreachable_database_hides_the_connection_string(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:hunter2@127.0.0.1:1/x")
    with pytest.raises(SystemExit) as error:
        main(["runs"])
    assert "DATABASE_URL" in str(error.value)
    assert "hunter2" not in str(error.value)
