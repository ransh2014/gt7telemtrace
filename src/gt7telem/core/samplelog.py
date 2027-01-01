"""A race recording held in memory as packed numbers instead of one dict per sample.

A race is kept in memory until it ends, and a sample dict costs about 3.5 KB, so an hour at 60 Hz used to need most of a
gigabyte. Here a sample is one row of 32-bit integers (about 0.3 KB). It still reads like a list of dicts, and every value
comes back equal to what went in: a sample that can't be packed exactly is kept as the dict it was.
"""

from __future__ import annotations

import json
from array import array
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from struct import Struct
from struct import error as struct_error

SCALE = 10000.0            # sample_dict rounds to 4 decimals, so value * 10000 is a whole number
BLOCK = 4096               # rows per block: growing never copies the whole recording
BATCH = 512                # samples packed together when a file is read
RAW_BLOCK = 64             # samples kept as dicts before packing is tried again


_KINDS = {float: "f", int: "i", bool: "b", str: "s", list: "v"}


class _Schema:
    """What the columns of a block are: "f" number, "i" integer, "b" bool, "s" text, "v" list of raw 32-bit floats.
    The numbers come first in a row, so a sample is checked and packed a group at a time."""
    __slots__ = ("keys", "types", "at", "width", "vec", "floats", "ints", "texts", "vecs")

    def __init__(self, sample):
        self.keys, self.types = tuple(sample), tuple(map(type, sample.values()))
        where = {"f": [], "i": [], "s": [], "v": []}
        for i, t in enumerate(self.types):
            where["i" if t is bool else _KINDS[t]].append(i)          # KeyError: a value that can't be packed
        self.floats, self.ints, self.texts, self.vecs = where["f"], where["i"], where["s"], where["v"]
        self.at, self.vec, self.width = {}, {}, 0
        for i in self.floats + self.ints + self.texts + self.vecs:
            k, kind = self.keys[i], _KINDS[self.types[i]]
            self.at[k] = (kind, self.width)
            n = 1
            if kind == "v":
                n = len(sample[k])
                self.vec[k] = (Struct(f"{n}f"), Struct(f"{n}i"), n)
            self.width += n


class Row(Mapping):
    """One sample. Reads like the dict that was appended; columns are only unpacked when asked for."""
    __slots__ = ("_log", "_schema", "_cells", "_base")

    def __init__(self, log, schema, cells, base):
        self._log, self._schema, self._cells, self._base = log, schema, cells, base

    def __getitem__(self, key):
        kind, col = self._schema.at[key]
        if kind == "v":
            floats, ints, count = self._schema.vec[key]
            at = self._base + col
            return list(floats.unpack(ints.pack(*self._cells[at:at + count])))
        n = self._cells[self._base + col]
        if kind == "f":
            return n / SCALE
        if kind == "i":
            return n
        if kind == "s":
            return self._log._texts[n]
        return bool(n)

    def get(self, key, default=None):
        return self[key] if key in self._schema.at else default

    def __contains__(self, key):
        return key in self._schema.at

    def __iter__(self):
        return iter(self._schema.keys)

    def __len__(self):
        return len(self._schema.keys)

    def __repr__(self):
        return repr(dict(self))


class _Slice(Sequence):
    __slots__ = ("_log", "_range")

    def __init__(self, log, rng):
        self._log, self._range = log, rng

    def __len__(self):
        return len(self._range)

    def __getitem__(self, i):
        return _Slice(self._log, self._range[i]) if isinstance(i, slice) else self._log[self._range[i]]

    def __iter__(self):
        return map(self._log.__getitem__, self._range)


