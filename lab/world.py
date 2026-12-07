"""A small deterministic airline world, built per scenario."""
import copy

DATES = ["2026-12-15", "2026-12-16", "2026-12-17"]
TIMES = ["06:30", "09:30", "12:30", "15:30", "18:30", "21:00"]
ROUTES = [("DFW", "ORD"), ("ORD", "DFW"), ("DFW", "DEN"), ("DEN", "SEA"), ("ATL", "BOS"), ("BOS", "MIA"),
          ("LAX", "SEA"), ("SEA", "LAX"), ("MIA", "ATL"), ("DEN", "DFW")]
CITY = {"DFW": "Dallas/Fort Worth", "ORD": "Chicago", "DEN": "Denver", "SEA": "Seattle", "ATL": "Atlanta",
        "BOS": "Boston", "MIA": "Miami", "LAX": "Los Angeles"}
CONTROLLABLE = {"mechanical", "crew", "IT"}
UNCONTROLLABLE = {"weather", "air traffic control"}
MEAL_PER_PASSENGER = 15
HOTEL_PER_NIGHT = 140
CREDIT_AMOUNT = 100
CONTACT_LEAD_MINUTES = 90  # the customer gets in touch 90 minutes before the original departure


def flight_number(route_index, time_index):
    return f"SK{100 + route_index * 10 + time_index}"


def key(number, date):
    return f"{number}|{date}"


def minutes(date, time):
    d = DATES.index(date) if date in DATES else 99
    h, m = time.split(":")
    return d * 1440 + int(h) * 60 + int(m)


def build(spec):
    """spec: route_index, orig_date, orig_time_index, status, delay_minutes, cause, full (list of (date, time_index, cabin)),
    customer fields, reservation fields."""
    o, d = ROUTES[spec["route_index"]]
    flights = {}
    for date in DATES:
        for ti, t in enumerate(TIMES):
            n = flight_number(spec["route_index"], ti)
            flights[key(n, date)] = {"flight_number": n, "date": date, "origin": o, "destination": d,
                                     "scheduled_departure": t, "status": "on_time", "delay_minutes": 0, "cause": None,
                                     "seats": {"economy": 9, "business": 4}}
    for date, ti, cabin in spec.get("full", []):
        flights[key(flight_number(spec["route_index"], ti), date)]["seats"][cabin] = 0
    orig = flights[key(flight_number(spec["route_index"], spec["orig_time_index"]), spec["orig_date"])]
    orig.update(status=spec["status"], delay_minutes=spec["delay_minutes"], cause=spec["cause"])
    now = minutes(orig["date"], orig["scheduled_departure"]) - CONTACT_LEAD_MINUTES
    for f in flights.values():
        if f is not orig and minutes(f["date"], f["scheduled_departure"]) <= now:
            f["status"] = "departed"
    c, r = spec["customer"], spec["reservation"]
    return {
        "customers": {c["customer_id"]: dict(c)},
        "reservations": {r["reservation_id"]: {**r, "flight_number": orig["flight_number"], "date": orig["date"],
                                                "origin": o, "destination": d, "status": "booked",
                                                "original_flight": key(orig["flight_number"], orig["date"])}},
        "flights": flights,
        "meal_vouchers": [], "hotel_vouchers": [], "travel_credits": [], "transfers": [],
    }


def fresh(world):
    return copy.deepcopy(world)
