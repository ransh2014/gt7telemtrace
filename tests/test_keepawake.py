import os

from gt7telem.core import keepawake


def test_macos_caffeinate_is_tied_to_this_process(monkeypatch):
    calls = []

    class FakeProc:
        def terminate(self):
            calls.append("terminate")

    def fake_popen(cmd):
        calls.append(cmd)
        return FakeProc()

    monkeypatch.setattr(keepawake.sys, "platform", "darwin")
    monkeypatch.setattr(keepawake.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(keepawake, "_on", False)
    monkeypatch.setattr(keepawake, "_proc", None)

    keepawake.set_awake(True)
    # -w <pid>: caffeinate exits with TRACE even if TRACE crashes or is killed
    assert calls[0] == ["caffeinate", "-i", "-w", str(os.getpid())]
    keepawake.set_awake(True)          # repeat call is a no-op
    assert len(calls) == 1
    keepawake.set_awake(False)
    assert calls[-1] == "terminate"


def test_windows_holds_the_screen_only_while_asked(monkeypatch):
    import ctypes
    import types
    flags = []
    kernel32 = types.SimpleNamespace(SetThreadExecutionState=flags.append)
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr(keepawake.sys, "platform", "win32")
    monkeypatch.setattr(keepawake, "_on", False)
    monkeypatch.setattr(keepawake, "_screen", False)
    keepawake.set_awake(True)                  # window open, no telemetry: screen may turn off
    keepawake.set_awake(True, screen=True)     # telemetry flowing
    keepawake.set_awake(True, screen=True)     # repeat call is a no-op
    keepawake.set_awake(True)                  # telemetry stopped
    keepawake.set_awake(False, screen=True)    # off always means off
    assert flags == [0x80000001, 0x80000003, 0x80000001, 0x80000000]


def test_macos_swaps_the_hold_when_the_screen_flag_changes(monkeypatch):
    calls = []

    class FakeProc:
        def terminate(self):
            calls.append("terminate")

    monkeypatch.setattr(keepawake.sys, "platform", "darwin")
    monkeypatch.setattr(keepawake.subprocess, "Popen", lambda cmd: calls.append(cmd) or FakeProc())
    monkeypatch.setattr(keepawake, "_on", False)
    monkeypatch.setattr(keepawake, "_screen", False)
    monkeypatch.setattr(keepawake, "_proc", None)
    keepawake.set_awake(True)
    keepawake.set_awake(True, screen=True)
    assert "-d" not in calls[0] and "-d" in calls[1] and calls[2] == "terminate"
    keepawake.set_awake(False)
    assert calls[3:] == ["terminate"]


def test_linux_inhibit_ends_with_this_process():
    cmd = keepawake._linux_inhibit_cmd(4242, which=lambda name: "/usr/bin/" + name)
    assert cmd[0] == "systemd-inhibit" and "--what=idle:sleep" in cmd
    # the loop only runs while the TRACE pid exists, so a crash can't leave the PC unable to sleep
    assert "kill -0 4242" in cmd[-1]


def test_linux_without_systemd_inhibit_does_nothing():
    assert keepawake._linux_inhibit_cmd(1, which=lambda name: None) is None


def test_linux_set_awake_spawns_and_stops(monkeypatch):
    calls = []

    class FakeProc:
        def terminate(self):
            calls.append("terminate")

    monkeypatch.setattr(keepawake.sys, "platform", "linux")
    monkeypatch.setattr(keepawake, "_linux_inhibit_cmd", lambda pid, which=None: ["systemd-inhibit", "x"])
    monkeypatch.setattr(keepawake.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd) or FakeProc())
    monkeypatch.setattr(keepawake, "_on", False)
    monkeypatch.setattr(keepawake, "_proc", None)
    keepawake.set_awake(True)
    assert calls == [["systemd-inhibit", "x"]]
    keepawake.set_awake(False)
    assert calls[-1] == "terminate"


def test_keep_awake_setting_defaults_on():
    from gt7telem import config
    assert config._DEFAULTS["KEEP_AWAKE_ENABLED"] is True
