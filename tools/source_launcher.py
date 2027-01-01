"""
launcher.py -- TRACE entry point. Run this directly: python launcher.py

It sits next to the gt7telem/ folder, so `import gt7telem` works without
installing TRACE itself. The first time, if a library TRACE needs is missing,
it asks before installing anything. The libraries go into the "packages"
folder next to this file, never into your own Python, so deleting this folder
removes everything. Prefer to do it yourself? pip install -r requirements.txt
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = os.path.join(HERE, "requirements.txt")
# one folder per Python version: compiled libraries only work with the version they were installed for
PACKAGES = os.path.join(HERE, "packages", "py%d.%d" % sys.version_info[:2])


def _numbers(version):
    return [int(n) for n in re.findall(r"\d+", re.split(r"[a-z+]", version.lower())[0])]


def _compare(a, b):
    a, b = _numbers(a), _numbers(b)
    size = max(len(a), len(b))
    a, b = a + [0] * (size - len(a)), b + [0] * (size - len(b))
    return (a > b) - (a < b)


def _requirements():
    """[(name, [(">=", "1.26"), ("<", "3")])] from requirements.txt."""
    found = []
    with open(REQUIREMENTS, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*([A-Za-z0-9._-]+)\s*(.*)", line.split("#")[0])
            if m:
                found.append((m.group(1), re.findall(r"(>=|<)\s*([\w.]+)", m.group(2))))
    return found


def missing():
    """The libraries that are not installed, or are too old or too new for TRACE."""
    from importlib import metadata
    out = []
    for name, limits in _requirements():
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            out.append(name)
            continue
        if any(_compare(have, v) < 0 if op == ">=" else _compare(have, v) >= 0 for op, v in limits):
            out.append(name)
    return out


def install():
    """Install requirements.txt into PACKAGES. It only replaces what was there once everything has downloaded."""
    fresh = PACKAGES + "-new"
    shutil.rmtree(fresh, ignore_errors=True)
    done = subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--prefer-binary",
                            "--target", fresh, "-r", REQUIREMENTS]) == 0
    if done:
        old = PACKAGES + "-old"
        shutil.rmtree(old, ignore_errors=True)
        if os.path.isdir(PACKAGES):
            os.replace(PACKAGES, old)   # fails, and changes nothing, while another TRACE window is using it
        os.replace(fresh, PACKAGES)
        shutil.rmtree(old, ignore_errors=True)
    else:
        shutil.rmtree(fresh, ignore_errors=True)
    return done


def _stop(message):
    print("\n" + message)
    if sys.stdin and sys.stdin.isatty():
        try:
            input("\nPress Enter to close.")   # opened with a double-click, the window would vanish with the message
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(1)


def prepare():
    """Make sure the libraries are there, asking first."""
    by_hand = "To install them yourself:\n    %s -m pip install -r requirements.txt" % (
        "python" if os.name == "nt" else "python3")
    if sys.version_info < (3, 10):
        _stop("TRACE needs Python 3.10 or newer. This is Python %d.%d." % sys.version_info[:2])
    if os.path.isdir(PACKAGES):
        sys.path.insert(1, PACKAGES)   # after this folder, before your own Python's libraries
    need = missing()
    if not need:
        return
    print("TRACE needs a few libraries that are missing or the wrong version:\n    " + ", ".join(need))
    if not (sys.stdin and sys.stdin.isatty()):
        _stop(by_hand)
    print("They can be downloaded from pypi.org into this folder:\n    " + PACKAGES)
    print("That takes about 250 MB. Your own Python is not changed.")
    try:
        answer = input("Install them now? (y/n) ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer not in ("y", "yes"):
        _stop("Nothing was installed. " + by_hand)
    try:
        done = install()
    except OSError as e:
        print(e)
        done = False
    if not done:
        _stop("That didn't work; the lines above say why. Close any other TRACE window, check your internet connection and run this again.\n"
              "If it says there is no pip: on Ubuntu or Debian run  sudo apt install python3-pip\n" + by_hand)
    if PACKAGES not in sys.path:
        sys.path.insert(1, PACKAGES)
    import importlib
    importlib.invalidate_caches()
    print("\nDone. Opening TRACE...")


if __name__ == "__main__":
    prepare()
    from gt7telem.launcher import main
    main()
