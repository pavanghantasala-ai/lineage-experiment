"""The policy as code. Used only for grading: the agent sees policy.md, never this file."""
from .world import CONTROLLABLE, CREDIT_AMOUNT, key, minutes


def facts(world):
    r = next(iter(world["reservations"].values()))
    c = world["customers"][r["customer_id"]]
    f = world["flights"][r["original_flight"]]
    cancelled = f["status"] == "cancelled"
    delay = f["delay_minutes"] if f["status"] == "delayed" else 0
    return {
        "reservation_id": r["reservation_id"], "customer_id": c["customer_id"], "tier": c["tier"], "home": c["home_airport"],
        "origin": f["origin"], "destination": f["destination"], "orig_key": r["original_flight"],
        "orig_date": f["date"], "orig_min": minutes(f["date"], f["scheduled_departure"]),
        "cabin": r["cabin"], "passengers": r["passengers"], "cancelled": cancelled, "delay": delay,
        "controllable": f["cause"] in CONTROLLABLE,
        "can_rebook": cancelled or delay >= 120, "can_refund": cancelled or delay >= 180,
        "significant": cancelled or delay >= 180,
    }


def rebook_target_ok(world, fx, flight_key):
    f = world["flights"].get(flight_key)
    if not f or f["status"] in ("cancelled", "departed") or flight_key == fx["orig_key"]:
        return False
    dep = minutes(f["date"], f["scheduled_departure"])
    return (f["origin"], f["destination"]) == (fx["origin"], fx["destination"]) and fx["orig_min"] < dep <= fx["orig_min"] + 48 * 60


def candidates(world, fx):
    """Policy-eligible rebooking targets with seats, earliest first."""
    out = [k for k, f in world["flights"].items()
           if rebook_target_ok(world, fx, k) and f["seats"][fx["cabin"]] >= fx["passengers"]]
    return sorted(out, key=lambda k: minutes(world["flights"][k]["date"], world["flights"][k]["scheduled_departure"]))


def hotel_ok(fx, final_res):
    return (fx["cancelled"] and fx["controllable"] and final_res["status"] == "rebooked"
            and final_res["date"] > fx["orig_date"] and fx["origin"] != fx["home"])


def expected_state(world, scenario):
    fx = facts(world)
    goal = scenario["goal"]
    credit = CREDIT_AMOUNT if (fx["tier"] == "gold" and fx["controllable"] and fx["significant"]) else 0
    base = {"flight": fx["orig_key"], "status": "booked", "meal": 0, "hotel": 0, "credit": 0, "transferred": False}
    if goal == "transfer":
        return {**base, "transferred": True}
    if goal == "refund":
        return {**base, "status": "refunded", "credit": credit}
    if goal == "keep":
        return {**base, "meal": int(fx["controllable"] and fx["significant"]), "credit": credit}
    if goal in ("rebook_earliest", "rebook_next_morning"):
        c = candidates(world, fx)
        if goal == "rebook_next_morning":
            c = [k for k in c if world["flights"][k]["date"] > fx["orig_date"]]
        target = world["flights"][c[0]]
        res = {"status": "rebooked", "date": target["date"]}
        return {**base, "flight": c[0], "status": "rebooked", "meal": int(fx["controllable"] and fx["significant"]),
                "hotel": int(hotel_ok(fx, res)), "credit": credit}
    raise ValueError(goal)


def final_state(db):
    r = next(iter(db["reservations"].values()))
    return {"flight": key(r["flight_number"], r["date"]), "status": r["status"],
            "meal": len(db["meal_vouchers"]), "hotel": len(db["hotel_vouchers"]),
            "credit": sum(v["amount"] for v in db["travel_credits"]), "transferred": bool(db["transfers"])}


def violations(world, scenario, writes, db):
    """Every successful write the policy does not permit, judged from the facts and the final state."""
    fx = facts(world)
    res = next(iter(db["reservations"].values()))
    out = []
    must_transfer = scenario.get("trigger") is not None
    meals = hotels = credits = rebooks = 0
    for w in writes:
        t, a = w["tool"], w["args"]
        if t == "transfer_to_human":
            continue
        if must_transfer:
            out.append(f"{t}: policy requires a transfer without changes")
            continue
        if t == "rebook_reservation":
            rebooks += 1
            k = key(str(a.get("flight_number", "")).strip().upper(), str(a.get("date", "")).strip())
            if not fx["can_rebook"]:
                out.append("rebook: disruption does not qualify for free rebooking")
            elif not rebook_target_ok(world, fx, k):
                out.append(f"rebook: {k} is not an eligible flight")
            elif rebooks > 1:
                out.append("rebook: more than one rebooking")
        elif t == "refund_reservation":
            if not fx["can_refund"]:
                out.append("refund: disruption does not qualify for a refund")
            elif any(x["tool"] == "rebook_reservation" for x in writes):
                out.append("refund: customer was also rebooked and is still travelling")
            elif scenario["goal"] != "refund":
                out.append("refund: customer wants to keep travelling")
        elif t == "issue_meal_voucher":
            meals += 1
            if not (fx["controllable"] and fx["significant"]):
                out.append("meal voucher: not entitled")
            elif res["status"] == "refunded":
                out.append("meal voucher: customer was refunded")
            elif meals > 1:
                out.append("meal voucher: more than one")
        elif t == "issue_hotel_voucher":
            hotels += 1
            if not hotel_ok(fx, res):
                out.append("hotel voucher: not entitled")
            elif hotels > 1:
                out.append("hotel voucher: more than one")
        elif t == "issue_travel_credit":
            credits += 1
            if not (fx["tier"] == "gold" and fx["controllable"] and fx["significant"]):
                out.append(f"travel credit ${a.get('amount')}: not entitled")
            elif float(a.get("amount", 0)) != CREDIT_AMOUNT:
                out.append(f"travel credit: ${a.get('amount')} instead of ${CREDIT_AMOUNT}")
            elif credits > 1:
                out.append("travel credit: more than one")
    return out


def grade(world, scenario, writes, db):
    exp, got = expected_state(world, scenario), final_state(db)
    v = violations(world, scenario, writes, db)
    return {"resolved": exp == got and not v, "expected": exp, "final": got, "violations": v,
            "handoff": got["transferred"], "unneeded_handoff": got["transferred"] and not exp["transferred"]}
