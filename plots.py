from dataclasses import replace

import matplotlib
matplotlib.use("Agg")  # без вікна: зберігаємо у файли
import matplotlib.pyplot as plt

from analytics import Analytics
from config import MODES, SimulationConfig
from experiment import Experiment, config_for_load
from model import Part
from simulation import Simulation

COLORS = ("tab:blue", "tab:orange", "tab:green")


def plot_t_vs_rho(experiment: Experiment, rhos: list[float], share1: float,
                  path: str) -> None:
    base = experiment.base
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    for ax, mode in zip(axes, MODES):
        sim = {k: [] for k in range(3)}
        for rho in rhos:
            results = experiment.run_series(config_for_load(base, rho, share1, mode))
            for k in range(3):
                sim[k].append(Experiment.average_over_runs(results, "sojourn", k))
        for k in range(3):
            ax.errorbar(rhos, [m for m, _ in sim[k]], [h for _, h in sim[k]],
                        marker="o", capsize=3, label=f"T{k + 1} (імітація)")
        if mode == "resume":
            for k in range(3):
                formula = [Analytics.sojourn_times(
                    config_for_load(base, r, share1, mode).arrival_rates, base.mu)[k]
                    for r in rhos]
                ax.plot(rhos, formula, "--", color="gray")
            ax.plot([], [], "--", color="gray", label="формула")
        ax.set_yscale("log")
        ax.set_title(f"Режим {mode}")
        ax.set_xlabel("Загальне завантаження ρ")
        ax.grid(alpha=0.3)
        ax.legend()
    axes[0].set_ylabel("Середній час у системі T_k")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_verification(sim: list[tuple[float, float]], formula: list[float],
                      path: str) -> None:
    xs = range(3)
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.bar([x - 0.2 for x in xs], [m for m, _ in sim], 0.4,
           yerr=[h for _, h in sim], capsize=4, label="імітація (±95% ДІ)")
    ax.bar([x + 0.2 for x in xs], formula, 0.4, label="формула")
    ax.set_xticks(list(xs), ["Конвеєр 1", "Конвеєр 2", "Конвеєр 3"])
    ax.set_ylabel("T_k")
    ax.set_title("Верифікація (resume), λ=(0.2; 0.3; 0.3), μ=1")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def record_machine_timeline(sim: Simulation) -> list[tuple[Part, float, float, bool]]:
    """Прогнати модель і повернути відрізки роботи верстата:
    (деталь, початок, кінець, чи перервана)."""
    segments, current, started = [], None, 0.0

    def close(end: float) -> None:
        if current is not None:
            queue = sim.queues[current.cls]
            preempted = bool(queue) and queue[0] is current
            segments.append((current, started, end, preempted))

    while sim.step() is not None:
        part = sim.machine.part
        if part is not current or (part and sim.machine.started_at != started):
            close(sim.now)
            current, started = part, sim.machine.started_at
    if current is not None:  # обробка, не завершена до кінця вікна
        segments.append((current, started, sim.config.duration, False))
    return segments


def plot_gantt(config: SimulationConfig, until: float, path: str) -> None:
    sim = Simulation(replace(config, duration=until, warmup=0.0), config.seed)
    fig, ax = plt.subplots(figsize=(12, 3.8))
    arrivals = {}
    segments = record_machine_timeline(sim)
    for part, start, end, preempted in segments:
        ax.broken_barh([(start, end - start)], (part.cls - 0.3, 0.6),
                       facecolors=COLORS[part.cls], edgecolors="black")
        if end - start > until * 0.02:  # на вузьких відрізках підпис не вміщується
            ax.text((start + end) / 2, part.cls, part.label, ha="center",
                    va="center", fontsize=7, clip_on=True)
        if preempted:
            ax.plot(end, part.cls, "rX", markersize=10, zorder=3)
        arrivals[part.label] = part
    for queue in sim.queues:
        arrivals.update({part.label: part for part in queue})
    for part in arrivals.values():
        ax.plot(part.arrival_time, part.cls - 0.42, "k^", markersize=5)
    ax.plot([], [], "k^", label="надходження")
    ax.plot([], [], "rX", label="витіснення")
    ax.set_yticks(range(3), ["Конвеєр 1", "Конвеєр 2", "Конвеєр 3"])
    ax.set_ylim(2.6, -0.6)
    ax.set_xlim(0, until)
    ax.set_xlabel("Модельний час")
    ax.set_title(f"Робота верстата, режим {config.mode}")
    ax.grid(axis="x", alpha=0.3)
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
