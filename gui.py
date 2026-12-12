"""Анімація та порівняння запусків (tkinter).  Запуск:  python3 gui.py"""
import tkinter as tk
from collections import deque
from statistics import fmean
from tkinter import messagebox, ttk

from analytics import Analytics
from config import MODES, SimulationConfig
from experiment import OVERLOAD, Experiment
from model import ARRIVAL, Event, Part
from simulation import Simulation

COLORS = ("#7fb3e8", "#ffbe7a", "#93d693")
TICK_MS = 40
VISIBLE = 9
MAX_RUNS, MAX_DURATION = 100, 50000  # щоб вікно не зависало надовго
COLUMNS = ("№", "λ1", "λ2", "λ3", "μ", "режим", "T1", "T2", "T3",
           "витісн./дет.", "завантаж.", "формула T1 / T2 / T3")


class App:

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("СМО з абсолютним пріоритетом")
        self.playing = False
        self._build_params()
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=8, pady=8)
        animation, comparison = ttk.Frame(tabs), ttk.Frame(tabs)
        tabs.add(animation, text="Анімація")
        tabs.add(comparison, text="Порівняння")
        self._build_animation(animation)
        self._build_comparison(comparison)
        self.restart_animation()
        self._animate_frame()

    def _build_params(self) -> None:
        params = ttk.Frame(self.root)
        params.pack(padx=8, pady=(8, 4), anchor="w")
        self.entries = {}
        for name, value in (("λ1", 0.2), ("λ2", 0.3), ("λ3", 0.3),
                            ("μ", 1.0), ("seed", 1)):
            ttk.Label(params, text=name).pack(side="left")
            entry = ttk.Entry(params, width=5)
            entry.insert(0, str(value))
            entry.pack(side="left", padx=(2, 10))
            self.entries[name] = entry
        self.mode = tk.StringVar(value=MODES[0])
        for mode in MODES:
            ttk.Radiobutton(params, text=mode, value=mode,
                            variable=self.mode).pack(side="left")

    def _build_animation(self, parent: ttk.Frame) -> None:
        buttons = ttk.Frame(parent)
        buttons.pack(padx=8, pady=4, anchor="w")
        self.play_button = ttk.Button(buttons, command=self.toggle_play)
        self.play_button.pack(side="left")
        ttk.Button(buttons, text="Крок", command=self.single_step).pack(side="left")
        ttk.Button(buttons, text="Спочатку (застосувати)",
                   command=self.restart_animation).pack(side="left")
        ttk.Label(buttons, text="Швидкість").pack(side="left", padx=(16, 4))
        self.speed = tk.DoubleVar(value=1.0)
        ttk.Scale(buttons, from_=0.2, to=20, variable=self.speed,
                  length=200).pack(side="left")
        self.canvas = tk.Canvas(parent, width=760, height=300, bg="white")
        self.canvas.pack(padx=8)
        self.info = ttk.Label(parent, font=("Menlo", 12), justify="left")
        self.info.pack(anchor="w", padx=8, pady=4)
        self.log_label = ttk.Label(parent, justify="left")
        self.log_label.pack(anchor="w", padx=8, pady=(0, 8))

    def _build_comparison(self, parent: ttk.Frame) -> None:
        controls = ttk.Frame(parent)
        controls.pack(padx=8, pady=4, anchor="w")
        for name, label, value in (("runs", "прогонів", 30),
                                   ("duration", "тривалість", 5000)):
            ttk.Label(controls, text=label).pack(side="left")
            entry = ttk.Entry(controls, width=7)
            entry.insert(0, str(value))
            entry.pack(side="left", padx=(2, 10))
            self.entries[name] = entry
        ttk.Button(controls, text="Порахувати і додати",
                   command=self.run_and_add_row).pack(side="left")
        ttk.Button(controls, text="Очистити",
                   command=self.clear_table).pack(side="left")
        self.table = ttk.Treeview(parent, columns=COLUMNS, show="headings", height=14)
        for column in COLUMNS:
            narrow = column in ("№", "λ1", "λ2", "λ3", "μ")
            self.table.heading(column, text=column)
            self.table.column(column, width=40 if narrow else 85, anchor="center")
        self.table.column(COLUMNS[-1], width=160)
        self.table.pack(fill="both", expand=True, padx=8)
        ttk.Label(parent, text="⚠ -- верстат перевантажений: черги ростуть, "
                  "T залежить від тривалості").pack(anchor="w", padx=8, pady=4)

    def _read_number(self, name: str) -> float:
        return float(self.entries[name].get().replace(",", "."))

    def _read_config(self, duration: float, warmup: float,
                     runs: int = 1) -> SimulationConfig:
        return SimulationConfig(
            arrival_rates=(self._read_number("λ1"), self._read_number("λ2"), self._read_number("λ3")),
            mu=self._read_number("μ"), mode=self.mode.get(), duration=duration,
            warmup=warmup, runs=runs, seed=int(self._read_number("seed")))

    def restart_animation(self) -> None:
        try:
            config = self._read_config(duration=1e9, warmup=0.0)
        except (ValueError, OverflowError) as error:
            messagebox.showerror("Некоректні параметри", str(error))
            if hasattr(self, "sim"):
                return
            raise
        self.sim = Simulation(config, config.seed)
        self.clock = 0.0
        self.log: deque[str] = deque(maxlen=5)
        self._set_playing(False)
        self.redraw()

    def run_and_add_row(self) -> None:
        try:
            runs, duration = int(self._read_number("runs")), self._read_number("duration")
            if not (2 <= runs <= MAX_RUNS and 100 <= duration <= MAX_DURATION):
                raise ValueError(f"прогонів: 2..{MAX_RUNS}, "
                                 f"тривалість: 100..{MAX_DURATION}")
            config = self._read_config(duration, duration / 10, runs)
        except (ValueError, OverflowError) as error:
            messagebox.showerror("Некоректні параметри", str(error))
            return
        self._set_playing(False)
        self.root.config(cursor="watch")
        self.root.update()
        # shortcut: рахуємо в потоці вікна (кілька секунд); для довших серій -- threading
        results = Experiment(config).run_series(config)
        self.root.config(cursor="")
        self.table.insert("", "end", values=self._format_row(config, results))

    def _format_row(self, config: SimulationConfig, results: list) -> list:
        def cell(field: str, cls: int | None = None) -> str:
            mean, half = Experiment.average_over_runs(results, field, cls)
            return "-" if mean != mean else f"{mean:.2f}±{half:.2f}"  # лише nan не дорівнює собі

        load = Experiment.average_over_runs(results, "utilization")[0]
        formula = "-"
        if config.mode == "resume":
            formula = " / ".join(f"{t:.2f}" for t in Analytics.sojourn_times(
                config.arrival_rates, config.mu))
        return [len(self.table.get_children()) + 1,
                *(f"{rate:g}" for rate in config.arrival_rates), f"{config.mu:g}",
                config.mode, *(cell("sojourn", k) for k in range(3)),
                cell("preemptions_total"),
                f"{load:.1%}" + (" ⚠" if load > OVERLOAD else ""), formula]

    def clear_table(self) -> None:
        self.table.delete(*self.table.get_children())

    def toggle_play(self) -> None:
        self._set_playing(not self.playing)

    def _set_playing(self, playing: bool) -> None:
        self.playing = playing
        self.play_button.config(text="Пауза" if playing else "Старт")

    def single_step(self) -> None:
        self._set_playing(False)
        self._play_one_event()
        self.clock = self.sim.now
        self.redraw()

    def _animate_frame(self) -> None:
        if self.playing:
            self.clock += self.speed.get() * TICK_MS / 1000
            while self.sim.next_event_time() <= self.clock:
                self._play_one_event()
            self.redraw()
        self.root.after(TICK_MS, self._animate_frame)

    def _play_one_event(self) -> None:
        before = self.sim.machine.part
        event = self.sim.step()
        if event is not None:
            self.log.appendleft(f"t={event.time:8.2f}  {self._describe_event(event, before)}")

    def _describe_event(self, event: Event, before: Part | None) -> str:
        now_on = self.sim.machine.part
        if event.kind == ARRIVAL:
            new = event.part
            if now_on is not new:
                return f"надійшла {new.label}, стала в чергу"
            if before is None:
                return f"надійшла {new.label}, одразу на верстат"
            return (f"надійшла {new.label} і ВИТІСНИЛА {before.label} "
                    f"(залишок {before.remaining:.2f})")
        next_text = f", верстат бере {now_on.label}" if now_on else ", верстат вільний"
        return f"готова {before.label}{next_text}"

    def redraw(self) -> None:
        self.canvas.delete("all")
        for k, queue in enumerate(self.sim.queues):
            y = 40 + k * 95
            self.canvas.create_text(10, y - 12, anchor="w", fill="black",
                                    text=f"Конвеєр {k + 1} (черга: {len(queue)})")
            self.canvas.create_line(10, y + 46, 560, y + 46, width=4, fill="gray")
            for i, part in enumerate(list(queue)[:VISIBLE]):
                self._draw_part(505 - i * 55, y, part, part.remaining)
            if len(queue) > VISIBLE:
                self.canvas.create_text(10, y + 20, anchor="w", fill="black",
                                        text=f"+{len(queue) - VISIBLE}")
        self._draw_machine()
        self._update_info()

    def _draw_part(self, x: int, y: int, part: Part, remaining: float) -> None:
        # червона рамка -- деталь, яку вже витісняли
        self.canvas.create_rectangle(
            x, y, x + 50, y + 40, fill=COLORS[part.cls],
            outline="red" if part.preemptions else "black",
            width=3 if part.preemptions else 1)
        self.canvas.create_text(x + 25, y + 20, justify="center", fill="black",
                                text=f"{part.label}\n{remaining:.1f}")

    def _draw_machine(self) -> None:
        self.canvas.create_rectangle(600, 80, 745, 210, width=3, outline="black")
        self.canvas.create_text(672, 95, text="ВЕРСТАТ", fill="black")
        part = self.sim.machine.part
        if part is None:
            self.canvas.create_text(672, 145, text="вільний", fill="gray")
            return
        left = max(part.remaining - (self.clock - self.sim.machine.started_at), 0)
        self._draw_part(647, 115, part, left)
        done = 1 - left / part.duration if part.duration else 1
        self.canvas.create_rectangle(615, 175, 730, 190, outline="black")
        self.canvas.create_rectangle(615, 175, 615 + 115 * done, 190,
                                     fill=COLORS[part.cls], outline="black")

    def _update_info(self) -> None:
        stats, now = self.sim.stats, self.sim.now
        busy = stats.busy_time / now if now else 0
        lines = [f"Час: {self.clock:.2f}   завантаження: {busy:.1%}",
                 "конвеєр  оброблено  сер. T   витіснень/деталь"]
        for k in range(3):
            times, preempts = stats.sojourns[k], stats.preempts[k]
            mean_t = f"{fmean(times):.2f}" if times else "-"
            mean_p = f"{fmean(preempts):.2f}" if preempts else "-"
            lines.append(f"{k + 1:<9}{stats.done[k]:<11}{mean_t:<9}{mean_p}")
        self.info.config(text="\n".join(lines))
        self.log_label.config(text="\n".join(self.log) or "Натисніть «Старт» або «Крок»")


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
