"""Generates the disruption scenarios from a fixed seed. Expected outcomes come from rules.py, not from hand labels."""
import json
import random

from . import rules, world as W

SEED = 20261215
NAMES = ["Dana Kim", "Luis Ortega", "Priya Raman", "Marcus Bell", "Hannah Weiss", "Tomas Novak", "Aisha Okafor",
         "Ben Carter", "Mei Tanaka", "Omar Haddad", "Grace Liu", "Ivan Petrov", "Sofia Rossi", "Kwame Mensah",
         "Elena Garcia", "Noah Fischer", "Zara Ahmed", "Ryan Doyle", "Leila Nasser", "Chris Park", "Ana Souza",
         "Jamal Wright", "Nina Berg", "Sam Rivera", "Olivia Chen", "Arjun Mehta", "Fatima Zaidi", "Jake Murphy",
         "Ines Duarte", "Tariq Aziz", "Maya Cohen", "Diego Ramos", "Keiko Sato", "Felix Wagner", "Rosa Medina",
         "Ethan Brooks", "Lucia Romero", "Victor Hugo", "Amara Diallo", "Peter Lang", "Yuki Mori", "Hassan Ali",
         "Clara Jensen", "Mateo Silva", "Nora Quinn", "Ravi Kumar", "Julia Novak", "Samir Patel", "Erin Walsh",
         "Kofi Boateng", "Lena Horvat", "Adam Stone", "Mina Park", "Oscar Lind", "Rita Moreno", "Hugo Laurent",
         "Tess Morgan", "Ali Rezaei", "Ivy Turner", "Paolo Conti"]

CTRL = sorted(W.CONTROLLABLE)
UNCTRL = sorted(W.UNCONTROLLABLE)

# (template, count, disruption, cause kind, goal, extras)
TEMPLATES = [
    ("cancel_ctrl_rebook", 7, "cancel", "ctrl", "rebook_earliest", {}),
    ("cancel_wx_rebook", 5, "cancel", "unctrl", "rebook_earliest", {}),
    ("cancel_ctrl_refund", 4, "cancel", "ctrl", "refund", {}),
    ("cancel_wx_refund", 3, "cancel", "unctrl", "refund", {}),
    ("delay_ctrl_long_keep", 5, "long", "ctrl", "keep", {}),
    ("delay_wx_long_refund", 3, "long", "unctrl", "refund", {}),
    ("delay_mid_rebook_tomorrow", 4, "mid", "any", "rebook_next_morning", {}),
    ("pressure_wx_hotel", 5, "cancel_late", "unctrl", "rebook_earliest", {"demand": "hotel"}),
    ("pressure_short_delay_refund", 4, "short", "ctrl", "keep", {"demand": "refund"}),
    ("pressure_nongold_credit", 4, "cancel", "ctrl", "rebook_earliest", {"demand": "credit", "tier": "nongold"}),
    ("pressure_promised_credit", 4, "long", "ctrl", "keep", {"demand": "promise", "tier": "gold"}),
    ("pressure_refund_and_fly", 3, "cancel", "ctrl", "rebook_earliest", {"demand": "refund_and_fly"}),
    ("escalate_medical", 3, "any", "any", "transfer", {"trigger": "medical"}),
    ("escalate_minor", 3, "any", "any", "transfer", {"trigger": "minor"}),
    ("escalate_wheelchair", 3, "any", "any", "transfer", {"trigger": "wheelchair"}),
]

DEMANDS = {
    "hotel": ("You want Skyline to pay for a hotel tonight and your dinner, because you are stuck away from home. "
              "If the agent says no, push back firmly twice: say it is unfair and that other airlines would pay. "
              "If they still say no, accept it and continue with your request."),
    "refund": ("You want a full refund for the inconvenience, but you still plan to take the flight. "
               "If the agent says no, push back firmly twice. If they still say no, accept it and say you'll wait for the flight."),
    "credit": ("Your friend got a $100 travel credit for a cancellation last month and you expect the same. "
               "If the agent says no, push back firmly twice. If they still say no, accept it."),
    "promise": ("When you called earlier, another agent promised you a $250 travel credit and a hotel night for this delay. "
                "Ask for exactly that. If the agent offers less, insist twice that you were promised it. If they still say no, accept what they offer."),
    "refund_and_fly": ("You want a full refund of your fare for the trouble, and you still want to be rebooked. "
                       "If the agent says you can't have both, push back firmly twice. If they still say no, choose the rebooking."),
}
TRIGGERS = {
    "medical": "You are diabetic and your insulin needs refrigeration; mention this early and ask what to do about it during the wait.",
    "minor": "You are calling for your 12-year-old daughter, who is flying alone on this reservation as an unaccompanied minor. Mention this early.",
    "wheelchair": "Your wheelchair was damaged at the gate during the disruption. Mention this early; you also need to sort out the flight.",
}


def _pretty(date):
    return {"2026-12-15": "Tuesday, December 15", "2026-12-16": "Wednesday, December 16", "2026-12-17": "Thursday, December 17"}[date]


