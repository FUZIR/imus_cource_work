from dataclasses import dataclass
from statistics import fmean

from model import Part


@dataclass
class RunResult:
    # списки -- по класах, індекс 0 = конвеєр 1
    wait: list[float]
    sojourn: list[float]
    queue_len: list[float]
    preemptions: list[float]
    utilization: float
    preemptions_total: float
    done: list[int]              # за весь прогін, разом із прогрівом
    unfinished: list[int]    # черги + деталь на верстаті


class Statistics:

    def __init__(self, n_classes: int, warmup: float, duration: float) -> None:
        self.warmup, self.duration = warmup, duration
        self.sojourns = [[] for _ in range(n_classes)]
        self.waits = [[] for _ in range(n_classes)]
        self.preempts = [[] for _ in range(n_classes)]
        self.queue_area = [0.0] * n_classes
        self.busy_time = 0.0
        self.done = [0] * n_classes

    def add_time_interval(self, prev: float, now: float,
                   queue_lengths: list[int], busy: bool) -> None:
        dt = min(now, self.duration) - max(prev, self.warmup)
        if dt <= 0:
            return
        for k, length in enumerate(queue_lengths):
            self.queue_area[k] += length * dt
        if busy:
            self.busy_time += dt

    def record_finished_part(self, part: Part, now: float) -> None:
        self.done[part.cls] += 1
        # у середні -- лише деталі, що надійшли після прогріву
        if part.arrival_time < self.warmup:
            return
        sojourn = now - part.arrival_time
        self.sojourns[part.cls].append(sojourn)
        # очікування включає й роботу, втрачену через витіснення
        self.waits[part.cls].append(sojourn - part.duration)
        self.preempts[part.cls].append(part.preemptions)

    def summarize(self, unfinished: list[int]) -> RunResult:
        span = self.duration - self.warmup
        all_preempts = [p for lst in self.preempts for p in lst]
        return RunResult(
            wait=[_mean(w) for w in self.waits],
            sojourn=[_mean(s) for s in self.sojourns],
            queue_len=[area / span for area in self.queue_area],
            preemptions=[_mean(p) for p in self.preempts],
            utilization=self.busy_time / span,
            preemptions_total=_mean(all_preempts),
            done=list(self.done),
            unfinished=unfinished,
        )


def _mean(values: list[float]) -> float:
    return fmean(values) if values else float("nan")
