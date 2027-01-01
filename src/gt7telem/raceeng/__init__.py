"""TRACE Race Engineer: strategy planner and live voice engineer (new in 1.7.0).

data.py    recorded race files -> one row per lap
model.py   robust lap-time / fuel fit (tyre wear is inferred from pace only; GT7 sends none)
planner.py stint search, win probability, explanation
live.py    the live engineer (calls, replans, debrief)
radio.py   priority queue that decides when a call may be spoken
The planner and the engineer are pure Python/numpy with no I/O, so the Kotlin port can follow them line by line.
"""
