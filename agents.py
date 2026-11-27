from grid import manhattan, FIRE

LEASH = 3


class Sequence:
    def __init__(self, *children):
        self.children = children

    def run(self, agent, sim):
        for child in self.children:
            if not child.run(agent, sim):
                return False
        return True


class Selector:
    def __init__(self, *children):
        self.children = children

    def run(self, agent, sim):
        for child in self.children:
            if child.run(agent, sim):
                return True
        return False


class Condition:
    def __init__(self, fn):
        self.fn = fn

    def run(self, agent, sim):
        return self.fn(agent, sim)


class Action:
    def __init__(self, fn):
        self.fn = fn

    def run(self, agent, sim):
        self.fn(agent, sim)
        return True


class Agent:
    def __init__(self, name, pos, hp, vision):
        self.name = name
        self.pos = pos
        self.hp = hp
        self.max_hp = hp
        self.vision = vision
        self.alive = True
        self.state = "IDLE"
        self.decision = ""
        self.seen = {}
        self.last_seen = {}
        self.wait = 0
        self.distance = 0
        self.path = []

    def perceive(self, sim):
        self.seen = {}
        for other in sim.agents:
            if other is self or not other.alive:
                continue
            if manhattan(self.pos, other.pos) <= self.vision and sim.grid.line_of_sight(self.pos, other.pos):
                self.seen[other.name] = other.pos
                self.last_seen[other.name] = (other.pos, sim.step_no)

    def remembered(self, name, sim, max_age):
        if name in self.seen:
            return self.seen[name]
        if name in self.last_seen:
            pos, when = self.last_seen[name]
            if sim.step_no - when <= max_age:
                return pos
        return None

    def move_or_rest(self, sim, goal, extra=None):
        nxt = sim.step_towards(self, goal, extra)
        if nxt == self.pos:
            return ("rest", None)
        return ("move", nxt)

    def resource(self):
        return ""

    def on_move(self):
        pass

    def on_attack(self):
        pass

    def on_rest(self, sim):
        pass


class John(Agent):
    def __init__(self, pos, vision):
        super().__init__("John", pos, 100, vision)
        self.stamina = 100

    def resource(self):
        return self.stamina

    def on_move(self):
        self.stamina = max(0, self.stamina - 2)

    def on_rest(self, sim):
        self.stamina = min(100, self.stamina + 4)

    def known_threat(self, sim):
        if not sim.t1000.alive:
            return None
        if "T-1000" in sim.t800.seen and sim.t800.alive:
            return sim.t800.seen["T-1000"]
        return self.remembered("T-1000", sim, 10)

    def decide(self, sim):
        if self.stamina <= 0:
            self.state = "EXHAUSTED"
            self.decision = "stamina empty, must rest"
            return ("rest", None)
        if sim.cfg["john"] == "simple":
            self.state = "TRAVEL"
            goal = min(sim.grid.safe_cells, key=lambda c: sim.safe_map.get(c, 999) + manhattan(c, self.pos))
            self.decision = "head to safe zone"
            return self.move_or_rest(sim, goal)
        threat = self.known_threat(sim)
        danger = 0.0
        threat_map = None
        if threat:
            danger = max(0.0, (10 - manhattan(self.pos, threat)) / 10)
            threat_map = sim.grid.dist_map([threat], unit=True)
        options = [self.pos] + [n for n in sim.grid.neighbours(self.pos) if not sim.occupied(n)]
        scores = {}
        here_safe = sim.safe_map.get(self.pos, 999)
        for c in options:
            s = here_safe - sim.safe_map.get(c, 999)
            if threat_map and sim.cfg["john"] == "flee":
                s += 2.5 * danger * (threat_map.get(c, 0) - threat_map.get(self.pos, 0))
                if sim.t800.alive:
                    s -= 0.4 * danger * manhattan(c, sim.t800.pos)
            elif threat_map:
                gap = threat_map.get(c, 99)
                if gap <= 1:
                    s -= 4
                elif gap == 2:
                    s -= 2
                elif gap == 3:
                    s -= 0.5
                if sim.t800.alive and manhattan(c, sim.t800.pos) <= 2:
                    s += 0.3 * danger
            if sim.grid.cell(c) == FIRE:
                s -= 6
            if c == self.pos:
                tired = 1 - self.stamina / 100
                s += tired * (1.5 if danger < 0.2 else 0.2)
            scores[c] = round(s, 2)
        best = max(scores.values())
        choice = sim.rng.choice([c for c in options if scores[c] == best])
        if danger >= 0.3:
            self.state = "FLEE"
        elif choice == self.pos:
            self.state = "REST"
        else:
            self.state = "TRAVEL"
        top = sorted(scores.items(), key=lambda kv: -kv[1])[:3]
        self.decision = "danger=%.1f " % danger + " ".join("%s:%s" % (c, v) for c, v in top)
        if choice == self.pos:
            return ("rest", None)
        return ("move", choice)


