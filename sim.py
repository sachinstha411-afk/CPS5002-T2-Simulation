import csv
import random

from config import make_config
from grid import Grid, manhattan, FIRE, RUBBLE
from agents import John, T800, T1000

DAMAGE = {
    ("T-1000", "John"): 25,
    ("T-1000", "T-800"): 15,
    ("T-800", "T-1000"): 20,
}
FIRE_DAMAGE = 5
T1000_REGEN = 3
STAGGER_CHANCE = 0.3


class Simulation:
    def __init__(self, seed=1, **settings):
        self.cfg = make_config(**settings)
        self.seed = seed
        self.rng = random.Random(seed)
        self.grid = Grid(self.cfg["width"], self.cfg["height"], seed, self.cfg["density"])
        self.john = John(self.grid.john_start, self.cfg["vision_john"])
        self.t800 = T800(self.grid.t800_start, self.cfg["vision_t800"], self.cfg)
        self.t1000 = T1000(self.grid.t1000_start, self.cfg["vision_t1000"])
        self.agents = [self.john, self.t800, self.t1000]
        self.step_no = 0
        self.done = False
        self.outcome = None
        self.log = []
        self.events = []
        self.safe_map = self.grid.dist_map(self.grid.safe_cells)
        self.m = {
            "john_hits": 0,
            "t800_hits": 0,
            "t800_damage_taken": 0,
            "blocks": 0,
            "encounters": 0,
            "first_detection": None,
            "first_intercept": None,
            "switches": 0,
            "recharges": 0,
            "fire_damage": 0,
            "evasions": 0,
        }
        self.in_danger = False
        self.hits_at_danger = 0

    def event(self, text):
        self.events.append((self.step_no, text))

    def occupied(self, p, ignore=None):
        return any(a.alive and a.pos == p and a is not ignore for a in self.agents)

    def agent_at(self, p):
        for a in self.agents:
            if a.alive and a.pos == p:
                return a
        return None

    def step_towards(self, agent, goal, extra=None):
        if goal is None or goal == agent.pos:
            agent.path = []
            return agent.pos
        others = {a.pos for a in self.agents if a is not agent and a.alive}
        if self.cfg["nav"] == "greedy":
            nxt = self.grid.greedy_step(agent.pos, goal, others)
            agent.path = [nxt]
        else:
            path = self.grid.astar(agent.pos, goal, extra, others)
            if path is None:
                path = self.grid.astar(agent.pos, goal, extra)
            if not path:
                agent.path = []
                return agent.pos
            agent.path = path
            nxt = path[0]
        if nxt in others:
            if agent is self.t1000 and nxt == self.t800.pos:
                self.m["blocks"] += 1
                self.t1000.stuck += 1
            return agent.pos
        return nxt

    def step(self):
        if self.done:
            return
        self.step_no += 1
        saw_john = "John" in self.t1000.seen
        for a in self.agents:
            if a.alive:
                a.perceive(self)
        if self.cfg["intel_every"] and self.step_no % self.cfg["intel_every"] == 1:
            self.give_intel()
        if self.t1000.alive and "John" in self.t1000.seen and not saw_john:
            self.m["encounters"] += 1
            if self.m["first_detection"] is None:
                self.m["first_detection"] = self.step_no
            self.event("T-1000 spotted John")
        for a in self.agents:
            if self.done or not a.alive:
                continue
            if a.wait > 0:
                a.wait -= 1
                self.record(a, "wait", None)
                continue
            action, arg = a.decide(self)
            self.apply(a, action, arg)
            self.check_end()
            if a is self.t1000 and action == "move" and self.step_no % 2 == 0 and not self.done:
                a.perceive(self)
                action, arg = a.decide(self)
                if action == "move":
                    self.apply(a, action, arg)
                    self.check_end()
        if not self.done:
            self.update_environment()
            self.check_end()
        self.track_evasions()

    def track_evasions(self):
        if not (self.john.alive and self.t1000.alive):
            return
        d = manhattan(self.john.pos, self.t1000.pos)
        if d <= 2 and not self.in_danger:
            self.in_danger = True
            self.hits_at_danger = self.m["john_hits"]
        elif self.in_danger and d >= 5:
            self.in_danger = False
            if self.m["john_hits"] == self.hits_at_danger:
                self.m["evasions"] += 1
                self.event("John evaded the T-1000")

    def give_intel(self):
        noise = self.cfg["intel_noise"]
        x = min(self.grid.w - 1, max(0, self.john.pos[0] + self.rng.randint(-noise, noise)))
        y = min(self.grid.h - 1, max(0, self.john.pos[1] + self.rng.randint(-noise, noise)))
        guess = (x, y) if self.grid.walkable((x, y)) else self.john.pos
        self.t1000.last_seen["John"] = (guess, self.step_no)
        self.event("T-1000 got intel: John near %s" % (guess,))

    def apply(self, agent, action, arg):
        if action == "move":
            other = self.agent_at(arg)
            if other is not None:
                if agent is self.t1000 and other is self.t800:
                    self.m["blocks"] += 1
                    self.t1000.stuck += 1
                action = "blocked"
                agent.on_rest(self)
            else:
                agent.pos = arg
                agent.distance += 1
                agent.on_move()
                if self.grid.cell(arg) == RUBBLE and agent is not self.t1000:
                    agent.wait = 1
                if agent is self.john and self.john.stamina < 25:
                    agent.wait = 1
        elif action == "attack":
            target = arg
            if target.alive and manhattan(agent.pos, target.pos) == 1:
                dmg = DAMAGE[(agent.name, target.name)]
                target.hp = max(0, target.hp - dmg)
                agent.on_attack()
                if target is self.john:
                    self.m["john_hits"] += 1
                elif agent is self.t800:
                    self.m["t800_hits"] += 1
                    if self.rng.random() < STAGGER_CHANCE:
                        target.wait = 1
                        self.event("T-1000 staggered")
                else:
                    self.m["t800_damage_taken"] += dmg
                self.event("%s hit %s for %d (hp %d)" % (agent.name, target.name, dmg, target.hp))
                if target.hp <= 0:
                    target.alive = False
                    self.event("%s destroyed" % target.name)
            else:
                action = "missed"
        else:
            agent.on_rest(self)
        self.record(agent, action, arg)

    def record(self, agent, action, arg):
        if hasattr(arg, "name"):
            arg = arg.name
        self.log.append({
            "step": self.step_no,
            "agent": agent.name,
            "x": agent.pos[0],
            "y": agent.pos[1],
            "hp": agent.hp,
            "resource": agent.resource(),
            "state": agent.state,
            "sees": "|".join(sorted(agent.seen)),
            "decision": agent.decision,
            "action": action,
            "target": arg,
        })

    def update_environment(self):
        for a in self.agents:
            if a.alive and self.grid.cell(a.pos) == FIRE:
                a.hp = max(0, a.hp - FIRE_DAMAGE)
                self.m["fire_damage"] += FIRE_DAMAGE
                self.event("%s burned (hp %d)" % (a.name, a.hp))
                if a.hp <= 0:
                    a.alive = False
                    self.event("%s destroyed by fire" % a.name)
        t = self.t1000
        if t.alive and self.grid.cell(t.pos) != FIRE:
            t.hp = min(t.max_hp, t.hp + T1000_REGEN)
        every = self.cfg["hazard_change_every"]
        if every and self.step_no % every == 0:
            avoid = {a.pos for a in self.agents} | set(self.grid.stations)
            self.grid.update_hazards(self.rng, avoid)
            self.safe_map = self.grid.dist_map(self.grid.safe_cells)
            self.event("fire moved")

    def check_end(self):
        if self.done:
            return
        if not self.john.alive:
            self.finish("john_killed")
        elif self.john.pos in self.grid.safe_cells:
            self.finish("john_escaped")
        elif not self.t1000.alive:
            self.finish("t1000_destroyed")
        elif self.step_no >= self.cfg["max_steps"]:
            self.finish("timeout")

    def finish(self, outcome):
        self.done = True
        self.outcome = outcome
        self.event("END: " + outcome)

    def run(self):
        while not self.done:
            self.step()
        return self.summary()

    def summary(self):
        row = {
            "seed": self.seed,
            "outcome": self.outcome,
            "steps": self.step_no,
            "john_hp": self.john.hp,
            "t800_hp": self.t800.hp,
            "t1000_hp": self.t1000.hp,
            "john_distance": self.john.distance,
            "t800_energy": self.t800.energy,
        }
        row.update(self.m)
        return row

    def save_log(self, path):
        if not self.log:
            return
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(self.log[0].keys()))
            writer.writeheader()
            writer.writerows(self.log)
