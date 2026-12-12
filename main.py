"""Точка входу: налаштування -> запуск -> верифікація -> експеримент.

Запуск:  python3 main.py            (повний сценарій)
         python3 main.py --quick    (коротко, для перевірки)
"""
import os
import sys
from dataclasses import replace

from analytics import Analytics
from config import MODES, SimulationConfig
from experiment import OVERLOAD, RESPONSES, RHO_LEVELS, SHARE1_LEVELS, Experiment
from plots import plot_gantt, plot_t_vs_rho, plot_verification


def print_scenario_table(experiment: Experiment, config: SimulationConfig) -> list:
    results = experiment.run_series(config)
    ci = Experiment.average_over_runs
    print(f"\nРежим {config.mode}, λ={config.arrival_rates}, μ={config.mu}, "
          f"прогонів: {config.runs}")
    print(f"{'клас':<6}{'очікування':>16}{'у системі':>16}{'довжина черги':>16}"
          f"{'витіснень':>14}{'оброблено':>11}{'у черзі+верст.':>16}")
    for k in range(3):
        cells = [f"{ci(results, f, k)[0]:8.3f}±{ci(results, f, k)[1]:<6.3f}"
                 for f in ("wait", "sojourn", "queue_len", "preemptions")]
        done = sum(r.done[k] for r in results) / len(results)
        left = sum(r.unfinished[k] for r in results) / len(results)
        print(f"{k + 1:<6}" + "".join(f"{c:>16}" for c in cells[:3])
              + f"{cells[3]:>14}{done:>11.0f}{left:>16.1f}")
    u = ci(results, "utilization")
    print(f"Завантаження верстата: {u[0]:.4f} ± {u[1]:.4f}   "
          f"ρ_eff = {Analytics.effective_load(config.arrival_rates, config.mu):.3f}")
    if u[0] > OVERLOAD:
        print("  УВАГА: верстат перевантажений, черги ростуть -- середні залежать від довжини прогону")
    return results


def verify_with_formula(experiment: Experiment, out_dir: str) -> None:
    config = SimulationConfig(arrival_rates=(0.2, 0.3, 0.3), mu=1.0,
                              mode="resume", duration=experiment.base.duration,
                              warmup=experiment.base.warmup,
                              runs=experiment.base.runs, seed=experiment.base.seed)
    results = print_scenario_table(experiment, config)
    formula = Analytics.sojourn_times(config.arrival_rates, config.mu)
    sim = [Experiment.average_over_runs(results, "sojourn", k) for k in range(3)]
    print("\nВЕРИФІКАЦІЯ: T_k імітація vs формула")
    for k, ((mean, half), exact) in enumerate(zip(sim, formula)):
        ok = abs(mean - exact) <= half
        print(f"  T{k + 1}: {mean:7.3f} ± {half:.3f}   формула {exact:7.3f}   "
              f"{'у ДІ' if ok else 'ПОЗА ДІ'}")
    plot_verification(sim, formula, os.path.join(out_dir, "verification.png"))


def plan_run_settings(base: SimulationConfig) -> SimulationConfig:
    experiment = Experiment(base)
    duration, table = experiment.choose_run_duration()
    print("ТАКТИЧНЕ ПЛАНУВАННЯ (відгук T3)\n1. Тривалість прогону")
    print(f"{'T':>8}{'mean(T3)':>12}{'відн. зміна':>14}")
    for t, mean, change in table:
        print(f"{t:>8.0f}{mean:>12.3f}{change:>14.3f}")
    plan = experiment.estimate_run_count(duration)
    print(f"Обрано T = {duration:.0f}\n2. Кількість прогонів")
    print(f"mean = {plan['mean']:.3f}, s^2 = {plan['s2']:.3f}, ε = {plan['epsilon']:.3f}")
    print(f"за Чебишевим p = {plan['chebyshev']}, за нормальним p = {plan['normal']}, "
          f"приймаємо p = {plan['runs']}")
    return replace(base, duration=duration, warmup=duration / 10, runs=plan["runs"])


def print_factorial_results(experiment: Experiment) -> None:
    rows = experiment.run_factorial_plan()
    print(f"\nФАКТОРНИЙ ПЛАН 2^3  (A=ρ: {RHO_LEVELS[0]}/{RHO_LEVELS[1]}, "
          f"B=частка конв.1: {SHARE1_LEVELS[0]}/{SHARE1_LEVELS[1]}, C=режим: resume/repeat)")
    print("(* -- верстат перевантажений, значення залежать від довжини прогону)")
    print(f"{'№':<3}{'A':>3}{'B':>3}{'C':>3}{'ρ_eff':>8}" + "".join(f"{r:>10}" for r in RESPONSES))
    for i, row in enumerate(rows, 1):
        print(f"{i:<3}{row['A']:>3}{row['B']:>3}{row['C']:>3}{row['rho_eff']:>8.3f}"
              + "".join(f"{row[r]:>10.3f}" for r in RESPONSES)
              + (" *" if row["overload"] else ""))
    print("\nРІВНЯННЯ РЕГРЕСІЇ  (x1=ρ, x2=частка конв.1, x3=режим; значення −1 або +1)")
    for response in RESPONSES:
        b0, b1, b2, b3 = Experiment.regression_coefficients(rows, response)
        print(f"{response:<8}y = {b0:.3f} + ({b1:.3f})·x1 + ({b2:.3f})·x2 + ({b3:.3f})·x3")


def main() -> None:
    quick = "--quick" in sys.argv
    base = SimulationConfig(duration=3000.0, warmup=300.0, runs=30, seed=1)
    if not quick:
        base = plan_run_settings(base)
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    experiment = Experiment(base)

    verify_with_formula(experiment, out_dir)
    print_scenario_table(experiment, SimulationConfig(
        mode="repeat", duration=base.duration, warmup=base.warmup,
        runs=base.runs, seed=base.seed))
    print_factorial_results(experiment)
    plot_t_vs_rho(experiment, [0.3, 0.5, 0.7, 0.9], 0.2,
                  os.path.join(out_dir, "t_vs_rho.png"))
    for mode in MODES:
        plot_gantt(replace(base, mode=mode), 40.0,
                   os.path.join(out_dir, f"gantt_{mode}.png"))
    print(f"\nГрафіки збережено в {out_dir}")


if __name__ == "__main__":
    main()
