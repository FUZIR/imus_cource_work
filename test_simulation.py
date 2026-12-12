"""Перевірка витіснення на прикладі, порахованому вручну.
Запуск:  python3 test_simulation.py"""
from analytics import Analytics
from config import SimulationConfig
from experiment import Experiment, calculate_required_runs
from model import Part
from plots import record_machine_timeline
from simulation import Simulation


class Scripted:

    def __init__(self, *parts: Part) -> None:
        self.parts = iter(parts)

    def next_part(self, after: float) -> Part | None:
        return next(self.parts, None)


def segments(mode: str) -> list:
    # деталь 3.1: t=0, обробка 5;  деталь 1.1: t=2, обробка 1
    generators = [Scripted(Part(0, 2.0, 1.0, number=1)), Scripted(),
                  Scripted(Part(2, 0.0, 5.0, number=1))]
    config = SimulationConfig(mode=mode, duration=20.0, warmup=0.0)
    sim = Simulation(config, 1, generators)
    return [(p.label, start, end, cut) for p, start, end, cut in record_machine_timeline(sim)]


common = [("3.1", 0.0, 2.0, True), ("1.1", 2.0, 3.0, False)]
assert segments("resume") == common + [("3.1", 3.0, 6.0, False)], segments("resume")
assert segments("repeat") == common + [("3.1", 3.0, 8.0, False)], segments("repeat")
# s²=1, ε=0.5: Чебишев 1/(0.25·0.05)=80, нормальний 1.96²/0.25=15.4 -> 16
assert calculate_required_runs(1.0, 0.5) == (80, 16), calculate_required_runs(1.0, 0.5)
# відгук y = 10 + 2·x1 − 3·x2 + 1·x3: регресія має повернути ці коефіцієнти
rows = [{"A": a, "B": b, "C": c, "y": 10 + 2 * a - 3 * b + c}
        for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
assert Experiment.regression_coefficients(rows, "y") == [10, 2, -3, 1]
# ρ_eff для λ = (0,2; 0,3; 0,3), μ = 1: 0,2 + 0,3/0,8 + 0,3/0,5 = 1,175
assert abs(Analytics.effective_load((0.2, 0.3, 0.3), 1.0) - 1.175) < 1e-9
assert Analytics.effective_load((0.5, 0.5, 0.1), 1.0) == float("inf")
print("OK")
