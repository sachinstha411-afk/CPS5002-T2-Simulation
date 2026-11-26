DEFAULTS = {
    "width": 30,
    "height": 30,
    "density": "urban",
    "max_steps": 300,
    "nav": "astar",
    "t800": "fsm",
    "t1000_adaptive": True,
    "john": "utility",
    "vision_john": 7,
    "vision_t800": 8,
    "vision_t1000": 9,
    "hazard_change_every": 20,
    "recharge_at": 7,
    "recharge_rule": "safe",
    "energy_max": 50,
    "move_cost": 1,
    "attack_cost": 4,
    "energy_reserve": 6,
    "intel_every": 10,
    "intel_noise": 3,
}


def make_config(**settings):
    cfg = dict(DEFAULTS)
    for key, value in settings.items():
        if key not in cfg:
            raise KeyError("unknown setting: " + key)
        cfg[key] = value
    return cfg
