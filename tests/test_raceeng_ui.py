"""The planner window and Dashboard panel, built hidden and read back. Skipped without a display."""
import gc
import json
import time
import tkinter as tk

import pytest
from _race_sim import laps

from gt7telem import config
from gt7telem.web.webui_server import build_frame
from gt7telem.windows import engineer_panel, planner_ui


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.withdraw()
    yield r
    r.destroy()
    gc.collect()          # free Tk variables here, not later on a worker thread


def race_file(tmp_path):
    samples, t = [], 0.0
    for lp in laps(n=36, stint=12, compounds=("Medium", "Hard", "Soft")):
        samples += [{"lap_number": lp["lap"], "t": t + lp["time_s"] * i / 20, "speed_kmh": 200,
                     "fuel_remaining": lp["fuel_start"] - lp["fuel_used"] * i / 20} for i in range(20)]
        t += lp["time_s"]
    path = tmp_path / "race_demo_20260101_000000.json"
    path.write_text(json.dumps({"samples": samples}), encoding="utf-8")
    return path


def test_planner_window_plans_and_draws(root, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "save", lambda **_k: True)          # never touch the real settings
    win = planner_ui.PlannerWindow(root, tmp_path)
    win.withdraw()
    win.add_file(race_file(tmp_path))
    win.files[0] = (win.files[0][0], ["Medium", "Hard", "Soft"])
    for key, value in (("laps", "40"), ("stops", "1"), ("required", "Medium, Hard"), ("minutes", "0")):
        win.entries[key].delete(0, "end")
        win.entries[key].insert(0, value)
    win._run()
    end = time.time() + 30
    while win.plan is None and time.time() < end:
        root.update()
        time.sleep(0.02)
    text = win.text.get("1.0", "end")
    assert win.plan.ok and "#1" in text and "Why #1" in text and "Confidence" in text
    assert win.canvas.find_all()                                    # the lap-time chart drew something


def test_panel_shows_the_call_in_large_type(root):
    pressed = []
    panel = engineer_panel.EngineerPanel(root, pressed.append, lambda: None)
    panel.show({"text": "Box, box.", "urgent": True, "box": 8, "service": "Fuel to 62.", "target": 7.4,
                "muted": True, "racing": True})
    assert panel.call.cget("text") == "Box, box."
    assert panel.info.cget("text") == "BOX LAP 8  Fuel to 62.   SAVE FUEL: 7.4 / LAP   MUTED"
    assert panel.buttons["mute"].cget("text") == "UNMUTE"
    panel.buttons["fuel"].invoke()
    panel.buttons["mute"].invoke()
    assert pressed == ["fuel", "mute"]


def test_web_frame_carries_the_banner_fields():
    f = build_frame({}, {"engineer": {"text": "Box, box.", "urgent": True, "box": 8, "service": "", "target": None}})
    assert (f["eng"], f["engu"], f["engs"]) == ("Box, box.", True, "BOX LAP 8")
    assert build_frame({}, {})["eng"] == ""


def test_planner_keeps_decimals_for_the_live_engineer(root, tmp_path, monkeypatch):
    from gt7telem.raceeng import controller
    saved = {}
    monkeypatch.setattr(config, "save", lambda **k: saved.update(k) or True)
    win = planner_ui.PlannerWindow(root, tmp_path)
    win.withdraw()
    win.add_file(race_file(tmp_path))
    for key, value in (("pit", "22.8"), ("rate", "0.9"), ("tyre", "4.7"), ("stops", "1"), ("required", "medium")):
        win.entries[key].delete(0, "end")
        win.entries[key].insert(0, value)
    win._run()
    cfg = {k: config._coerce(k, v) for k, v in {**config._DEFAULTS, **saved}.items()}
    monkeypatch.setattr(config, "load", lambda: cfg)
    s = controller.setup_from_config()
    assert (s.pit_loss_s, s.refuel_rate, s.tyre_change_s, s.mandatory_stops) == (22.8, 0.9, 4.7, 1)
    assert s.required == ("Medium",)


