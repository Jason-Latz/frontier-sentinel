"""Ordered case writes since the last reset, replayed to restore the graph."""

import asyncio
from collections.abc import MutableMapping
from copy import deepcopy
from typing import Protocol


class RecordStore(Protocol):
    async def load(self) -> list[dict]: ...
    async def save(self, records: list[dict]) -> None: ...


class MemoryRecordStore:
    def __init__(self):
        self.records: list[dict] = []

    async def load(self) -> list[dict]:
        return deepcopy(self.records)

    async def save(self, records: list[dict]) -> None:
        self.records = deepcopy(records)


class ModalDictStore:
    def __init__(self, backing: MutableMapping):
        self.backing = backing

    async def load(self) -> list[dict]:
        return await asyncio.to_thread(self.backing.get, "record_writes", [])

    async def save(self, records: list[dict]) -> None:
        await asyncio.to_thread(self.backing.__setitem__, "record_writes", records)
