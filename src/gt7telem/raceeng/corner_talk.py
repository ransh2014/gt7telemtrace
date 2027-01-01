"""Which corner cost the time, using TRACE's existing corner analysis (corners.py)."""

from __future__ import annotations

from ..analysis import corners


def corner_fn(samples, best_samples):
    """(turn, seconds lost there, turns ordered by how much speed is scrubbed off) or None."""
    try:
        lap, ref = corners.frame_from_samples(samples), corners.frame_from_samples(best_samples)
        if lap is None or ref is None:
            return None
        found, ref_found, deltas = corners.match_corners(lap, ref)
        if not found:
            return None
        entry = {}
        d = ref.sort_values("track_position")
        for c in ref_found:
            if c.brake_pos is None:
                continue
            at = d[d["track_position"] >= c.brake_pos]
            if len(at):
                entry[c.number] = float(at["speed_kmh"].iloc[0]) - c.min_speed
        turns = [n for n, _drop in sorted(entry.items(), key=lambda kv: (-kv[1], kv[0]))]
        worst = max((x for x in deltas if x.time_s is not None), key=lambda x: x.time_s, default=None)
        if worst is None:
            return (None, 0.0, turns)
        return (worst.ref_number, float(worst.time_s), turns)
    except Exception:
        return None
