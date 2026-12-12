"""
run_experiments.py - automated runner for the HS assignment.

Reads config.json, runs every configuration with the documented seeds, checks
correctness on every run, and writes:
  results/runs.csv        one row per run
  results/summary.csv     mean / std / min / max per configuration
  results/summary.md      results table (markdown) for the report and slides
  results/sweep.csv       optional scaling sweep (extra, for the discussion)
  results/fig_scenarios.png  main comparison plot
  results/fig_sweep.png      messages vs ring size with the theoretical bound

Usage:  python3 run_experiments.py [config.json]
"""

import csv
import json
import math
import os
import statistics as st
import sys

from hs_sim import simulate, theory_msg_bound, theory_time_bound, lynch_msg_bound

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")


def mean_std(xs):
    return st.mean(xs), (st.stdev(xs) if len(xs) > 1 else 0.0)


def run_config(cfg, settings):
    rows = []
    for seed in settings["seeds"][: settings["runs_per_config"]]:
        r = simulate(cfg["n"], cfg["order"], seed, delay=settings["delay"],
                     jitter=settings["jitter"], announce=settings["announce"])
        rows.append({
            "config": cfg["name"], "n": r.n, "order": r.order, "seed": seed,
            "ids_clockwise": " ".join(map(str, r.ids)),
            "leader": r.leader_uid, "max_id": max(r.ids),
            "messages": r.msgs_at_leader,
            "in_flight_at_end": r.in_flight_at_leader,
            "messages_whole_run": r.msgs_total,
            "time": r.t_leader, "phases": r.phases + 1,
            "starters_per_phase": json.dumps(r.starters_per_phase),
            "msgs_per_phase": json.dumps(r.msgs_per_phase),
            "bound_msgs": theory_msg_bound(r.n),
            "bound_msgs_lynch": lynch_msg_bound(r.n),
            "bound_time": theory_time_bound(r.n),
            "correct": r.correct, "check": r.check_detail,
        })
    return rows


def summarise(rows):
    out = []
    names = list(dict.fromkeys(r["config"] for r in rows))
    for name in names:
        rs = [r for r in rows if r["config"] == name]
        m, s = mean_std([r["messages"] for r in rs])
        tm, ts = mean_std([r["time"] for r in rs])
        n = rs[0]["n"]
        out.append({
            "config": name, "n": n, "order": rs[0]["order"], "runs": len(rs),
            "msgs_mean": round(m, 1), "msgs_std": round(s, 1),
            "msgs_min": min(r["messages"] for r in rs),
            "msgs_max": max(r["messages"] for r in rs),
            "msgs_per_node": round(m / n, 2),
            "time_mean": round(tm, 1), "time_std": round(ts, 1),
            "phases_mean": round(st.mean(r["phases"] for r in rs), 1),
            "bound_msgs": rs[0]["bound_msgs"], "bound_msgs_lynch": rs[0]["bound_msgs_lynch"],
            "bound_time": rs[0]["bound_time"],
            "correct_runs": f"{sum(r['correct'] for r in rs)}/{len(rs)}",
        })
    return out


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_md(path, summary, descr):
    hdr = ("| Configuration | Setup | Messages (mean ± sd) | Min–max | Msgs/node "
           "| Completion time (units) | Phases | Bound 8n⌈log n⌉−2n | Lynch 8n(1+⌈log n⌉) | Theory time | Correct |\n"
           "|---|---|---|---|---|---|---|---|---|---|---|\n")
    lines = [hdr]
    for s in summary:
        lines.append(
            f"| {s['config']} | {descr.get(s['config'], '')} | {s['msgs_mean']} ± {s['msgs_std']} "
            f"| {s['msgs_min']}–{s['msgs_max']} | {s['msgs_per_node']} "
            f"| {s['time_mean']} ± {s['time_std']} | {s['phases_mean']} "
            f"| {s['bound_msgs']} | {s['bound_msgs_lynch']} | {s['bound_time']} | {s['correct_runs']} |\n")
    with open(path, "w") as f:
        f.writelines(lines)