def test_planner_saves_the_race_rules_without_a_recorded_race(root, tmp_path, monkeypatch):
    cfg = dict(config._DEFAULTS)
    monkeypatch.setattr(config, "load", lambda: cfg)
    monkeypatch.setattr(config, "save", lambda **k: cfg.update(k) or True)

    def plan(laps, minutes):
        win = planner_ui.PlannerWindow(root, tmp_path)
        win.withdraw()
        shown = win.entries["laps"].get()
        for key, value in (("laps", laps), ("minutes", minutes)):
            win.entries[key].delete(0, "end")
            win.entries[key].insert(0, value)
        win._run()
        assert "Race rules saved" in win.status.cget("text")
        win.destroy()
        return shown

    plan("0", "60")
    assert cfg["ENGINEER_RACE_MINUTES"] == 60.0
    assert plan("15", "60") == "0" and cfg["ENGINEER_RACE_MINUTES"] == 0.0      # a race in laps isn't a timed one


def test_planner_practice_plan_and_timed_stops(root, tmp_path, monkeypatch):
    from gt7telem.raceeng import controller
    from gt7telem.raceeng.pits import PitStore
    store = PitStore(tmp_path / "pits.json")
    monkeypatch.setattr(controller, "pit_file", lambda: store)
    races = tmp_path / "spa" / "races"
    races.mkdir(parents=True)
    path = race_file(races)
    win = planner_ui.PlannerWindow(root, tmp_path)
    win.withdraw()
    win._use_timed()
    win.add_file(path)
    win._use_timed()
    assert "No timed stops" in win.status.cget("text")
    store.add("spa", {"pit_loss_s": 23.4, "refuel_rate": 7.0})
    win._use_timed()
    assert win.entries["pit"].get() == "23.4" and win.entries["rate"].get() == "7.0"
    win.entries["required"].insert(0, "wet, medium")
    win._practice()
    text = win.text.get("1.0", "end")
    assert "PRACTICE PLAN" in text and "Wet: 10 laps in one go" in text


def test_every_question_has_a_button(root):
    from gt7telem.raceeng.live import QUESTIONS
    panel = engineer_panel.EngineerPanel(root, lambda _c: None, lambda: None)
    assert set(QUESTIONS) <= set(panel.buttons)


def test_dashboard_strip_is_slim_and_everything_is_in_its_window(root, monkeypatch):
    from gt7telem.raceeng.drive import COMMANDS
    from gt7telem.raceeng.drive import QUESTIONS as DRIVE_QUESTIONS
    from gt7telem.raceeng.live import QUESTIONS
    saved, pressed = {}, []
    monkeypatch.setattr(config, "save", lambda **k: saved.update(k) or True)
    monkeypatch.setattr(config, "load", lambda: {**config._DEFAULTS, **saved})
    panel = engineer_panel.EngineerPanel(root, pressed.append, lambda: None, lambda: None, lambda: None, lambda: None, lambda: None)
    assert not panel.all.winfo_manager()
    state = {"text": "", "urgent": False, "box": None, "service": "", "target": None, "muted": False, "racing": True, "ask_wear": True}
    panel.show(state)
    assert panel.wear.winfo_manager() and not panel.info.winfo_manager()
    panel.show({**state, "ask_wear": False, "muted": True})
    assert not panel.wear.winfo_manager() and panel.info.winfo_manager() and panel.mute.cget("text") == "UNMUTE"
    panel.open_window()
    w = panel.window
    w.withdraw()
    assert {*QUESTIONS, *DRIVE_QUESTIONS, *COMMANDS, "talk", "repeat", "mute", "pitted", "yes", "no"} - {"corner", "target"} <= set(w.buttons)
    w.buttons["mood"].invoke()
    assert pressed == ["mood"] and [t for t, _c in panel.links] == ["ENGINEER SETUP", "STRATEGY PLANNER", "SETUP LAB", "RACE SCREEN"]
    panel.set_full(True)
    assert panel.all.winfo_manager() and saved["ENGINEER_FULL"] and engineer_panel.EngineerPanel(root, print, print).full
    panel.set_full(False)
    assert not panel.all.winfo_manager()
    panel.show({**state, "text": "Box, box."})
    assert w.call.cget("text") == "Box, box."
    w.destroy()
    panel.show(state)
