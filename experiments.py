import argparse
import csv
import math
import os
import statistics
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sim import Simulation

OUT = "results"
OUTCOMES = ["john_escaped", "john_killed", "t1000_destroyed", "timeout"]
COLOURS = {"john_escaped": "#2f9e44", "john_killed": "#e03131", "t1000_destroyed": "#1c7ed6", "timeout": "#adb5bd"}

OLD_ENERGY = dict(energy_max=100, attack_cost=3, recharge_rule="threshold", recharge_at=30)

ITERATIONS = {
    "v1 greedy": dict(nav="greedy", t800="follow", t1000_adaptive=False, john="simple", **OLD_ENERGY),
    "v2 A*": dict(nav="astar", t800="follow", t1000_adaptive=False, john="simple", **OLD_ENERGY),
    "v3 T-1000 adaptive": dict(nav="astar", t800="follow", t1000_adaptive=True, john="simple", **OLD_ENERGY),
    "v4 T-800 FSM": dict(nav="astar", t800="fsm", t1000_adaptive=True, john="simple", **OLD_ENERGY),
    "v5a John flee": dict(nav="astar", t800="fsm", t1000_adaptive=True, john="flee", **OLD_ENERGY),
    "v5b John utility": dict(nav="astar", t800="fsm", t1000_adaptive=True, john="utility", **OLD_ENERGY),
    "v6a scarce energy": dict(recharge_rule="threshold", recharge_at=15),
    "v6b reserve rule": dict(recharge_rule="reserve"),
    "v6c safe rule (final)": dict(),
}


def matrix_configs():
    configs = {}
    for t800 in ["follow", "fsm"]:
        for adaptive in [False, True]:
            for john in ["simple", "utility"]:
                name = "%s/%s/%s" % (t800, "adaptive" if adaptive else "fixed", john)
                configs[name] = dict(t800=t800, t1000_adaptive=adaptive, john=john)
    return configs


def density_configs():
    return {d: dict(density=d) for d in ["open", "urban", "dense"]}


def energy_configs():
    return {
        "never recharge": dict(recharge_rule="threshold", recharge_at=0),
        "threshold 15": dict(recharge_rule="threshold", recharge_at=15),
        "reserve": dict(recharge_rule="reserve"),
        "safe 7 (final)": dict(recharge_rule="safe", recharge_at=7),
        "safe 25": dict(recharge_rule="safe", recharge_at=25),
    }


def scarcity_configs():
    return {
        "energy 100": dict(energy_max=100, attack_cost=3),
        "energy 50 (final)": dict(energy_max=50, attack_cost=4),
        "energy 40": dict(energy_max=40, attack_cost=5),
    }


def one_run(job):
    name, settings, seed = job
    row = Simulation(seed, **settings).run()
    row["config"] = name
    return row


def run_configs(configs, runs, pool):
    jobs = [(name, settings, seed) for name, settings in configs.items() for seed in range(1, runs + 1)]
    rows = pool.map(one_run, jobs)
    return {name: [r for r in rows if r["config"] == name] for name in configs}


def wilson(k, n):
    if n == 0:
        return 0, 0
    z = 1.96
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def two_prop_p(k1, n1, k2, n2):
    p = (k1 + k2) / (n1 + n2)
    if p in (0, 1):
        return 1.0
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (k1 / n1 - k2 / n2) / se
    return math.erfc(abs(z) / math.sqrt(2))


