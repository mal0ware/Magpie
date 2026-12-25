"""A zero or negative count must be refused. `pull --last 0` used to download
the whole library and `free --keep -1` deleted every video."""

import argparse

import pytest

from magpie import setup as setup_cli
from magpie.manage import cli as manage_cli
from magpie.pipeline import cli as pipeline_cli
from magpie.search import cli as search_cli
from magpie.sources import cli as sources_cli


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    for module in (sources_cli, pipeline_cli, manage_cli, search_cli, setup_cli):
        module.register(sub)
    return parser


@pytest.mark.parametrize("argv", [
    ["pull", "--last", "0"], ["pull", "--last", "-5"], ["fetch", "--last", "0"],
    ["transcribe", "--last", "-1"], ["look", "--last", "0"], ["comments", "--last", "-1"],
    ["copy", "--last", "0"], ["sync", "--limit", "0"], ["free", "--keep", "-1"],
    ["setup", "--pull", "-1"], ["search", "x", "--limit", "-1"], ["search", "x", "--limit", "0"],
])
def test_counts_that_mean_everything_are_refused(argv, capsys):
    with pytest.raises(SystemExit):
        _parser().parse_args(argv)
    assert "must be at least" in capsys.readouterr().err


def test_ordinary_counts_still_parse():
    parse = _parser().parse_args
    assert parse(["pull", "--last", "5"]).last == 5
    assert parse(["pull", "--all"]).last is None
    assert parse(["free", "--keep", "0"]).keep == 0
    assert parse(["sync", "--limit", "40"]).limit == 40
    assert parse(["setup"]).pull == 0
    assert parse(["setup", "--pull", "0"]).pull == 0
    assert parse(["search", "x", "--limit", "3"]).limit == 3
