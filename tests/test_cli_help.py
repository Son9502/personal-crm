"""Every command documents itself: `crm help <command>` shows a description and examples."""

import argparse
import tomllib
from pathlib import Path

import pytest

import crm
from crm import cli


def _commands():
    """All command paths, e.g. ["plan"], ["contact", "add"]."""
    paths = []

    def walk(parser, prefix):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, child in action.choices.items():
                    paths.append([*prefix, name])
                    walk(child, [*prefix, name])

    walk(cli.build_parser(), [])
    return paths


def test_top_level_help_lists_every_command(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    top_level = [path[0] for path in _commands() if len(path) == 1]
    assert top_level, "no commands found"
    for name in top_level:
        assert f"\n  {name} " in out, f"{name} missing from `crm help`"


def test_no_arguments_shows_help(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main([])
    assert exit_info.value.code == 0
    assert "Run `crm help <command>`" in capsys.readouterr().out


@pytest.mark.parametrize("path", _commands(), ids=" ".join)
def test_each_command_has_description_and_examples(path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["help", *path])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith(f"usage: crm {' '.join(path)}")
    assert "examples:" in out, f"`crm {' '.join(path)}` has no examples"


def test_version_matches_everywhere(capsys):
    """`crm --version`, the package and pyproject.toml agree (bump them together)."""
    root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    assert crm.__version__ == pyproject
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"Carmen {pyproject}"
