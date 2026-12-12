import math
from dataclasses import replace
from itertools import product
from statistics import fmean, stdev, variance

from analytics import Analytics
from config import SimulationConfig
from simulation import Simulation
from stats import RunResult

# Тактичне планування
Z_95 = 1.96            # квантиль нормального розподілу для довірчої ймовірності 0.95
BETA = 0.95            # довірча ймовірність
REL_EPSILON = 0.05     # потрібна точність: 5% від середнього T3
STABILITY_EPS = 0.03   # допустима відносна зміна середнього при подовженні прогону
MIN_RUNS = 30          # з меншою кількістю нормальне наближення (1.96) неточне
PILOT_RUNS = 30
DURATION_TEST_RUNS = 20
DURATION_CANDIDATES = (5000.0, 10000.0, 20000.0, 40000.0)
PILOT_SEED = 50000     # пробні прогони незалежні від основних
OVERLOAD = 0.99        # верстат зайнятий майже весь час -> черги не встигають

# Рівні факторів: (нижній, верхній)
RHO_LEVELS = (0.3, 0.6)
SHARE1_LEVELS = (0.1, 0.6)  # частка конвеєра 1 у загальному навантаженні
MODE_LEVELS = ("resume", "repeat")
RESPONSES = ("T1", "T2", "T3", "preempt")


def mean_and_margin(values: list[float]) -> tuple[float, float]:
    values = [v for v in values if not math.isnan(v)]
    n = len(values)
    if n == 0:
        return float("nan"), float("nan")
    if n < 2:
        return fmean(values), float("nan")
    return fmean(values), Z_95 * stdev(values) / math.sqrt(n)


def calculate_required_runs(s2: float, epsilon: float) -> tuple[int, int]:
    chebyshev = math.ceil(s2 / (epsilon ** 2 * (1 - BETA)))
    normal = math.ceil(Z_95 ** 2 * s2 / epsilon ** 2)
    return chebyshev, normal


def config_for_load(base: SimulationConfig, rho: float, share1: float,
                     mode: str) -> SimulationConfig:
    """Конфігурація із загальним навантаженням rho; конвеєр 1 дає частку share1,
    решта ділиться порівну між конвеєрами 2 і 3."""
    shares = (share1, (1 - share1) / 2, (1 - share1) / 2)
    rates = tuple(rho * s * base.mu for s in shares)
    return replace(base, arrival_rates=rates, mode=mode)


class Experiment:

    def __init__(self, base: SimulationConfig) -> None:
        self.base = base

    def run_series(self, config: SimulationConfig) -> list[RunResult]:
        return [Simulation(config, config.seed + i).run() for i in range(config.runs)]

    def _run_pilot_t3(self, duration: float, runs: int) -> list[float]:
        config = replace(self.base, duration=duration, warmup=duration / 10,
                         runs=runs, seed=PILOT_SEED)
        return [r.sojourn[2] for r in self.run_series(config)]

    def choose_run_duration(self) -> tuple[float, list[tuple[float, float, float]]]:
        table, previous, chosen = [], None, None
        for duration in DURATION_CANDIDATES:
            mean = fmean(self._run_pilot_t3(duration, DURATION_TEST_RUNS))
            change = abs(mean - previous) / previous if previous else float("nan")
            table.append((duration, mean, change))
            if chosen is None and change <= STABILITY_EPS:  # nan <= x -- False
                chosen = duration
            previous = mean
        return chosen or DURATION_CANDIDATES[-1], table

    def estimate_run_count(self, duration: float) -> dict[str, float]:
        ys = self._run_pilot_t3(duration, PILOT_RUNS)
        mean, s2 = fmean(ys), variance(ys)
        epsilon = REL_EPSILON * mean
        chebyshev, normal = calculate_required_runs(s2, epsilon)
        return {"mean": mean, "s2": s2, "epsilon": epsilon,
                "chebyshev": chebyshev, "normal": normal,
                "runs": max(chebyshev, normal, MIN_RUNS)}

    @staticmethod
    def average_over_runs(results: list[RunResult], field: str,
                cls: int | None = None) -> tuple[float, float]:
        values = [getattr(r, field) if cls is None else getattr(r, field)[cls]
                  for r in results]
        return mean_and_margin(values)

    def run_factorial_plan(self) -> list[dict]:
        rows = []
        for c, b, a in product((-1, 1), repeat=3):  # A змінюється найшвидше
            config = config_for_load(self.base, RHO_LEVELS[(a + 1) // 2],
                                      SHARE1_LEVELS[(b + 1) // 2],
                                      MODE_LEVELS[(c + 1) // 2])
            results = self.run_series(config)
            row = {"A": a, "B": b, "C": c,
                   "rho_eff": Analytics.effective_load(config.arrival_rates, config.mu)}
            for k in range(3):
                row[f"T{k + 1}"] = self.average_over_runs(results, "sojourn", k)[0]
            row["preempt"] = self.average_over_runs(results, "preemptions_total")[0]
            row["overload"] = self.average_over_runs(results, "utilization")[0] > OVERLOAD
            rows.append(row)
        return rows

    @staticmethod
    def regression_coefficients(rows: list[dict], response: str) -> list[float]:
        """y = b0 + b1·x1 + b2·x2 + b3·x3, b_i -- середнє добутків відгуку на ±1."""
        n = len(rows)
        b0 = sum(row[response] for row in rows) / n
        return [b0] + [sum(row[response] * row[factor] for row in rows) / n
                       for factor in ("A", "B", "C")]
