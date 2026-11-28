"""I0-only safety contract for a manually observed value tied to a state version."""
from dataclasses import dataclass

from frame_views import FrameKey


@dataclass(frozen=True)
class ManualAmount:
    value: int
    source: str
    entered_ns: int
    version: tuple[str, int, int]

    @classmethod
    def enter(cls, value, frame, entered_ns):
        if type(value) is not int or value < 0 or type(entered_ns) is not int or entered_ns < frame.monotonic_ns:
            raise ValueError('Expected a nonnegative manual amount and valid time')
        return cls(value,'manual',entered_ns,version(frame))


def version(frame: FrameKey):
    return frame.source,frame.capture_epoch,frame.revision


def visible_amount(amount, frame, now_ns, *, fresh):
    if fresh and amount is not None and amount.source=='manual' and amount.version==version(frame):
        if frame.monotonic_ns<=now_ns and amount.entered_ns<=now_ns:
            return amount.value
    return None


def feedback(target_present, funds, cost):
    return {
        'target': 'TargetCandidate' if target_present is True else 'Unknown' if target_present is None else 'NoCandidate',
        'funds': 'Unknown' if funds is None else funds,
        'cost': 'Unknown' if cost is None else cost,
        'purchase_prerequisites_known': funds is not None and cost is not None,
        'purchase_confirmed': False,  # The I0 contract has no strategy or legality evaluation.
    }
