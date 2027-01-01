"""Heavy libraries, loaded the first time something uses them.

    if TYPE_CHECKING:
        import pandas as pd          # keep this line: it's how PyInstaller knows to bundle it
    else:
        pd = lazy("pandas")

pandas and matplotlib take more memory than the rest of TRACE put together, and the menu and the live Dashboard can run
without the charts.
"""

from __future__ import annotations

import importlib
import types


class _Lazy(types.ModuleType):
    def __getattr__(self, name):
        return getattr(importlib.import_module(self.__name__), name)

    def __setattr__(self, name, value):
        setattr(importlib.import_module(self.__name__), name, value)

    def __delattr__(self, name):
        delattr(importlib.import_module(self.__name__), name)


def lazy(name: str):
    return _Lazy(name)
