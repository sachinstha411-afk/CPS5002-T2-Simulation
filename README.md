# Terminator 2 Multi-Agent Simulation (CPS5002)

Python 3.12+. Needs only the standard library, tkinter and matplotlib.

## Files
| File | What it does |
|---|---|
| `config.py` | All settings. The switches (`nav`, `t800`, `t1000_adaptive`, `john`) turn the earlier versions back on so you can compare them |
| `grid.py` | 30×30 map: buildings, rubble, fire, safe zone, chargers. A*, greedy step, distance maps, line of sight |
| `agents.py` | John (utility AI), T-800 (finite-state machine), T-1000 (behaviour tree with strategy switching) |
| `sim.py` | Step loop: perceive → decide → act → environment → check end. Combat, logging, metrics |
| `gui.py` | tkinter viewer (Start / Step / Reset / Save log) |
| `main.py` | Runs the GUI, or a single run in the terminal |
| `experiments.py` | Repeated runs over fixed seeds. Writes CSV files and charts to `results/` |
| `tests.py` | 25 unit tests |

## Run
```
pip install -r requirements.txt
python main.py
python main.py --seed 5
python main.py --headless --seed 5 --log log_seed5.csv
python main.py --nav greedy --t800 follow --john simple --fixed-t1000
python experiments.py --runs 100
python experiments.py --only matrix --runs 100
python experiments.py --only energy --runs 100
python -m unittest tests -v
```

## Agents
**John** - utility AI. He scores every move by progress towards the safe zone, a penalty for cells close to the T-1000, a bonus for staying near the T-800, a fire penalty and a rest bonus when tired. Moving costs stamina. Below 25 stamina he moves at half speed, and at 0 he has to rest.

**T-800** - finite-state machine: FOLLOW, INTERCEPT, DEFEND, ENGAGE, GUARD, PURSUE, RECHARGE, DEPLETED.
- Energy 50: moving costs 1, attacking costs 4, a charger gives 15 per step. At 0 it can only rest (+1).
- Recharge rule "safe": go to a charger only when the T-1000 is not close to John, and stay until full.
- It works out a threat level from how close the T-1000 is to John.
- It intercepts on the T-1000's predicted A* path, but stays within 3 cells of John.
- It recharges at a charger when energy is low and the threat is low.
- It steps aside when it is blocking John's route.

**T-1000** - behaviour tree:
attack John → retreat when damaged → fight a blocking T-800 → pursue → search.
- It pursues with one of three strategies: direct, flank (A* that avoids the T-800) or ambush (waits near the safe zone).
- It switches strategy when it stops making progress.
- It gets noisy "police radio" information about where John is every 10 steps.
- It regenerates health and moves 1.5 cells per step.

## Versions used for the development iterations
| Version | Settings |
|---|---|
| v1 | greedy navigation, T-800 follow only, fixed T-1000, simple John |
| v2 | A* navigation |
| v3 | adaptive T-1000 (behaviour tree + strategy switching + retreat) |
| v4 | T-800 FSM |
| v5a | John "flee" utility (maximise distance from the T-1000) - did not work well |
| v5b | John utility v2 (avoid cells near the T-1000, stay near the T-800) |
| v6a | scarce T-800 energy (50, attack costs 4), simple threshold recharge |
| v6b | "reserve" recharge rule: leave to recharge before running empty - failed |
| v6c | "safe" recharge rule: recharge only when the threat is low, fill up (final) |
