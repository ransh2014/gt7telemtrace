import os
import zipfile
from datetime import datetime, timedelta

import pytest

from gt7telem import cli, config
from gt7telem.laps import backup


@pytest.fixture
def laps(tmp_path):
    d = tmp_path / "laps"
    (d / "spa" / "races").mkdir(parents=True)
    (d / "spa" / "a.json").write_text('{"a": 1}')
    (d / "spa" / "races" / "r.json").write_text('{"r": 1}')
    to = tmp_path / "OneDrive" / "TRACE backups"
    to.mkdir(parents=True)
    old = config.load()
    config.save(LAPS_FOLDER=str(d), BACKUP_FOLDER=str(to), BACKUP_EVERY_DAYS=0)
    yield d
    config.save(LAPS_FOLDER=old["LAPS_FOLDER"], BACKUP_FOLDER="", BACKUP_EVERY_DAYS=0)


def _old_auto(when):
    p = backup.folder() / f"laps_auto_{when:%Y%m%d-%H%M%S}.zip"
    p.write_bytes(b"x")
    return p


def test_round_trip_to_an_empty_pc(laps, tmp_path):
    z = config.backup_laps()
    assert z.parent == backup.folder()
    new = tmp_path / "new pc"
    assert backup.restore(z, new) == {"added": 2, "kept": 0, "failed": 0}
    assert (new / "spa/races/r.json").read_text() == '{"r": 1}'
    assert not list(new.rglob("*.part"))


def test_restore_never_overwrites(laps):
    z = config.backup_laps()
    (laps / "spa/a.json").write_text("newer")
    (laps / "spa/races/r.json").unlink()
    assert backup.restore(z) == {"added": 1, "kept": 1, "failed": 0}
    assert (laps / "spa/a.json").read_text() == "newer"


@pytest.mark.parametrize("name", ["../evil.json", "/evil.json", "..\\evil.json", "C:\\evil.json", "a/../../evil.json"])
def test_restore_stays_inside_the_laps_folder(laps, tmp_path, name):
    z = tmp_path / "bad.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr(name, "{}")
        f.writestr("spa/ok.json", "{}")
    assert backup.restore(z) == {"added": 1, "kept": 0, "failed": 1}
    assert not list(tmp_path.rglob("evil.json"))


def test_not_a_backup(laps, tmp_path):
    bad = tmp_path / "x.zip"
    bad.write_text("nope")
    with pytest.raises(ValueError):
        backup.restore(bad)
    with zipfile.ZipFile(bad, "w") as f:
        f.writestr("photo.png", "x")
    with pytest.raises(ValueError):
        backup.restore(bad)


def test_automatic_backup(laps):
    assert backup.run_auto() is None                        # off
    config.save(BACKUP_EVERY_DAYS=7)
    first = backup.run_auto()
    assert first.name.startswith("laps_auto_")
    assert backup.run_auto() is None                        # not yet
    later = datetime.now() + timedelta(days=8)
    assert not backup.due(later)                            # no new laps
    t = (datetime.now() + timedelta(minutes=5)).timestamp()
    os.utime(laps / "spa/a.json", (t, t))
    assert backup.due(later)


def test_old_automatic_backups_go_but_yours_stay(laps):
    mine = config.backup_laps()
    mine = mine.rename(mine.with_name("laps_backup_20200101-000000.zip"))
    old = [_old_auto(datetime(2021, 1, d)) for d in range(1, 8)]
    config.save(BACKUP_EVERY_DAYS=1)
    assert backup.run_auto() is not None
    assert mine.exists() and [p.exists() for p in old] == [False] * 3 + [True] * 4


def test_missing_backup_folder_is_reported(laps, tmp_path):
    gone = tmp_path / "usb"
    config.save(BACKUP_FOLDER=str(gone))
    assert config.backup_laps() is None and "isn't there" in config.last_backup_error
    assert not gone.exists()


def test_cloud_folders(tmp_path):
    (tmp_path / "OneDrive").mkdir()
    (tmp_path / "Dropbox").mkdir()
    got = backup.cloud_folders(tmp_path, {"OneDrive": str(tmp_path / "OneDrive")}, "linux")
    assert got == [("OneDrive", tmp_path / "OneDrive"), ("Dropbox", tmp_path / "Dropbox")]


def test_command_line(laps, capsys):
    assert cli.main(["backup"]) == 0
    z = backup.backups()[0][1]
    (laps / "spa/a.json").unlink()
    assert cli.main(["restore", str(z)]) == 0
    assert "Put back 1 file. 1 file you already had" in capsys.readouterr().out


def test_window(laps):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    from gt7telem.windows.backup_ui import BackupWindow
    w = BackupWindow(root)

    def wait():
        while w.busy:
            root.update()
    w.set_every(7)
    assert config.load()["BACKUP_EVERY_DAYS"] == 7
    w.back_up()
    wait()
    assert w.status.cget("text").startswith("Done. Saved laps_backup_")
    (laps / "spa/a.json").unlink()
    w.put_back(backup.backups()[0][1])
    wait()
    assert (laps / "spa/a.json").exists() and w.status.cget("text").startswith("Put back 1 file.")
    root.destroy()
