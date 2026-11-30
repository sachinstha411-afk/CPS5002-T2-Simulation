import tkinter as tk

from sim import Simulation
from grid import WALL, RUBBLE, FIRE, SAFE, STATION

CELL = 22
BG = "#000000"
WALL_FILL = "#0b0b3b"
WALL_EDGE = "#2b4cff"
TRAIL = "#ffd8b0"
YELLOW = "#ffe600"
SKIN = "#f5c89a"
COLOURS = {"John": "#4cd137", "T-800": "#00b8ff", "T-1000": "#ff1f1f"}
DARK = {"John": "#2a7a1e", "T-800": "#005f8a", "T-1000": "#8a0000"}
FONT = ("Consolas", 9)


class App:
    def __init__(self, root, seed=1, **settings):
        self.root = root
        self.settings = settings
        self.running = False
        root.title("T2 Arcade - Multi Agent Simulation")
        root.configure(bg=BG)

        self.canvas = tk.Canvas(root, width=30 * CELL, height=30 * CELL, bg=BG, highlightthickness=2,
                                highlightbackground=WALL_EDGE)
        self.canvas.grid(row=0, column=0, rowspan=4, padx=8, pady=8)

        tk.Label(root, text="T2  ARCADE", bg=BG, fg=YELLOW, font=("Consolas", 20, "bold")).grid(row=0, column=1, sticky="w", padx=6)

        bar = tk.Frame(root, bg=BG)
        bar.grid(row=1, column=1, sticky="w", padx=6)
        tk.Label(bar, text="SEED", bg=BG, fg="white", font=FONT).pack(side="left")
        self.seed_var = tk.StringVar(value=str(seed))
        tk.Entry(bar, textvariable=self.seed_var, width=6, bg="#111", fg=YELLOW, insertbackground=YELLOW,
                 font=FONT, relief="flat").pack(side="left", padx=4)
        self.start_btn = self.button(bar, "START", self.toggle)
        self.button(bar, "STEP", self.one_step)
        self.button(bar, "RESET", self.reset)
        self.button(bar, "SAVE LOG", self.save)

        self.delay = tk.Scale(root, from_=20, to=600, orient="horizontal", label="SPEED DELAY (ms)", length=300,
                              bg=BG, fg="white", troughcolor="#111", highlightthickness=0, font=FONT,
                              activebackground=YELLOW)
        self.delay.set(150)
        self.delay.grid(row=2, column=1, sticky="w", padx=6)

        self.info = tk.Text(root, width=62, height=34, font=FONT, bg=BG, fg="#e0e0e0", relief="flat",
                            highlightthickness=1, highlightbackground=WALL_EDGE)
        self.info.grid(row=3, column=1, sticky="n", padx=6, pady=(0, 8))
        self.info.tag_config("title", foreground=YELLOW, font=("Consolas", 10, "bold"))
        for name, colour in COLOURS.items():
            self.info.tag_config(name, foreground=colour)
        self.info.tag_config("dim", foreground="#8a8a8a")
        self.reset()

    def button(self, parent, text, command):
        b = tk.Button(parent, text=text, command=command, bg="#111", fg=YELLOW, activebackground=YELLOW,
                      activeforeground=BG, font=("Consolas", 9, "bold"), relief="flat", padx=8)
        b.pack(side="left", padx=2)
        return b

    def reset(self):
        self.running = False
        self.start_btn.config(text="START")
        try:
            seed = int(self.seed_var.get())
        except ValueError:
            seed = 1
        self.sim = Simulation(seed, **self.settings)
        self.trail = {self.sim.john.pos}
        self.last_pos = {a.name: a.pos for a in self.sim.agents}
        self.facing = {a.name: 1 for a in self.sim.agents}
        self.canvas.config(width=self.sim.grid.w * CELL, height=self.sim.grid.h * CELL)
        self.draw()

    def toggle(self):
        self.running = not self.running
        self.start_btn.config(text="PAUSE" if self.running else "START")
        if self.running:
            self.loop()

    def loop(self):
        if not self.running:
            return
        self.one_step()
        if self.sim.done:
            self.running = False
            self.start_btn.config(text="START")
            return
        self.root.after(self.delay.get(), self.loop)

    def one_step(self):
        self.sim.step()
        for a in self.sim.agents:
            dx = a.pos[0] - self.last_pos[a.name][0]
            if dx != 0:
                self.facing[a.name] = 1 if dx > 0 else -1
            self.last_pos[a.name] = a.pos
        self.trail.add(self.sim.john.pos)
        self.draw()

    def save(self):
        name = "log_seed%d.csv" % self.sim.seed
        self.sim.save_log(name)
        self.info.insert("end", "\nsaved " + name, "title")

    def draw(self):
        c = self.canvas
        c.delete("all")
        g = self.sim.grid
        for y in range(g.h):
            for x in range(g.w):
                self.draw_cell(x, y, g.cells[y][x])
        for agent in [self.sim.t1000, self.sim.t800]:
            if agent.alive:
                for (x, y) in agent.path[:12]:
                    cx, cy = self.centre(x, y)
                    c.create_rectangle(cx - 1, cy - 1, cx + 2, cy + 2, fill=COLOURS[agent.name], outline="")
        guess = self.sim.t1000.last_seen.get("John")
        if guess and self.sim.t1000.alive:
            cx, cy = self.centre(*guess[0])
            c.create_text(cx, cy, text="?", fill=COLOURS["T-1000"], font=("Consolas", 12, "bold"))
        for a in self.sim.agents:
            self.draw_person(a)
        if self.sim.done:
            text = {"john_escaped": "JOHN ESCAPED!", "john_killed": "GAME OVER", "t1000_destroyed": "T-1000 DESTROYED",
                    "timeout": "TIME UP"}[self.sim.outcome]
            w, h = g.w * CELL, g.h * CELL
            c.create_rectangle(w / 2 - 150, h / 2 - 24, w / 2 + 150, h / 2 + 24, fill=BG, outline=YELLOW, width=2)
            c.create_text(w / 2, h / 2, text=text, fill=YELLOW, font=("Consolas", 18, "bold"))
        self.show_info()

    def centre(self, x, y):
        return x * CELL + CELL / 2, y * CELL + CELL / 2

    def draw_cell(self, x, y, kind):
        c = self.canvas
        g = self.sim.grid
        x0, y0, x1, y1 = x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL
        cx, cy = self.centre(x, y)
        if kind == WALL:
            c.create_rectangle(x0, y0, x1, y1, fill=WALL_FILL, outline="")
            edges = [((x, y - 1), (x0, y0, x1, y0)), ((x, y + 1), (x0, y1, x1, y1)),
                     ((x - 1, y), (x0, y0, x0, y1)), ((x + 1, y), (x1, y0, x1, y1))]
            for n, line in edges:
                if g.in_bounds(n) and g.cell(n) != WALL:
                    c.create_line(*line, fill=WALL_EDGE, width=3)
        elif kind == SAFE:
            c.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill="#003b12", outline="#39ff6a")
        elif kind == STATION:
            c.create_rectangle(cx - 5, cy - 7, cx + 5, cy + 7, fill="#222", outline=YELLOW)
            c.create_polygon(cx + 1, cy - 5, cx - 3, cy + 1, cx, cy + 1, cx - 1, cy + 5, cx + 3, cy - 1, cx, cy - 1,
                             fill=YELLOW, outline="")
        elif kind == FIRE:
            c.create_polygon(cx, cy - 8, cx + 6, cy + 6, cx, cy + 3, cx - 6, cy + 6, fill="#ff7a00", outline="#ffcc00")
        elif kind == RUBBLE:
            for dx, dy in [(-5, -4), (4, -2), (-2, 5)]:
                c.create_rectangle(cx + dx - 2, cy + dy - 2, cx + dx + 2, cy + dy + 2, fill="#5a4a3a", outline="")
        elif (x, y) not in self.trail:
            c.create_oval(cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5, fill=TRAIL, outline="")

    def draw_person(self, agent):
        c = self.canvas
        cx, cy = self.centre(*agent.pos)
        if not agent.alive:
            c.create_rectangle(cx - 8, cy + 2, cx + 6, cy + 7, fill="#555", outline="")
            c.create_oval(cx + 5, cy + 1, cx + 10, cy + 7, fill="#777", outline="")
            c.create_text(cx, cy - 5, text="X", fill=COLOURS[agent.name], font=("Consolas", 10, "bold"))
            return
        colour = COLOURS[agent.name]
        dark = DARK[agent.name]
        if agent.name == "T-1000" and agent.state == "RETREAT":
            colour = "#ff9a9a"
        f = self.facing[agent.name]
        stride = 3 if self.sim.step_no % 2 == 0 else 1
        c.create_line(cx - 2, cy + 3, cx - stride, cy + 10, fill=dark, width=3)
        c.create_line(cx + 2, cy + 3, cx + stride, cy + 10, fill=dark, width=3)
        c.create_rectangle(cx - 4, cy - 4, cx + 4, cy + 4, fill=colour, outline=dark)
        c.create_line(cx - 4, cy - 3, cx - 7, cy + 3, fill=colour, width=2)
        c.create_line(cx + 4, cy - 3, cx + 7, cy + 3, fill=colour, width=2)
        c.create_oval(cx - 4, cy - 11, cx + 4, cy - 3, fill=SKIN, outline="")
        c.create_oval(cx + 2 * f - 1, cy - 9, cx + 2 * f + 1, cy - 7, fill="black", outline="")
        if agent.name == "John":
            c.create_arc(cx - 5, cy - 13, cx + 5, cy - 5, start=0, extent=180, fill=dark, outline="")
            c.create_line(cx, cy - 9, cx + 6 * f, cy - 9, fill=dark, width=2)
        else:
            c.create_arc(cx - 5, cy - 13, cx + 5, cy - 3, start=0, extent=180, fill=dark, outline="black")
            c.create_rectangle(cx + 2 * f - 1, cy - 9, cx + 4 * f + 1, cy - 7, fill="red" if agent.name == "T-800" else "#ddd", outline="")
            c.create_line(cx + 3 * f, cy, cx + 11 * f, cy, fill="#999", width=3)
            c.create_line(cx + 3 * f, cy, cx + 3 * f, cy + 3, fill="#999", width=2)
        if agent.hp < agent.max_hp:
            w = 16 * agent.hp / agent.max_hp
            c.create_rectangle(cx - 8, cy - 15, cx + 8, cy - 13, fill="#333", outline="")
            c.create_rectangle(cx - 8, cy - 15, cx - 8 + w, cy - 13, fill=colour, outline="")

    def show_info(self):
        s = self.sim
        t = self.info
        t.delete("1.0", "end")
        t.insert("end", "STEP %d   SEED %d   %s\n\n" % (s.step_no, s.seed, (s.outcome or "running").upper()), "title")
        labels = {"John": "stamina", "T-800": "energy", "T-1000": "strategy"}
        for a in s.agents:
            t.insert("end", "%-7s hp=%-4d %s=%-7s state=%s\n" % (a.name, a.hp, labels[a.name], a.resource(), a.state), a.name)
            t.insert("end", "        sees: %s\n" % (", ".join(a.seen) or "-"))
            t.insert("end", "        %s\n" % a.decision[:52], "dim")
        t.insert("end", "\nT-800 threat level: %.2f\n" % s.t800.threat_level)
        t.insert("end", "Encounters: %d  Blocks: %d  Switches: %d\n" % (s.m["encounters"], s.m["blocks"], s.m["switches"]))
        t.insert("end", "Cells John has walked: %d\n\n" % len(self.trail))
        t.insert("end", "EVENTS\n", "title")
        for step, text in s.events[-9:]:
            t.insert("end", "  %3d %s\n" % (step, text))
        t.insert("end", "\nKEY\n", "title")
        t.insert("end", "green = John   ", "John")
        t.insert("end", "blue soldier = T-800   ", "T-800")
        t.insert("end", "red soldier = T-1000\n", "T-1000")
        t.insert("end", "pale red = T-1000 retreating  ? = T-1000 guess  bars = hp\n", "dim")
        t.insert("end", "blue walls = buildings  brown = rubble  flame = fire\n", "dim")
        t.insert("end", "battery = charger  green squares = safe zone\n", "dim")