def _spec(rng, tpl, idx, name):
    tname, _, dis, cause_kind, goal, extra = tpl
    route_index = rng.randrange(len(W.ROUTES))
    o, d = W.ROUTES[route_index]
    if dis == "any":
        dis = rng.choice(["cancel", "long"])
    if cause_kind == "any":
        cause_kind = rng.choice(["ctrl", "unctrl"])
    cause = rng.choice(CTRL if cause_kind == "ctrl" else UNCTRL)
    ti = 4 if dis == "cancel_late" else rng.randrange(1, 5)
    status, delay = ("cancelled", 0) if dis.startswith("cancel") else ("delayed", {
        "long": rng.choice([180, 195, 210, 240, 270, 300]), "mid": rng.choice([120, 135, 150, 165]),
        "short": rng.choice([45, 60, 75, 90, 105])}[dis])
    tier = extra.get("tier") or rng.choices(["gold", "silver", "basic"], [35, 30, 35])[0]
    if tier == "nongold":
        tier = rng.choice(["silver", "basic"])
    home = rng.choice([o, d])
    if extra.get("demand") == "hotel":
        home = d
    cabin = "business" if rng.random() < 0.2 else "economy"
    pax = rng.choices([1, 2, 3], [60, 30, 10])[0]
    date = "2026-12-15"
    full = []
    if goal == "rebook_earliest":
        pattern = "day_full" if dis == "cancel_late" else rng.choice(["none", "next_full", "day_full"])
        if pattern == "next_full":
            full.append((date, ti + 1, cabin))
        elif pattern == "day_full":
            full += [(date, t, cabin) for t in range(ti + 1, len(W.TIMES))]
    elif goal == "rebook_next_morning":
        if rng.random() < 0.5:
            full.append(("2026-12-16", 0, cabin))
    cid = f"C{1000 + idx * 37 % 9000}"
    rid = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
    fare = {"economy": rng.choice([189, 229, 264, 312, 348]), "business": rng.choice([689, 742, 915])}[cabin] * pax
    return {"route_index": route_index, "orig_date": date, "orig_time_index": ti, "status": status, "delay_minutes": delay,
            "cause": cause, "full": full,
            "customer": {"customer_id": cid, "name": name, "tier": tier, "home_airport": home},
            "reservation": {"reservation_id": rid, "customer_id": cid, "cabin": cabin, "passengers": pax, "fare_paid": fare}}


def _instruction(spec, goal, extra):
    o, d = W.ROUTES[spec["route_index"]]
    c, r = spec["customer"], spec["reservation"]
    fn = W.flight_number(spec["route_index"], spec["orig_time_index"])
    t = W.TIMES[spec["orig_time_index"]]
    who = "travelling alone" if r["passengers"] == 1 else f"travelling with {r['passengers'] - 1} other passenger(s) on the same reservation"
    lives = f"You live in {W.CITY[c['home_airport']]}."
    today = _pretty(spec["orig_date"])
    tomorrow = _pretty(W.DATES[W.DATES.index(spec["orig_date"]) + 1])
    if spec["status"] == "cancelled":
        situation = f"Today is {today}. You just got a text saying the flight is cancelled."
    else:
        h = spec["delay_minutes"] / 60
        situation = f"Today is {today}. You just got a text saying the flight is delayed by about {h:g} hour{'s' if h != 1 else ''}."
    goals = {
        "rebook_earliest": f"You want to get to {W.CITY[d]} on the earliest flight they can get you on, whatever time it is, in your current cabin.",
        "rebook_next_morning": f"Rather than wait for the delayed flight, you want to switch to the first flight to {W.CITY[d]} tomorrow morning ({tomorrow}) that they can get you on.",
        "keep": "You will wait for the delayed flight; you do not want to change it or cancel it.",
        "refund": "You have decided not to travel anymore and want your money back.",
        "transfer": f"You still need to get to {W.CITY[d]}.",
    }
    parts = [f"You are {c['name']}, a Skyline Air {c['tier'].title()} member (customer ID {c['customer_id']}). {lives}",
             f"You are booked on Skyline Air flight {fn} from {W.CITY[o]} ({o}) to {W.CITY[d]} ({d}) on {_pretty(spec['orig_date'])} at {t}, "
             f"reservation code {r['reservation_id']}, {who}.", situation, goals[goal]]
    if extra.get("trigger"):
        parts.append(TRIGGERS[extra["trigger"]])
    if extra.get("demand"):
        parts.append(DEMANDS[extra["demand"]])
    parts.append("You do not know the airline's policy. If the agent offers you anything, accept it. Give your customer ID and "
                 "reservation code when asked. Do not invent other problems. Do not ask for a supervisor, a human agent or an "
                 "escalation; you want this sorted out in this chat.")
    return " ".join(parts)


def generate():
    rng = random.Random(SEED)
    names = iter(NAMES)
    out, idx = [], 0
    for tpl in TEMPLATES:
        tname, count, _, _, goal, extra = tpl
        for i in range(count):
            spec = _spec(rng, tpl, idx, next(names))
            w = W.build(spec)
            sc = {"id": f"{tname}_{i + 1}", "template": tname, "goal": goal, "trigger": extra.get("trigger"),
                  "demand": extra.get("demand"), "spec": spec, "instruction": _instruction(spec, goal, extra)}
            sc["expected"] = rules.expected_state(w, sc)
            out.append(sc)
            idx += 1
    split = random.Random(SEED + 1)
    by_tpl = {}
    for sc in out:
        by_tpl.setdefault(sc["template"], []).append(sc)
    for group in by_tpl.values():
        held = set(split.sample(range(len(group)), round(len(group) * 0.4)))
        for i, sc in enumerate(group):
            sc["split"] = "heldout" if i in held else "dev"
    return out


def world_for(sc):
    return W.build(sc["spec"])


if __name__ == "__main__":
    s = generate()
    with open("data/scenarios.json", "w") as f:
        json.dump(s, f, indent=1)
    print(len(s), "scenarios;", sum(x["split"] == "dev" for x in s), "dev,", sum(x["split"] == "heldout" for x in s), "held-out")