class SampleLog(Sequence):
    __slots__ = ("_blocks", "_starts", "_n", "_texts", "_codes", "_schemas")

    def __init__(self, samples=()):
        self._blocks = []          # [schema, cells] packed, or [None, [dict, ...]]
        self._starts = []          # index of each block's first sample
        self._n = 0
        self._texts, self._codes, self._schemas = [], {}, []
        for s in samples:
            self.append(s)

    def __len__(self):
        return self._n

    # -- writing ---------------------------------------------------------------------------------
    def _text(self, v):
        code = self._codes.get(v)
        if code is None:
            code = self._codes[v] = len(self._texts)
            self._texts.append(v)
        return code

    def _pack(self, schema, sample):
        """The sample as one row, or None when it doesn't fit the schema exactly."""
        vals = tuple(sample.values())
        if tuple(map(type, vals)) != schema.types or tuple(sample) != schema.keys:
            return None
        try:
            floats = [vals[i] for i in schema.floats]
            row = [round(v * SCALE) for v in floats]
            if [n / SCALE for n in row] != floats:
                return None
            row += [vals[i] for i in schema.ints]
            row += [self._text(vals[i]) for i in schema.texts]
            for i in schema.vecs:
                as_floats, as_ints, n = schema.vec[schema.keys[i]]
                raw = as_floats.pack(*vals[i])
                if list(as_floats.unpack(raw)) != vals[i]:
                    return None
                row += as_ints.unpack(raw)
            return array("i", row)
        except (OverflowError, ValueError, TypeError, struct_error):      # inf, nan, too big for 32 bits
            return None

    def _open(self, schema, cells):
        self._blocks.append([schema, cells])
        self._starts.append(self._n)

    def append(self, sample):
        last = self._blocks[-1] if self._blocks else None
        if last is not None:
            schema, cells = last
            if schema is None:
                if len(cells) < RAW_BLOCK:
                    cells.append(dict(sample))
                    self._n += 1
                    return
            else:
                row = self._pack(schema, sample)
                if row is not None:
                    if len(cells) >= BLOCK * schema.width:
                        self._open(schema, row)
                    else:
                        cells.extend(row)
                    self._n += 1
                    return
        row = None
        for schema in self._schemas:
            row = self._pack(schema, sample)
            if row is not None:
                break
        else:
            try:
                schema = _Schema(sample)
                row = self._pack(schema, sample) if schema.width else None
                if row is not None and len(self._schemas) < 8:
                    self._schemas.append(schema)
            except KeyError:
                pass
        if row is None:
            self._open(None, [dict(sample)])
        else:
            self._open(schema, row)
        self._n += 1

    def extend(self, samples):
        """append() for many at once, several times faster. Anything unusual in the batch goes through append()."""
        samples = list(samples)
        if samples and not self._blocks:
            self.append(samples.pop(0))
        if samples and not self._pack_many(samples):
            for s in samples:
                self.append(s)

    def _pack_many(self, samples):
        import numpy as np
        schema, cells = self._blocks[-1]
        if schema is None:
            return False
        rows = [tuple(s.values()) for s in samples]
        if any(tuple(map(type, r)) != schema.types or tuple(s) != schema.keys for r, s in zip(rows, samples)):
            return False
        table = np.empty((len(rows), schema.width), dtype=np.intc)
        top = np.iinfo(np.intc)
        try:
            at = len(schema.floats)
            if at:
                floats = np.array([[r[i] for i in schema.floats] for r in rows])
                whole = np.rint(floats * SCALE)
                if not (np.abs(whole) <= top.max).all() or (whole / SCALE != floats).any():       # also catches nan
                    return False
                table[:, :at] = whole
            if schema.ints:
                ints = np.array([[r[i] for i in schema.ints] for r in rows], dtype=np.int64)
                if ints.min() < top.min or ints.max() > top.max:
                    return False
                table[:, at:at + len(schema.ints)] = ints
                at += len(schema.ints)
            for i in schema.texts:
                table[:, at] = [self._text(r[i]) for r in rows]
                at += 1
            for i in schema.vecs:
                n = schema.vec[schema.keys[i]][2]
                raw = np.array([r[i] for r in rows], dtype=np.float64).reshape(len(rows), n)
                small = raw.astype(np.float32)
                if (small != raw).any():
                    return False
                table[:, at:at + n] = small.view(np.intc)
                at += n
        except (OverflowError, ValueError, TypeError):
            return False
        if len(cells) >= BLOCK * schema.width:
            self._open(schema, array("i"))
            cells = self._blocks[-1][1]
        cells.frombytes(table.tobytes())
        self._n += len(rows)
        return True

    # -- reading ---------------------------------------------------------------------------------
    def __getitem__(self, i):
        if isinstance(i, slice):
            return _Slice(self, range(self._n)[i])
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError("sample index out of range")
        b = bisect_right(self._starts, i) - 1
        schema, cells = self._blocks[b]
        i -= self._starts[b]
        return cells[i] if schema is None else Row(self, schema, cells, i * schema.width)

    def __iter__(self):
        for schema, cells in self._blocks:
            if schema is None:
                yield from cells
            else:
                for base in range(0, len(cells), schema.width):
                    yield Row(self, schema, cells, base)


    def columns(self, skip=()):
        """{key: numpy array} for a table, or None when the samples don't all have the same columns."""
        import numpy as np
        first = self._blocks[0][0] if self._blocks else None
        if first is None or any(b is None or b.keys != first.keys or b.types != first.types for b, _c in self._blocks):
            return None
        single = len(first.floats) + len(first.ints) + len(first.texts)          # lists come after these, and may vary in length
        table = np.concatenate([np.frombuffer(c, dtype=np.intc).reshape(-1, b.width)[:, :single] for b, c in self._blocks])
        texts = np.array(self._texts, dtype=object)
        out = {}
        for k in first.keys:
            kind, col = first.at[k]
            if k in skip:
                continue
            if kind == "v":
                return None
            n = table[:, col]
            out[k] = n / SCALE if kind == "f" else n.astype(np.int64) if kind == "i" else n != 0 if kind == "b" else texts[n]
        return out


def load_recording(path):
    """A race file with its samples packed as they are read. Reading them all as dicts first needs over ten times the
    memory, and leaves it too scattered to be given back."""
    log, batch = SampleLog(), []

    def hook(d):
        if "samples" in d or "lap_number" not in d:
            return d
        batch.append(d)
        if len(batch) >= BATCH:
            log.extend(batch)
            batch.clear()
        return None

    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f, object_hook=hook)
    log.extend(batch)
    rows = data.get("samples") if isinstance(data, dict) else None
    if isinstance(rows, list) and len(rows) == len(log) and not any(rows):
        data["samples"] = log
        return data
    with open(path, encoding="utf-8-sig") as f:      # not laid out the way TRACE writes it
        return json.load(f)


def plain(obj):
    """json's `default=`: a SampleLog (or a Row of one) as ordinary lists and dicts."""
    if isinstance(obj, Row):
        return dict(obj)
    if isinstance(obj, (SampleLog, _Slice)):
        return [dict(s) for s in obj]
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def dump_recording(data, f):
    """json.dump(data, f, separators=(",", ":")), written sample by sample so a long race isn't built up in memory."""
    samples = data.get("samples") if isinstance(data, dict) else None
    enc = json.JSONEncoder(separators=(",", ":"), default=plain).encode
    if not isinstance(samples, (list, SampleLog)) or not all(isinstance(k, str) for k in data):
        f.write(enc(data))
        return
    f.write("{")
    for i, (k, v) in enumerate(data.items()):
        f.write(("," if i else "") + enc(k) + ":")
        if v is not samples:
            f.write(enc(v))
            continue
        f.write("[")
        for j, s in enumerate(samples):
            f.write(("," if j else "") + enc(dict(s) if isinstance(s, Row) else s))
        f.write("]")
    f.write("}")
