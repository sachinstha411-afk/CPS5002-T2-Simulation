import heapq
import random

OPEN = "."
WALL = "#"
RUBBLE = "~"
FIRE = "^"
SAFE = "S"
STATION = "E"

COST = {OPEN: 1, RUBBLE: 3, FIRE: 8, SAFE: 1, STATION: 1}
DENSITY = {"open": (5, 0.04), "urban": (14, 0.08), "dense": (24, 0.12)}
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Grid:
    def __init__(self, width=30, height=30, seed=1, density="urban"):
        self.w = width
        self.h = height
        self.rng = random.Random(seed)
        self.density = density
        for _ in range(200):
            self.make_layout()
            if self.connected():
                return
        raise RuntimeError("could not build a connected map")

    def make_layout(self):
        self.cells = [[OPEN] * self.w for _ in range(self.h)]
        count, rubble = DENSITY[self.density]
        for _ in range(count):
            bw = self.rng.randint(2, 5)
            bh = self.rng.randint(2, 5)
            x = self.rng.randint(0, self.w - bw)
            y = self.rng.randint(0, self.h - bh)
            for yy in range(y, y + bh):
                for xx in range(x, x + bw):
                    self.cells[yy][xx] = WALL
        self.safe_cells = [(x, y) for x in range(self.w - 3, self.w) for y in range(self.h - 3, self.h)]
        self.john_start = (self.rng.randint(0, 3), self.rng.randint(0, 3))
        self.t800_start = (self.john_start[0] + 1, self.john_start[1])
        for p in [self.john_start, self.t800_start]:
            self.set(p, OPEN)
        for p in self.safe_cells:
            self.set(p, SAFE)
        self.protected = {self.john_start, self.t800_start}
        for _ in range(int(self.w * self.h * rubble)):
            self.set(self.random_open(), RUBBLE)
        self.stations = []
        for _ in range(3):
            p = self.random_open()
            self.set(p, STATION)
            self.stations.append(p)
        self.fires = []
        while len(self.fires) < 6:
            p = self.random_open()
            if manhattan(p, self.john_start) > 4:
                self.set(p, FIRE)
                self.fires.append(p)
        corner = (self.w - 2, self.h - 2)
        while True:
            p = self.random_open()
            if manhattan(p, self.john_start) >= 18 and manhattan(p, corner) >= 10:
                self.t1000_start = p
                break

    def random_open(self):
        while True:
            p = (self.rng.randrange(self.w), self.rng.randrange(self.h))
            if self.cell(p) == OPEN and p not in self.protected:
                return p

    def connected(self):
        seen = self.dist_map([self.john_start], unit=True)
        needed = [self.t1000_start, self.t800_start] + self.stations
        return all(p in seen for p in needed) and any(p in seen for p in self.safe_cells)

    def cell(self, p):
        return self.cells[p[1]][p[0]]

    def set(self, p, value):
        self.cells[p[1]][p[0]] = value

    def in_bounds(self, p):
        return 0 <= p[0] < self.w and 0 <= p[1] < self.h

    def walkable(self, p):
        return self.in_bounds(p) and self.cell(p) != WALL

    def cost(self, p):
        return COST[self.cell(p)]

    def neighbours(self, p):
        result = []
        for dx, dy in DIRS:
            n = (p[0] + dx, p[1] + dy)
            if self.walkable(n):
                result.append(n)
        return result

    def astar(self, start, goal, extra=None, blocked=()):
        if start == goal:
            return []
        if not self.walkable(goal):
            return None
        frontier = [(0, 0, start)]
        came = {start: None}
        g = {start: 0}
        count = 0
        while frontier:
            _, _, cur = heapq.heappop(frontier)
            if cur == goal:
                break
            for n in self.neighbours(cur):
                if n in blocked and n != goal:
                    continue
                c = g[cur] + self.cost(n) + (extra(n) if extra else 0)
                if n not in g or c < g[n]:
                    g[n] = c
                    came[n] = cur
                    count += 1
                    heapq.heappush(frontier, (c + manhattan(n, goal), count, n))
        if goal not in came:
            return None
        path = []
        cur = goal
        while cur != start:
            path.append(cur)
            cur = came[cur]
        path.reverse()
        return path

    def greedy_step(self, start, goal, blocked=()):
        best = start
        best_d = manhattan(start, goal)
        for n in self.neighbours(start):
            if n in blocked and n != goal:
                continue
            d = manhattan(n, goal)
            if d < best_d:
                best, best_d = n, d
        return best

    def dist_map(self, sources, unit=False):
        dist = {}
        frontier = []
        for s in sources:
            if self.walkable(s):
                dist[s] = 0
                frontier.append((0, s))
        heapq.heapify(frontier)
        while frontier:
            d, cur = heapq.heappop(frontier)
            if d > dist[cur]:
                continue
            for n in self.neighbours(cur):
                nd = d + (1 if unit else self.cost(n))
                if n not in dist or nd < dist[n]:
                    dist[n] = nd
                    heapq.heappush(frontier, (nd, n))
        return dist

    def line_of_sight(self, a, b):
        x0, y0 = a
        x1, y1 = b
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while (x0, y0) != (x1, y1):
            if (x0, y0) != a and self.cells[y0][x0] == WALL:
                return False
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy
        return True

    def update_hazards(self, rng, avoid):
        if self.fires:
            old = rng.choice(self.fires)
            self.fires.remove(old)
            self.set(old, OPEN)
        for _ in range(100):
            p = (rng.randrange(self.w), rng.randrange(self.h))
            if self.cell(p) == OPEN and p not in avoid:
                self.set(p, FIRE)
                self.fires.append(p)
                break
