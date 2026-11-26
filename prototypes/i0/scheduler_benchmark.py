"""Deterministic synthetic scheduling evidence, never wall-time game metrics."""
import json
from scheduler import Scheduler


def scenario(interval):
    scheduler = Scheduler()
    pending = []
    max_queued = 0
    for frame in range(30):
        scheduler.observe(frame, frame * interval, changed=True)
        max_queued = max(max_queued, sum(x is not None for x in scheduler.mailboxes.values()))
        pending.append(scheduler.take("target"))
    now = 29 * interval
    stale_accepted = sum(scheduler.commit(token, "old", now) for token in reversed(pending[:-1]))
    restored = scheduler.commit(pending[-1], "target appeared", now + 50)
    if stale_accepted or not restored or scheduler.display("target", now + 50) != "target appeared":
        raise AssertionError("Scheduling invariant violated")
    return {"change_interval_virtual_ms": interval, "changes": 30,
            "delayed_old_results": 29, "known_stale_commits": stale_accepted,
            "max_total_pending_for_two_kinds": max_queued, "max_pending_per_kind": 1,
            "history_length": len(scheduler.history), "history_bound": 8,
            "recovered": restored, "simulated_completion_after_stop_ms": 50}


if __name__ == "__main__":
    print(json.dumps({"schema_version": 1, "evidence_kind": "synthetic_virtual_clock",
                      "scenarios": [scenario(interval) for interval in (500, 200, 100)],
                      "real_latency_ms": None,
                      "limits": "50ms is injected simulation timing, not measured performance; no real video input"}, indent=2))