# ----------------------------------------------------------------------------
# Plots
# ----------------------------------------------------------------------------
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_scenarios(rows, summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = [s["config"] for s in summary]
    ES = {"Baseline": "Base", "Scenario 1": "Escenario 1", "Scenario 2": "Escenario 2"}
    OR = {"random": "aleatorio", "ascending": "ordenado", "bitrev": "inversión de bits"}
    labels = [f"{ES.get(s['config'], s['config'])}\nn={s['n']}, {OR.get(s['order'], s['order'])}" for s in summary]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    panels = [("messages", "msgs_mean", "bound_msgs", "Mensajes de elección",
               "mensajes hasta declarar el líder"),
              ("time", "time_mean", "bound_time", "Tiempo de compleción",
               "unidades de tiempo simulado (1 = un salto)")]
    for ax, (key, mkey, bkey, title, ylab) in zip(axes, panels):
        _style(ax)
        x = range(len(names))
        ax.bar(x, [s[mkey] for s in summary], width=0.55, color=BLUE,
               edgecolor="white", linewidth=2, zorder=2, label="media de 5 ejecuciones")
        for i, name in enumerate(names):
            ys = [r[key] for r in rows if r["config"] == name]
            ax.scatter([i] * len(ys), ys, s=28, color=INK, zorder=3,
                       edgecolor="white", linewidth=1,
                       label="ejecución individual" if i == 0 else None)
            ax.hlines(summary[i][bkey], i - 0.36, i + 0.36, colors=ORANGE,
                      linestyles="--", linewidth=2, zorder=4,
                      label="teoría (cota / tiempo exacto)" if i == 0 else None)
            ax.text(i, summary[i][mkey] / 2, f"{summary[i][mkey]:g}".replace(".", ","),
                    ha="center", va="center", color="white", fontsize=10,
                    fontweight="bold", zorder=5)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, color=INK, fontsize=9)
        ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold")
        ax.set_ylabel(ylab, color=INK2, fontsize=9)
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("Hirschberg–Sinclair: coste de una elección por escenario",
                 x=0.01, ha="left", color=INK, fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_sweep(sweep_rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _style(ax)
    colors = {"bitrev": ORANGE, "random": BLUE, "ascending": AQUA}
    names = {"bitrev": "IDs en inversión de bits",
             "random": "IDs aleatorios (media de 5)",
             "ascending": "IDs ordenados (0…n−1)"}
    sizes = sorted({r["n"] for r in sweep_rows})
    for order in ["bitrev", "random", "ascending"]:
        ys = [st.mean(r["messages"] for r in sweep_rows
                      if r["n"] == n and r["order"] == order) for n in sizes]
        ax.plot(sizes, ys, marker="o", markersize=7, linewidth=2,
                color=colors[order], label=names[order],
                markeredgecolor="white", markeredgewidth=1.5)
    ax.plot(sizes, [theory_msg_bound(n) for n in sizes], linestyle="--",
            color=INK2, linewidth=1.5, label="cota 8n⌈log₂n⌉ − 2n")
    ax.plot(sizes, [n * (n + 1) // 2 for n in sizes], linestyle=":", color=INK2,
            linewidth=1.5, label="½n(n+1) (Chang–Roberts, peor orden)")
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xticks(sizes)
    ax.set_xticklabels([str(s) for s in sizes])
    ax.set_xlabel("tamaño del anillo n", color=INK2)
    ax.set_ylabel("mensajes hasta declarar el líder", color=INK2)
    ax.set_title("El coste en mensajes crece como n·log n", loc="left", color=INK,
                 fontsize=12, fontweight="bold")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def main():
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "config.json")
    with open(cfg_path) as f:
        settings = json.load(f)
    os.makedirs(OUT, exist_ok=True)

    rows = []
    for cfg in settings["configs"]:
        rows += run_config(cfg, settings)
    for order in settings.get("extra_orders_n8", []):
        rows += run_config({"name": f"Extra: n=8 {order}", "n": 8, "order": order},
                           settings)
    summary = summarise(rows)
    descr = {c["name"]: c["description"] for c in settings["configs"]}
    descr.update({f"Extra: n=8 {o}": f"8 nodes, {o} ID order (not required)"
                  for o in settings.get("extra_orders_n8", [])})

    write_csv(os.path.join(OUT, "runs.csv"), rows)
    write_csv(os.path.join(OUT, "summary.csv"), summary)
    write_md(os.path.join(OUT, "summary.md"), summary, descr)

    main_names = [c["name"] for c in settings["configs"]]
    plot_scenarios([r for r in rows if r["config"] in main_names],
                   [s for s in summary if s["config"] in main_names],
                   os.path.join(OUT, "fig_scenarios.png"))

    sw = settings.get("sweep")
    if sw:
        srows = []
        for n in sw["sizes"]:
            for order in sw["orders"]:
                srows += run_config({"name": f"sweep n={n} {order}", "n": n,
                                     "order": order}, settings)
        write_csv(os.path.join(OUT, "sweep.csv"), srows)
        plot_sweep(srows, os.path.join(OUT, "fig_sweep.png"))
        if not all(r["correct"] for r in srows):
            print("WARNING: a sweep run failed the correctness check")

    bad = [r for r in rows if not r["correct"]]
    print(open(os.path.join(OUT, "summary.md")).read())
    print("All runs correct." if not bad else f"{len(bad)} INCORRECT runs!")


if __name__ == "__main__":
    main()