class T800(Agent):
    def __init__(self, pos, vision, cfg):
        super().__init__("T-800", pos, 200, vision)
        self.max_energy = cfg["energy_max"]
        self.move_cost = cfg["move_cost"]
        self.attack_cost = cfg["attack_cost"]
        self.energy = self.max_energy
        self.threat_level = 0.0
        self.charging = False

    def resource(self):
        return self.energy

    def on_move(self):
        self.energy = max(0, self.energy - self.move_cost)

    def on_attack(self):
        self.energy = max(0, self.energy - self.attack_cost)

    def on_rest(self, sim):
        gain = 15 if self.pos in sim.grid.stations else 1
        self.energy = min(self.max_energy, self.energy + gain)

    def threat_pos(self, sim):
        if not sim.t1000.alive:
            return None
        if "T-1000" in sim.john.seen:
            return sim.john.seen["T-1000"]
        return self.remembered("T-1000", sim, 6)

    def set_state(self, sim, state, why):
        if state == "RECHARGE" and self.state != "RECHARGE":
            sim.m["recharges"] += 1
        if state == "INTERCEPT" and sim.m["first_intercept"] is None:
            sim.m["first_intercept"] = sim.step_no
        self.state = state
        self.decision = why

    def decide(self, sim):
        john = sim.john
        t = sim.t1000
        threat = self.threat_pos(sim)
        self.threat_level = 0.0 if threat is None else round(max(0.0, 1 - manhattan(threat, john.pos) / 15), 2)
        adjacent = t.alive and manhattan(self.pos, t.pos) == 1
        if self.energy <= 0:
            self.set_state(sim, "DEPLETED", "no energy")
            return ("rest", None)
        if sim.cfg["t800"] == "follow":
            if adjacent:
                self.set_state(sim, "ENGAGE", "T-1000 adjacent")
                return ("attack", t)
            self.set_state(sim, "FOLLOW", "stay next to John")
            if manhattan(self.pos, john.pos) > 1:
                return self.move_or_rest(sim, john.pos)
            return self.make_way(sim)
        if sim.cfg["recharge_rule"] == "reserve" and self.should_recharge(sim):
            station = min(sim.grid.stations, key=lambda s: manhattan(s, self.pos))
            self.set_state(sim, "RECHARGE", "energy=%d, keep enough to reach %s" % (self.energy, station))
            if self.pos == station:
                return ("rest", None)
            return self.move_or_rest(sim, station)
        if adjacent:
            self.set_state(sim, "ENGAGE", "T-1000 adjacent, hp=%d" % self.hp)
            return ("attack", t)
        if t.alive and threat and manhattan(t.pos, john.pos) == 1 and manhattan(self.pos, john.pos) <= 2:
            self.set_state(sim, "DEFEND", "T-1000 next to John, attack it")
            return self.move_or_rest(sim, t.pos)
        if threat and self.threat_level > 0.3:
            if self.hp <= 60:
                self.set_state(sim, "GUARD", "low hp, shield John threat=%.2f" % self.threat_level)
                return self.move_or_rest(sim, self.guard_cell(sim, threat))
            spot = self.intercept_cell(sim, threat)
            if spot:
                self.set_state(sim, "INTERCEPT", "cut path at %s threat=%.2f" % (spot, self.threat_level))
                return self.move_or_rest(sim, spot)
            self.set_state(sim, "GUARD", "no intercept point threat=%.2f" % self.threat_level)
            return self.move_or_rest(sim, self.guard_cell(sim, threat))
        if sim.cfg["recharge_rule"] != "reserve" and self.should_recharge(sim):
            station = min(sim.grid.stations, key=lambda s: manhattan(s, self.pos))
            self.set_state(sim, "RECHARGE", "energy=%d go to %s" % (self.energy, station))
            if self.pos == station:
                return ("rest", None)
            return self.move_or_rest(sim, station)
        if threat and self.hp > 100 and self.energy > 0.4 * self.max_energy and manhattan(self.pos, threat) <= 4:
            self.set_state(sim, "PURSUE", "T-1000 close, attack first")
            return self.move_or_rest(sim, threat)
        self.set_state(sim, "FOLLOW", "stay next to John")
        if manhattan(self.pos, john.pos) > 1:
            return self.move_or_rest(sim, john.pos)
        return self.make_way(sim)

    def should_recharge(self, sim):
        rule = sim.cfg["recharge_rule"]
        if rule == "threshold":
            return self.energy < sim.cfg["recharge_at"] and self.threat_level < 0.2
        t = sim.t1000
        if t.alive and manhattan(t.pos, sim.john.pos) <= 1:
            self.charging = False
            return False
        station = min(sim.grid.stations, key=lambda s: manhattan(s, self.pos))
        trip = manhattan(self.pos, station) * self.move_cost
        if rule == "reserve" and self.energy <= trip + sim.cfg["energy_reserve"]:
            self.charging = True
        if rule == "safe":
            if self.threat_level >= 0.3:
                self.charging = False
                return False
            if self.threat_level < 0.1 and self.energy < sim.cfg["recharge_at"] + trip:
                self.charging = True
        if self.charging and self.energy >= self.max_energy:
            self.charging = False
        return self.charging

    def make_way(self, sim):
        john = sim.john.pos
        here = sim.safe_map.get(self.pos, 999)
        if here >= sim.safe_map.get(john, 999):
            return ("rest", None)
        cells = [c for c in sim.grid.neighbours(self.pos)
                 if not sim.occupied(c) and manhattan(c, john) <= 2 and sim.grid.cell(c) != FIRE]
        if not cells:
            return ("rest", None)
        self.decision = "step aside, blocking John's route"
        return ("move", max(cells, key=lambda c: sim.safe_map.get(c, 0)))

    def intercept_cell(self, sim, threat):
        path = sim.grid.astar(threat, sim.john.pos)
        if not path or len(path) < 2:
            return None
        for i, cell in enumerate(path[:-1]):
            if manhattan(cell, sim.john.pos) > LEASH:
                continue
            if manhattan(self.pos, cell) <= i + 1 and not sim.occupied(cell, ignore=self):
                return cell
        return None

    def guard_cell(self, sim, threat):
        john = sim.john.pos
        cells = [c for c in sim.grid.neighbours(john) if not sim.occupied(c, ignore=self)]
        if not cells:
            return john
        return min(cells, key=lambda c: manhattan(c, threat))


