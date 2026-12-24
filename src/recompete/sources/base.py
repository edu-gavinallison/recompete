"""The interface a data source implements.

To add a source, subclass Source, yield Notice or Contract records from
fetch(), and add an instance to SOURCES in sources/__init__.py.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator

from recompete import __version__
from recompete.models import Contract, Notice

USER_AGENT = f"recompete/{__version__} (open-source procurement search)"

# progress(message, fraction): fraction is 0-1, or None when the total is unknown.
Progress = Callable[[str, float | None], None]


class SourceError(Exception):
    """A failure worth showing to the user, in words they can act on."""


class Source(ABC):
    key: str
    label: str
    record: type[Notice] | type[Contract]
    # True when fetch() returns everything currently live, so records missing
    # from a finished run can be marked as no longer active.
    full_snapshot: bool = False

    @abstractmethod
    def fetch(self, progress: Progress) -> Iterator[Notice | Contract]: ...
