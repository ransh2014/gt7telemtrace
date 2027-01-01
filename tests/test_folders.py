"""The package is in folders since 2.0.0. Scripts written before that must keep working, and nothing may go missing."""
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

import gt7telem
from gt7telem import moved

SRC = Path(gt7telem.__file__).parent


@pytest.mark.parametrize("old", sorted(moved.MOVED))
def test_every_old_name_is_the_same_module(old):
    new = importlib.import_module(moved.MOVED[old])
    assert importlib.import_module(old) is new and getattr(gt7telem, old.rpartition(".")[2]) is new
    assert new.__name__ == moved.MOVED[old] == new.__spec__.name


def test_the_list_is_complete():
    """A new module in one of the folders needs no entry; one that is listed must be there."""
    for new in moved.MOVED.values():
        assert (SRC / (new.removeprefix("gt7telem.").replace(".", "/") + ".py")).is_file(), new
    loose = {p.stem for p in SRC.glob("*.py")}
    assert loose == {"__init__", "launcher", "cli", "headless", "config", "moved"}, "new modules go in a folder"


def test_old_ways_of_importing():
    code = ("import gt7telem.udp, gt7telem.theme as t; from gt7telem import cars, records as r; from gt7telem.leaderboard import PHYSICS_ERA;"
            "import gt7telem.core.udp as new, gt7telem.look.theme as t2;"
            "assert gt7telem.udp is new and t is t2 and cars.get_car_name and r.scan_laps and PHYSICS_ERA; print('same')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.stdout.strip() == "same", out.stderr


def test_the_old_command_still_runs():
    out = subprocess.run([sys.executable, "-m", "gt7telem.add_car"], input="", capture_output=True, text=True, timeout=120)
    assert "Add a car" in out.stdout


def test_unknown_names_still_fail():
    with pytest.raises(AttributeError):
        gt7telem.not_a_module
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("gt7telem.not_a_module")


def test_data_files_moved_along():
    from gt7telem.data import cars, tracks
    from gt7telem.look import theme
    from gt7telem.sound import sounds
    assert cars._CSV_PATH.is_file() and tracks._CSV_PATH.is_file() and sounds.CHEER.is_file() and len(list(theme.FONT_DIR.glob("*.ttf"))) == 7
