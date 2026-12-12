import heapq
import random
from dataclasses import dataclass, field
from itertools import count

ARRIVAL = "arrival"
DEPARTURE = "departure"


@dataclass
class Part:
    cls: int                           # 0 -- конвеєр 1 (найвищий пріоритет)
    arrival_time: float
    duration: float
    remaining: float = field(init=False)
    preemptions: int = 0
    number: int = 0

    def __post_init__(self) -> None:
        self.remaining = self.duration

    @property
    def label(self) -> str:
        return f"{self.cls + 1}.{self.number}"


@dataclass
class Event:
    time: float
    kind: str
    cls: int
    version: int = 0                   # лише для DEPARTURE
    part: Part | None = None


class EventCalendar:

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, Event]] = []
        self._seq = count()  # розв'язує збіги часу, щоб Event не порівнювались

    def add(self, event: Event) -> None:
        heapq.heappush(self._heap, (event.time, next(self._seq), event))

    def peek(self) -> Event | None:
        return self._heap[0][2] if self._heap else None

    def pop_nearest(self) -> Event | None:
        return heapq.heappop(self._heap)[2] if self._heap else None


class Generator:

    def __init__(self, cls: int, rate: float, mu: float, seed: int) -> None:
        self.cls, self.rate, self.mu = cls, rate, mu
        # окремі потоки: час обробки не залежить від проміжків надходження
        self._arrival_rng = random.Random(f"{seed}-arrival-{cls}")
        self._service_rng = random.Random(f"{seed}-service-{cls}")
        self._numbers = count(1)

    def next_part(self, after: float) -> Part | None:
        if self.rate <= 0:
            return None
        arrival = after + self._arrival_rng.expovariate(self.rate)
        return Part(self.cls, arrival, self._service_rng.expovariate(self.mu),
                    number=next(self._numbers))


class Machine:

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.part: Part | None = None
        self.started_at = 0.0
        self.version = 0  # росте при звільненні: старі DEPARTURE стають недійсними

    @property
    def busy(self) -> bool:
        return self.part is not None

    def start(self, part: Part, now: float) -> float:
        self.part, self.started_at = part, now
        return now + part.remaining

    def preempt(self, now: float) -> Part:
        part = self.part
        if self.mode == "resume":
            part.remaining -= now - self.started_at
        else:  # repeat: починаємо спочатку з тією самою тривалістю
            part.remaining = part.duration
        part.preemptions += 1
        self._free()
        return part

    def finish(self) -> Part:
        part = self.part
        self._free()
        return part

    def _free(self) -> None:
        self.part = None
        self.version += 1
