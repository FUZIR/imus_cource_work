from collections import deque

from config import SimulationConfig
from model import ARRIVAL, DEPARTURE, Event, EventCalendar, Generator, Machine
from stats import RunResult, Statistics


class Simulation:

    def __init__(self, config: SimulationConfig, seed: int,
                 generators: list | None = None) -> None:
        # generators підміняються в тестах
        self.config = config
        n = len(config.arrival_rates)
        self.calendar = EventCalendar()
        self.machine = Machine(config.mode)
        self.queues: list[deque] = [deque() for _ in range(n)]
        self.stats = Statistics(n, config.warmup, config.duration)
        self.generators = generators or [
            Generator(k, rate, config.mu, seed)
            for k, rate in enumerate(config.arrival_rates)]
        self.now = 0.0
        for gen in self.generators:
            self._schedule_arrival(gen.next_part(0.0))

    def run(self) -> RunResult:
        while self.step() is not None:
            pass
        self._move_clock_to(self.config.duration)
        return self.stats.summarize(self._count_unfinished_parts())

    def next_event_time(self) -> float:
        # Якщо деталь витіснили, version верстата вже змінилась, а її подія
        # завершення лишилась у календарі -- вона застаріла, викидаємо її.
        while (event := self.calendar.peek()) is not None:
            if event.kind != DEPARTURE or event.version == self.machine.version:
                return event.time
            self.calendar.pop_nearest()
        return float("inf")

    def step(self) -> Event | None:
        if self.next_event_time() > self.config.duration:
            return None
        event = self.calendar.pop_nearest()
        self._move_clock_to(event.time)
        if event.kind == ARRIVAL:
            self._on_arrival(event)
        else:
            self._on_departure()
        return event

    def _on_arrival(self, event: Event) -> None:
        part = event.part
        self._schedule_arrival(self.generators[part.cls].next_part(self.now))
        self.queues[part.cls].append(part)
        self._assign_machine()

    def _on_departure(self) -> None:
        self.stats.record_finished_part(self.machine.finish(), self.now)
        self._assign_machine()

    def _assign_machine(self) -> None:
        best = self._highest_waiting_class()
        if best is None:
            return
        if self.machine.busy:
            current = self.machine.part.cls
            if best >= current:
                return
            # перервана деталь стає на ПОЧАТОК своєї черги
            self.queues[current].appendleft(self.machine.preempt(self.now))
        self._start(self.queues[best].popleft())

    def _highest_waiting_class(self) -> int | None:
        for k, queue in enumerate(self.queues):
            if queue:
                return k
        return None

    def _start(self, part) -> None:
        finish_time = self.machine.start(part, self.now)
        self.calendar.add(Event(finish_time, DEPARTURE, part.cls,
                                version=self.machine.version))

    def _schedule_arrival(self, part) -> None:
        if part is not None:
            self.calendar.add(Event(part.arrival_time, ARRIVAL, part.cls, part=part))

    def _move_clock_to(self, new_time: float) -> None:
        self.stats.add_time_interval(self.now, new_time,
                              [len(q) for q in self.queues], self.machine.busy)
        self.now = new_time

    def _count_unfinished_parts(self) -> list[int]:
        counts = [len(q) for q in self.queues]
        if self.machine.busy:
            counts[self.machine.part.cls] += 1
        return counts