def summarise(groups):
    table = []
    previous = None
    for name, rows in groups.items():
        n = len(rows)
        survived = sum(r["outcome"] != "john_killed" for r in rows)
        low, high = wilson(survived, n)
        steps = [r["steps"] for r in rows]
        line = {
            "config": name,
            "runs": n,
            "john_survival_%": round(100 * survived / n, 1),
            "ci_low_%": round(100 * low, 1),
            "ci_high_%": round(100 * high, 1),
        }
        for o in OUTCOMES:
            line[o] = sum(r["outcome"] == o for r in rows)
        line["mean_steps"] = round(statistics.mean(steps), 1)
        line["sd_steps"] = round(statistics.stdev(steps), 1) if n > 1 else 0
        for key in ["john_hp", "t800_hp", "t800_energy", "john_distance", "john_hits", "t800_hits", "blocks", "encounters", "evasions", "switches", "recharges", "fire_damage"]:
            line["mean_" + key] = round(statistics.mean(r[key] for r in rows), 2)
        detect = [r["first_detection"] for r in rows if r["first_detection"] is not None]
        line["mean_first_detection"] = round(statistics.mean(detect), 1) if detect else ""
        inter = [r["first_intercept"] for r in rows if r["first_intercept"] is not None]
        line["mean_first_intercept"] = round(statistics.mean(inter), 1) if inter else ""
        if previous:
            line["p_vs_previous"] = round(two_prop_p(survived, n, previous[0], previous[1]), 4)
        else:
            line["p_vs_previous"] = ""
        previous = (survived, n)
        table.append(line)
    return table


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def print_table(title, table):
    print()
    print("=" * 90)
    print(title)
    print("=" * 90)
    print("%-26s %5s %10s %16s %6s %6s %6s %6s %7s" % ("config", "runs", "survive%", "95% CI", "esc", "kill", "T1kd", "t/o", "p"))
    for t in table:
        print("%-26s %5d %9.1f%% %7.1f-%-7.1f %6d %6d %6d %6d %7s" % (
            t["config"], t["runs"], t["john_survival_%"], t["ci_low_%"], t["ci_high_%"],
            t["john_escaped"], t["john_killed"], t["t1000_destroyed"], t["timeout"], t["p_vs_previous"]))


def outcome_chart(table, title, path):
    names = [t["config"] for t in table]
    bottom = [0] * len(names)
    plt.figure(figsize=(max(6, len(names) * 1.4), 4.5))
    for o in OUTCOMES:
        values = [100 * t[o] / t["runs"] for t in table]
        plt.bar(names, values, bottom=bottom, label=o, color=COLOURS[o])
        bottom = [b + v for b, v in zip(bottom, values)]
    plt.ylabel("% of runs")
    plt.title(title)
    plt.xticks(rotation=20, ha="right")
    plt.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1, 1))
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close()


def survival_chart(table, title, path):
    names = [t["config"] for t in table]
    values = [t["john_survival_%"] for t in table]
    low = [v - t["ci_low_%"] for v, t in zip(values, table)]
    high = [t["ci_high_%"] - v for v, t in zip(values, table)]
    plt.figure(figsize=(max(6, len(names) * 1.4), 4.5))
    plt.bar(names, values, yerr=[low, high], capsize=5, color="#4dabf7")
    plt.ylabel("John survival % (95% CI)")
    plt.ylim(0, 100)
    plt.title(title)
    plt.xticks(rotation=20, ha="right")
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close()


def steps_chart(groups, title, path):
    names = list(groups)
    data = [[r["steps"] for r in groups[n]] for n in names]
    plt.figure(figsize=(max(6, len(names) * 1.4), 4.5))
    plt.boxplot(data)
    plt.xticks(range(1, len(names) + 1), names, rotation=20, ha="right")
    plt.ylabel("simulation steps")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close()


def experiment(name, title, configs, runs, pool):
    groups = run_configs(configs, runs, pool)
    table = summarise(groups)
    all_rows = [r for rows in groups.values() for r in rows]
    write_csv(os.path.join(OUT, name + "_runs.csv"), all_rows)
    write_csv(os.path.join(OUT, name + "_summary.csv"), table)
    outcome_chart(table, title + " - outcomes", os.path.join(OUT, name + "_outcomes.png"))
    survival_chart(table, title + " - John survival", os.path.join(OUT, name + "_survival.png"))
    steps_chart(groups, title + " - run length", os.path.join(OUT, name + "_steps.png"))
    print_table(title, table)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=100)
    parser.add_argument("--only", default="", help="iterations, matrix, density, energy or scarcity")
    args = parser.parse_args()
    os.makedirs(OUT, exist_ok=True)
    plans = [
        ("iterations", "Development iterations", ITERATIONS),
        ("matrix", "Strategy matrix (T-800 / T-1000 / John)", matrix_configs()),
        ("density", "Map density scenarios (final version)", density_configs()),
        ("energy", "T-800 recharge policy (energy 50)", energy_configs()),
        ("scarcity", "T-800 energy scarcity", scarcity_configs()),
    ]
    with Pool() as pool:
        for name, title, configs in plans:
            if args.only and args.only != name:
                continue
            experiment(name, title, configs, args.runs, pool)
    print()
    print("CSV files and charts saved in", OUT)


if __name__ == "__main__":
    main()
