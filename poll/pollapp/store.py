"""Poll state: votes keyed by a random browser id, plus which questions are revealed.

The in-memory copy is the source of truth while the process runs (Modal pins one container).
ModalDictStore also writes every change to a modal.Dict so a container restart keeps the votes.
"""

from __future__ import annotations

import asyncio


class MemoryStore:
    def __init__(self) -> None:
        self.votes: dict[str, dict[str, int]] = {}
        self.revealed: set[str] = set()
        self.version = 0
        self.lock = asyncio.Lock()

    async def load(self) -> None:
        return None

    async def _persist_vote(self, voter: str, answers: dict[str, int]) -> None:
        return None

    async def _persist_revealed(self) -> None:
        return None

    async def _persist_clear(self) -> None:
        return None

    async def add_vote(self, voter: str, answers: dict[str, int]) -> bool:
        async with self.lock:
            if voter in self.votes:
                return False
            self.votes[voter] = dict(answers)
            self.version += 1
        await self._persist_vote(voter, answers)
        return True

    async def set_revealed(self, qids: set[str]) -> None:
        async with self.lock:
            self.revealed = set(qids)
            self.version += 1
        await self._persist_revealed()

    async def reset(self) -> None:
        async with self.lock:
            self.votes.clear()
            self.revealed.clear()
            self.version += 1
        await self._persist_clear()


class ModalDictStore(MemoryStore):
    def __init__(self, name: str) -> None:
        super().__init__()
        import modal

        self.d = modal.Dict.from_name(name, create_if_missing=True)

    async def load(self) -> None:
        async for key, value in self.d.items.aio():
            if key.startswith("v:"):
                self.votes[key[2:]] = value
            elif key == "revealed":
                self.revealed = set(value)
        self.version += 1

    async def _persist_vote(self, voter: str, answers: dict[str, int]) -> None:
        await self.d.put.aio(f"v:{voter}", answers)

    async def _persist_revealed(self) -> None:
        await self.d.put.aio("revealed", sorted(self.revealed))

    async def _persist_clear(self) -> None:
        await self.d.clear.aio()
