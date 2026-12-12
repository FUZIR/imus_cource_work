from dataclasses import dataclass

MODES = ("resume", "repeat")


@dataclass(frozen=True)
class SimulationConfig:
    # λ за конвеєрами: перший має найвищий пріоритет
    arrival_rates: tuple[float, ...] = (0.2, 0.3, 0.3)
    mu: float = 1.0
    mode: str = "resume"
    duration: float = 20000.0
    warmup: float = 2000.0
    runs: int = 30
    seed: int = 1

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode має бути одним із {MODES}")
        if not self.mu > 0 or not all(rate >= 0 for rate in self.arrival_rates):
            raise ValueError("Потрібно μ > 0 та λ >= 0")
        if sum(self.arrival_rates) >= self.mu:
            raise ValueError("Система нестабільна: Σλ має бути меншою за μ")
        if not 0 <= self.warmup < self.duration:
            raise ValueError("Потрібно 0 <= warmup < duration")
