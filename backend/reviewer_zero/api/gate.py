"""Admission in two stages: a few uploads at once, then one run at a time with a short queue.

A slow or stalled upload only holds an upload slot, never the run slot. Each visitor holds at most
one ticket.
"""

from __future__ import annotations

import asyncio


class Busy(Exception):
    """No upload slot is free, or the queue is full."""


class AlreadyRunning(Exception):
    """This visitor already has an upload or a run in progress."""


class Ticket:
    def __init__(self, gate: Gate, visitor: str) -> None:
        self._gate, self.visitor = gate, visitor
        self.turn = asyncio.Event()

    @property
    def ahead(self) -> int:
        return self._gate.line.index(self)

    def join_line(self) -> None:
        """The upload is complete: free its slot and wait for the turn."""
        gate = self._gate
        if len(gate.line) >= gate.max_line:
            raise Busy
        gate.uploads.remove(self)
        gate.line.append(self)
        if len(gate.line) == 1:
            self.turn.set()

    def release(self) -> None:
        """Safe to call at any stage and more than once."""
        gate = self._gate
        if self in gate.uploads:
            gate.uploads.remove(self)
        if self in gate.line:
            gate.line.remove(self)
            if gate.line:
                gate.line[0].turn.set()


class Gate:
    """`line[0]` is running, the rest wait in order."""

    def __init__(self, waiting: int, uploads: int) -> None:
        self.max_line, self._max_uploads = waiting + 1, uploads
        self.uploads: list[Ticket] = []
        self.line: list[Ticket] = []

    def enter(self, visitor: str) -> Ticket:
        if any(t.visitor == visitor for t in (*self.uploads, *self.line)):
            raise AlreadyRunning
        if len(self.uploads) >= self._max_uploads or len(self.line) >= self.max_line:
            raise Busy
        ticket = Ticket(self, visitor)
        self.uploads.append(ticket)
        return ticket
