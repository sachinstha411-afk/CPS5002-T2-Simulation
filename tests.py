import unittest

from grid import Grid, WALL, OPEN, FIRE, manhattan
from sim import Simulation


def empty_grid(sim):
    g = sim.grid
    for y in range(g.h):
        for x in range(g.w):
            if g.cells[y][x] not in ("S",):
                g.cells[y][x] = OPEN
    g.fires = []
    sim.safe_map = g.dist_map(g.safe_cells)


class GridTests(unittest.TestCase):
    def test_size_at_least_20(self):
        g = Grid(30, 30, seed=3)
        self.assertGreaterEqual(g.w, 20)
        self.assertGreaterEqual(g.h, 20)

    def test_boundaries_not_walkable(self):
        g = Grid(30, 30, seed=3)
        self.assertFalse(g.walkable((-1, 0)))
        self.assertFalse(g.walkable((0, 30)))
        for p in [(0, 0), (29, 29)]:
            for n in g.neighbours(p):
                self.assertTrue(g.in_bounds(n))

    def test_map_is_connected_for_many_seeds(self):
        for seed in range(1, 40):
            for density in ["open", "urban", "dense"]:
                g = Grid(30, 30, seed, density)
                reach = g.dist_map([g.john_start], unit=True)
                self.assertIn(g.t1000_start, reach)
                self.assertTrue(any(c in reach for c in g.safe_cells))

    def test_astar_goes_around_wall(self):
        g = Grid(30, 30, seed=1)
        g.cells = [[OPEN] * 30 for _ in range(30)]
        for y in range(0, 25):
            g.cells[y][10] = WALL
        path = g.astar((5, 5), (15, 5))
        self.assertIsNotNone(path)
        self.assertTrue(all(g.walkable(p) for p in path))
        self.assertGreater(len(path), 10)

    def test_greedy_gets_stuck_behind_wall(self):
        g = Grid(30, 30, seed=1)
        g.cells = [[OPEN] * 30 for _ in range(30)]
        for y in range(0, 25):
            g.cells[y][10] = WALL
        self.assertEqual(g.greedy_step((9, 5), (15, 5)), (9, 5))

    def test_astar_no_path(self):
        g = Grid(30, 30, seed=1)
        g.cells = [[OPEN] * 30 for _ in range(30)]
        for y in range(30):
            g.cells[y][10] = WALL
        self.assertIsNone(g.astar((5, 5), (15, 5)))

    def test_line_of_sight_blocked_by_building(self):
        g = Grid(30, 30, seed=1)
        g.cells = [[OPEN] * 30 for _ in range(30)]
        self.assertTrue(g.line_of_sight((2, 2), (8, 2)))
        g.cells[2][5] = WALL
        self.assertFalse(g.line_of_sight((2, 2), (8, 2)))


