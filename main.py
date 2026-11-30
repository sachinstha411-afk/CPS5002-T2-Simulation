import argparse

from sim import Simulation


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--density", default="urban", choices=["open", "urban", "dense"])
    parser.add_argument("--nav", default="astar", choices=["greedy", "astar"])
    parser.add_argument("--t800", default="fsm", choices=["follow", "fsm"])
    parser.add_argument("--john", default="utility", choices=["simple", "flee", "utility"])
    parser.add_argument("--fixed-t1000", action="store_true")
    parser.add_argument("--log", default="")
    args = parser.parse_args()

    settings = {
        "density": args.density,
        "nav": args.nav,
        "t800": args.t800,
        "john": args.john,
        "t1000_adaptive": not args.fixed_t1000,
    }

    if args.headless:
        sim = Simulation(args.seed, **settings)
        result = sim.run()
        for step, text in sim.events:
            print("%4d  %s" % (step, text))
        print()
        for key, value in result.items():
            print("%-18s %s" % (key, value))
        if args.log:
            sim.save_log(args.log)
            print("log saved to", args.log)
        return

    import tkinter as tk
    from gui import App
    root = tk.Tk()
    App(root, args.seed, **settings)
    root.mainloop()


if __name__ == "__main__":
    main()
