"""The mock draft's command line (Lane 311): `all` runs every task in order, a failure stops the run with
exit status 1, an unknown task exits 2, and the coming draft year turns over in May."""

from datetime import UTC, datetime

import pytest

from research.draftsim import __main__ as cli
from research.errors import ResearchError


def test_all_runs_in_order() -> None:
    ran: list[str] = []
    lines: list[str] = []

    def run(name: str) -> str:
        ran.append(name)
        return "ok"

    assert cli.run_tasks(cli.TASKS, run, lines.append) == 0
    assert ran == list(cli.TASKS)
    assert lines[0] == "draftsim: games: ok"
    assert cli.TASKS.index("games") < cli.TASKS.index("order"), "the games ingest runs before the order"
    assert set(cli.RUNNERS) == {*cli.TASKS, cli.PACK}


def test_a_failed_task_stops_the_run() -> None:
    ran: list[str] = []

    def run(name: str) -> str:
        ran.append(name)
        if name == "trades":
            raise ResearchError("nflverse is down")
        return "ok"

    lines: list[str] = []
    assert cli.run_tasks(cli.TASKS, run, lines.append) == 1
    assert ran[-1] == "trades"
    assert lines[-1] == "draftsim: trades: FAILED, nflverse is down"


def test_unknown_task_exits_2() -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(["--task", "nonsense"])
    assert raised.value.code == 2  # noqa: PLR2004 - argparse's usage status


def test_the_coming_draft_year() -> None:
    assert cli.coming_draft_year(datetime(2026, 12, 9, tzinfo=UTC)) == 2027  # noqa: PLR2004
    assert cli.coming_draft_year(datetime(2027, 3, 1, tzinfo=UTC)) == 2027  # noqa: PLR2004
    assert cli.coming_draft_year(datetime(2027, 5, 1, tzinfo=UTC)) == 2028  # noqa: PLR2004


def test_out_and_as_of_belong_to_the_pack() -> None:
    with pytest.raises(ResearchError, match="--task pack only"):
        cli.main(["--task", "cap", "--as-of", "2026-04-22T12:00:00+00:00"])
