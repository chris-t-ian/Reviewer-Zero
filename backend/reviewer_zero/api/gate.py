"""One run at a time, a short queue behind it, and one run per visitor."""

from __future__ import annotations

import asyncio


class Busy(Exception):
    """The queue is full."""


class AlreadyRunning(Exception):
    """This visitor already has a run in progress or waiting."""


class Ticket:
    def __init__(self, gate: Gate, visitor: str) -> None:
        self._gate, self.visitor = gate, visitor
        self.turn = asyncio.Event()

    @property
    def ahead(self) -> int:
        return self._gate.line.index(self)

    def release(self) -> None:
        """Safe to call twice."""
        line = self._gate.line
        if self in line:
            line.remove(self)
            if line:
                line[0].turn.set()


class Gate:
    """`line[0]` is running, the rest wait in order."""

    def __init__(self, waiting: int) -> None:
        self._max = waiting + 1
        self.line: list[Ticket] = []

    def enter(self, visitor: str) -> Ticket:
        if any(t.visitor == visitor for t in self.line):
            raise AlreadyRunning
        if len(self.line) >= self._max:
            raise Busy
        ticket = Ticket(self, visitor)
        self.line.append(ticket)
        if len(self.line) == 1:
            ticket.turn.set()
        return ticket
