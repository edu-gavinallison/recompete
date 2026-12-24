from recompete.sources.base import Progress, Source, SourceError
from recompete.sources.sam import SamSource
from recompete.sources.usaspending import UsaSpendingSource

SOURCES: dict[str, Source] = {s.key: s for s in (SamSource(), UsaSpendingSource())}

__all__ = ["SOURCES", "Progress", "Source", "SourceError"]
