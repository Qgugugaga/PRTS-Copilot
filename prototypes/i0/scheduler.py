"""Single-owner I0 event-loop model. Workers return immutable tokens, not writes."""
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    epoch: int
    view: str
    revision: int
    frame: int
    observed_ms: int
    kind: str


class Scheduler:
    def __init__(self, kinds=("target", "full"), history_size=8, ttl_ms=500):
        if not kinds or len(set(kinds)) != len(kinds) or history_size < 1 or ttl_ms < 1:
            raise ValueError("Invalid scheduler bounds")
        self.mailboxes = dict.fromkeys(kinds)
        self.history = deque(maxlen=history_size)
        self.ttl_ms = ttl_ms
        self.epoch = 1
        self.view = "self"
        self.revision = 0
        self.frame = -1
        self.last_frame_ms = None
        self.clock_ms = 0
        self.valid = False
        self.displayed = {}
        self.committed = dict.fromkeys(kinds, -1)

    def _time(self, now):
        if type(now) is not int or now < self.clock_ms:
            raise ValueError("Non-monotonic time")
        self.clock_ms = now

    def _invalidate(self):
        self.revision += 1
        self.displayed.clear()
        self.valid = False
        for kind in self.mailboxes:
            self.mailboxes[kind] = None
            self.committed[kind] = -1

    def switch(self, view, now):
        self._time(now)
        self.epoch += 1
        self.view = view
        self.frame = -1
        self.last_frame_ms = None
        self.history.clear()
        self._invalidate()

    def observe(self, frame, now, *, changed=False, reliable=True, stable=True):
        self._time(now)
        if type(frame) is not int or frame < 0:
            raise ValueError("Invalid frame ID")
        if frame <= self.frame:
            return False  # duplicate callbacks never extend freshness
        self.frame = frame
        self.last_frame_ms = now
        if changed or not reliable or not stable:
            self._invalidate()
        self.valid = reliable and stable
        if not self.valid:
            self.displayed.clear()
            return True
        for kind in self.mailboxes:
            self.mailboxes[kind] = Token(self.epoch, self.view, self.revision, frame, now, kind)
        self.history.append((self.epoch, self.revision, frame))
        return True

    def take(self, kind):
        token = self.mailboxes[kind]
        self.mailboxes[kind] = None
        return token

    def current(self, token, now):
        self._time(now)
        if self.last_frame_ms is not None and now - self.last_frame_ms > self.ttl_ms:
            if self.valid:
                self._invalidate()
        return (token is not None and token.kind in self.mailboxes and self.valid
                and (token.epoch, token.view, token.revision) == (self.epoch, self.view, self.revision)
                and self.committed[token.kind] <= token.frame <= self.frame
                and 0 <= now - token.observed_ms <= self.ttl_ms)

    def commit(self, token, value, now):
        if not self.current(token, now):
            return False
        if token.frame <= self.committed[token.kind]:
            return False
        self.committed[token.kind] = token.frame
        self.displayed[token.kind] = (token, value)
        return True

    def display(self, kind, now):
        entry = self.displayed.get(kind)
        if entry and self.current(entry[0], now):
            return entry[1]
        self._time(now)
        self.displayed.pop(kind, None)
        return None