class T1000(Agent):
    STRATEGIES = ["direct", "flank", "ambush"]

    def __init__(self, pos, vision):
        super().__init__("T-1000", pos, 250, vision)
        self.strategy = "direct"
        self.stuck = 0
        self.best = None
        self.waited = 0
        self.waypoint = None
        self.ambush_point = None
        self.retreating = False
        self.action = ("rest", None)
        self.tree = Selector(
            Sequence(Condition(T1000.john_adjacent), Action(T1000.attack_john)),
            Sequence(Condition(T1000.should_retreat), Action(T1000.retreat)),
            Sequence(Condition(T1000.guardian_in_way), Action(T1000.attack_guardian)),
            Sequence(Condition(T1000.knows_john), Action(T1000.pursue)),
            Action(T1000.search),
        )

    def resource(self):
        return self.strategy

    def decide(self, sim):
        self.action = ("rest", None)
        self.tree.run(self, sim)
        return self.action

    def john_adjacent(self, sim):
        return sim.john.alive and manhattan(self.pos, sim.john.pos) == 1

    def attack_john(self, sim):
        self.state = "ATTACK"
        self.decision = "John adjacent"
        self.action = ("attack", sim.john)

    def should_retreat(self, sim):
        if not sim.cfg["t1000_adaptive"] or not sim.t800.alive:
            return False
        john_close = "John" in self.seen and manhattan(self.pos, sim.john.pos) <= 3
        if self.hp < 60 and not john_close:
            self.retreating = True
        elif self.hp >= 120 or john_close:
            self.retreating = False
        return self.retreating

    def retreat(self, sim):
        away = sim.grid.dist_map([sim.t800.pos], unit=True)
        options = [n for n in sim.grid.neighbours(self.pos) if not sim.occupied(n)] + [self.pos]
        best = max(options, key=lambda c: away.get(c, 0) - (5 if sim.grid.cell(c) == FIRE else 0))
        self.state = "RETREAT"
        self.decision = "hp=%d regenerate away from T-800" % self.hp
        self.action = ("rest", None) if best == self.pos else ("move", best)

    def guardian_in_way(self, sim):
        if not sim.t800.alive or manhattan(self.pos, sim.t800.pos) != 1:
            return False
        return not sim.cfg["t1000_adaptive"] or self.strategy == "direct"

    def attack_guardian(self, sim):
        self.state = "FIGHT"
        self.decision = "T-800 blocking, strategy=%s" % self.strategy
        self.stuck += 1
        self.action = ("attack", sim.t800)

    def knows_john(self, sim):
        return sim.john.alive and self.remembered("John", sim, 15) is not None

    def pursue(self, sim):
        target = self.remembered("John", sim, 15)
        seen = "John" in self.seen
        extra = None
        goal = target
        if self.strategy == "flank" and sim.t800.alive:
            t800 = sim.t800.pos
            extra = lambda c: 6 if manhattan(c, t800) <= 2 else 0
        if self.strategy == "ambush" and not (seen and manhattan(self.pos, target) <= 5):
            if self.ambush_point is None:
                self.ambush_point = self.find_ambush_point(sim, target)
            goal = self.ambush_point
            if self.pos == goal:
                self.waited += 1
        d = manhattan(self.pos, target)
        if self.best is None or d < self.best:
            self.best = d
            self.stuck = 0
        elif self.strategy != "ambush":
            self.stuck += 1
        if sim.cfg["t1000_adaptive"] and (self.stuck >= 12 or self.waited >= 25):
            self.switch_strategy(sim, target)
        if not seen and self.pos == target:
            self.last_seen.pop("John", None)
        self.state = "PURSUE"
        self.decision = "%s target=%s goal=%s stuck=%d" % (self.strategy, target, goal, self.stuck)
        self.action = self.move_or_rest(sim, goal, extra)

    def find_ambush_point(self, sim, john_pos):
        safe = min(sim.grid.safe_cells, key=lambda c: manhattan(c, john_pos))
        path = sim.grid.astar(john_pos, safe)
        if not path:
            return safe
        return path[max(0, len(path) - 5)]

    def switch_strategy(self, sim, target):
        old = self.strategy
        self.strategy = self.STRATEGIES[(self.STRATEGIES.index(old) + 1) % len(self.STRATEGIES)]
        self.stuck = 0
        self.best = None
        self.waited = 0
        self.ambush_point = None
        sim.m["switches"] += 1
        sim.event("T-1000 switched strategy %s -> %s" % (old, self.strategy))

    def search(self, sim):
        if self.waypoint is None or self.pos == self.waypoint or sim.rng.random() < 0.02:
            self.waypoint = self.pick_waypoint(sim)
        self.state = "SEARCH"
        self.decision = "no info on John, waypoint=%s" % (self.waypoint,)
        self.action = self.move_or_rest(sim, self.waypoint)

    def pick_waypoint(self, sim):
        grid = sim.grid
        corner = (grid.w - 2, grid.h - 2)
        for _ in range(200):
            p = (sim.rng.randrange(grid.w), sim.rng.randrange(grid.h))
            if not grid.walkable(p):
                continue
            if sim.cfg["t1000_adaptive"] and not (5 <= manhattan(p, corner) <= 16):
                continue
            return p
        return self.pos