class SimulationTests(unittest.TestCase):
    def test_same_seed_same_result(self):
        a = Simulation(7).run()
        b = Simulation(7).run()
        self.assertEqual(a, b)

    def test_simulation_always_terminates(self):
        for seed in range(1, 15):
            sim = Simulation(seed, max_steps=150)
            result = sim.run()
            self.assertIn(result["outcome"], ["john_escaped", "john_killed", "t1000_destroyed", "timeout"])
            self.assertLessEqual(result["steps"], 150)

    def test_agents_never_share_a_cell_or_enter_walls(self):
        for seed in range(1, 10):
            sim = Simulation(seed)
            while not sim.done:
                sim.step()
                alive = [a.pos for a in sim.agents if a.alive]
                self.assertEqual(len(alive), len(set(alive)))
                for p in alive:
                    self.assertTrue(sim.grid.walkable(p))

    def test_john_escapes_when_next_to_safe_zone(self):
        sim = Simulation(2)
        sim.john.pos = (26, 27)
        sim.t1000.pos = (0, 29) if sim.grid.walkable((0, 29)) else sim.t1000.pos
        empty_grid(sim)
        sim.run()
        self.assertEqual(sim.outcome, "john_escaped")

    def test_t1000_kills_unprotected_john(self):
        sim = Simulation(2)
        empty_grid(sim)
        sim.t800.alive = False
        sim.john.pos = (5, 5)
        sim.t1000.pos = (6, 5)
        sim.john.stamina = 0
        for _ in range(12):
            sim.step()
            if sim.done:
                break
        self.assertEqual(sim.outcome, "john_killed")

    def test_t800_attacks_adjacent_t1000(self):
        sim = Simulation(2)
        empty_grid(sim)
        sim.john.pos = (5, 5)
        sim.t800.pos = (6, 5)
        sim.t1000.pos = (7, 5)
        sim.step()
        self.assertLess(sim.t1000.hp, sim.t1000.max_hp + 1)
        self.assertGreater(sim.m["t800_hits"], 0)

    def test_fire_damages_agent(self):
        sim = Simulation(2)
        empty_grid(sim)
        sim.john.pos = (5, 5)
        sim.grid.cells[5][5] = FIRE
        hp = sim.john.hp
        sim.update_environment()
        self.assertEqual(sim.john.hp, hp - 5)

    def test_t800_with_no_energy_cannot_move(self):
        sim = Simulation(2)
        empty_grid(sim)
        sim.t800.energy = 0
        start = sim.t800.pos
        sim.john.pos = (10, 10)
        sim.step()
        self.assertEqual(sim.t800.pos, start)
        self.assertEqual(sim.t800.state, "DEPLETED")

    def test_t800_goes_to_recharge_when_low(self):
        sim = Simulation(2)
        sim.t800.energy = 10
        sim.t1000.pos = sim.grid.t1000_start
        sim.step()
        self.assertEqual(sim.t800.state, "RECHARGE")

    def test_john_exhausted_must_rest(self):
        sim = Simulation(2)
        sim.john.stamina = 0
        start = sim.john.pos
        sim.step()
        self.assertEqual(sim.john.pos, start)

    def test_t1000_switches_strategy_when_stuck(self):
        sim = Simulation(2)
        sim.t1000.stuck = 30
        sim.t1000.best = 0
        sim.t1000.last_seen["John"] = (sim.john.pos, 1)
        sim.step_no = 1
        sim.t1000.decide(sim)
        self.assertEqual(sim.t1000.strategy, "flank")
        self.assertEqual(sim.m["switches"], 1)

    def test_fixed_t1000_never_switches(self):
        for seed in range(1, 8):
            result = Simulation(seed, t1000_adaptive=False).run()
            self.assertEqual(result["switches"], 0)

    def test_log_records_perception_decision_action(self):
        sim = Simulation(3)
        sim.step()
        row = sim.log[0]
        for key in ["step", "agent", "sees", "state", "decision", "action"]:
            self.assertIn(key, row)

    def test_energy_settings_used(self):
        sim = Simulation(2, energy_max=40, move_cost=2, attack_cost=5)
        self.assertEqual(sim.t800.energy, 40)
        sim.t800.on_move()
        self.assertEqual(sim.t800.energy, 38)
        sim.t800.on_attack()
        self.assertEqual(sim.t800.energy, 33)

    def test_safe_rule_does_not_recharge_under_threat(self):
        sim = Simulation(2, recharge_rule="safe")
        empty_grid(sim)
        sim.john.pos = (10, 10)
        sim.t800.pos = (11, 10)
        sim.t1000.pos = (14, 10)
        sim.t800.energy = 3
        sim.step()
        self.assertNotEqual(sim.t800.state, "RECHARGE")

    def test_reserve_rule_leaves_john_when_low(self):
        sim = Simulation(2, recharge_rule="reserve")
        empty_grid(sim)
        sim.john.pos = (10, 10)
        sim.t800.pos = (11, 10)
        sim.t1000.pos = (16, 10)
        sim.t800.energy = 5
        sim.step()
        self.assertEqual(sim.t800.state, "RECHARGE")

    def test_evasion_counted(self):
        sim = Simulation(2)
        sim.in_danger = True
        sim.hits_at_danger = 0
        sim.john.pos = (0, 0)
        sim.t1000.pos = sim.grid.t1000_start
        sim.track_evasions()
        self.assertEqual(sim.m["evasions"], 1)

    def test_unknown_setting_rejected(self):
        with self.assertRaises(KeyError):
            Simulation(1, speed=5)


if __name__ == "__main__":
    unittest.main()
