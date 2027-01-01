"""launcher.py in the Python source download: it asks before installing, and never touches the user's own Python."""
import importlib.util
import io
import sys
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def src(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("source_launcher", ROOT / "tools" / "source_launcher.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "requirements.txt").write_text("numpy>=1.26,<3\ntextual-plotext>=1.0,<2\npillow>=10\n", encoding="utf-8")
    monkeypatch.setattr(mod, "REQUIREMENTS", str(tmp_path / "requirements.txt"))
    monkeypatch.setattr(mod, "PACKAGES", str(tmp_path / "packages" / "py3"))
    monkeypatch.setattr(sys, "path", list(sys.path))
    return mod


def have(monkeypatch, **versions):
    def version(name):
        if name.replace("-", "_") not in versions:
            raise metadata.PackageNotFoundError(name)
        return versions[name.replace("-", "_")]
    monkeypatch.setattr(metadata, "version", version)


@pytest.mark.parametrize("numpy, ok", [("1.26", True), ("1.26.0", True), ("2.6.0rc1", True), ("1.9.9", False), ("3.0", False)])
def test_versions(src, monkeypatch, numpy, ok):
    have(monkeypatch, numpy=numpy, textual_plotext="1.0.1", pillow="13.0.0")
    assert src.missing() == ([] if ok else ["numpy"])


def test_nothing_is_asked_when_everything_is_there(src, monkeypatch, capsys):
    have(monkeypatch, numpy="2.0", textual_plotext="1.0", pillow="10")
    src.prepare()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("stdin", [Terminal("n\n\n"), Terminal("\n\n"), Terminal(""), io.StringIO("y\n"), None])
def test_installs_nothing_without_a_yes(src, monkeypatch, capsys, stdin):
    have(monkeypatch, numpy="2.0")
    monkeypatch.setattr(src, "install", lambda: pytest.fail("installed without a yes"))
    monkeypatch.setattr(sys, "stdin", stdin)
    with pytest.raises(SystemExit) as e:
        src.prepare()
    out = capsys.readouterr().out
    assert e.value.code == 1 and "textual-plotext, pillow" in out and "requirements.txt" in out


def test_yes_installs_into_its_own_folder(src, monkeypatch):
    have(monkeypatch, numpy="2.0")
    calls = []

    def pip(cmd):
        calls.append(cmd)
        Path(cmd[cmd.index("--target") + 1]).mkdir(parents=True)
        return 0
    monkeypatch.setattr(src.subprocess, "call", pip)
    monkeypatch.setattr(sys, "stdin", Terminal("y\n"))
    src.prepare()
    assert calls[0][:4] == [sys.executable, "-m", "pip", "install"] and Path(src.PACKAGES).is_dir()
    assert sys.path.count(src.PACKAGES) == 1 and not Path(src.PACKAGES + "-new").exists()


def test_a_failed_install_keeps_the_old_one(src, monkeypatch, capsys):
    old = Path(src.PACKAGES) / "numpy.py"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    monkeypatch.setattr(src.subprocess, "call", lambda cmd: 1)
    have(monkeypatch)
    monkeypatch.setattr(sys, "stdin", Terminal("yes\n\n"))
    with pytest.raises(SystemExit):
        src.prepare()
    assert old.read_text() == "old" and "didn't work" in capsys.readouterr().out


def test_every_requirement_can_be_read(src, monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("build_source_zip", ROOT / "tools" / "build_source_zip.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    Path(src.REQUIREMENTS).write_text(build.requirements_text(), encoding="utf-8")
    found = src._requirements()
    assert len(found) == len(build.requirements_text().splitlines()) and all(limits for _, limits in found)
