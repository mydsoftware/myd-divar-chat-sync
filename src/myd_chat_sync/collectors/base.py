"""Collector interface shared by all runtime environments."""
from abc import ABC, abstractmethod

from myd_chat_sync.models import SyncBatch


class Collector(ABC):
    @abstractmethod
    def collect(self) -> SyncBatch:
        """Collect one complete, paginated sync batch or raise an explicit error."""
        raise NotImplementedError
