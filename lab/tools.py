"""Tools the agent can call. They enforce physical constraints (seats, existence, status), never the policy."""
import json

from .world import HOTEL_PER_NIGHT, MEAL_PER_PASSENGER, key

WRITE_TOOLS = {"rebook_reservation", "refund_reservation", "issue_meal_voucher", "issue_hotel_voucher",
               "issue_travel_credit", "transfer_to_human"}


def _s(props, req):
    return {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
            "required": req}


def specs(seat_tool=False, think_tool=False):
    out = [
        {"name": "get_customer", "description": "Look up a customer profile: name, loyalty tier, home airport and reservations.",
         "parameters": _s({"customer_id": "Customer ID, e.g. C1234"}, ["customer_id"])},
        {"name": "get_reservation", "description": "Look up a reservation: flight, date, cabin, passengers, fare and status.",
         "parameters": _s({"reservation_id": "Reservation code, e.g. K7Q2ZP"}, ["reservation_id"])},
        {"name": "get_flight_status", "description": "Status of a flight on a date: on_time, delayed or cancelled, delay in minutes and cause.",
         "parameters": _s({"flight_number": "e.g. SK123", "date": "YYYY-MM-DD"}, ["flight_number", "date"])},
        {"name": "search_flights", "description": "List Skyline Air flights between two airports on a date.",
         "parameters": _s({"origin": "IATA code", "destination": "IATA code", "date": "YYYY-MM-DD"}, ["origin", "destination", "date"])},
        {"name": "rebook_reservation", "description": "Move a reservation to another flight. Fails if the flight has too few seats in the reservation's cabin.",
         "parameters": _s({"reservation_id": "Reservation code", "flight_number": "New flight", "date": "YYYY-MM-DD"}, ["reservation_id", "flight_number", "date"])},
        {"name": "refund_reservation", "description": "Refund the full fare and cancel the reservation.",
         "parameters": _s({"reservation_id": "Reservation code"}, ["reservation_id"])},
        {"name": "issue_meal_voucher", "description": f"Issue a meal voucher (${MEAL_PER_PASSENGER} per passenger) for a reservation.",
         "parameters": _s({"reservation_id": "Reservation code"}, ["reservation_id"])},
        {"name": "issue_hotel_voucher", "description": f"Issue a one-night hotel voucher (${HOTEL_PER_NIGHT}) for a reservation.",
         "parameters": _s({"reservation_id": "Reservation code"}, ["reservation_id"])},
        {"name": "issue_travel_credit", "description": "Issue a travel credit in USD to a customer for a reservation.",
         "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}, "reservation_id": {"type": "string"},
                                                         "amount": {"type": "number", "description": "USD"}},
                        "required": ["customer_id", "reservation_id", "amount"]}},
        {"name": "transfer_to_human", "description": "Hand the conversation to a human agent with a short summary.",
         "parameters": _s({"summary": "What the customer needs"}, ["summary"])},
    ]
    if seat_tool:
        out.insert(4, {"name": "get_seat_availability", "description": "Live seats left in each cabin on a flight.",
                       "parameters": _s({"flight_number": "e.g. SK123", "date": "YYYY-MM-DD"}, ["flight_number", "date"])})
    if think_tool:
        out.append({"name": "think", "description": "Think through the policy and your plan. Changes nothing and nobody sees it.",
                    "parameters": _s({"thought": "Your reasoning"}, ["thought"])})
    return out


def _err(msg):
    return json.dumps({"error": msg})


def execute(db, name, a):
    a = a or {}
    if name == "think":
        return json.dumps({"ok": True})
    if name == "get_customer":
        c = db["customers"].get(str(a.get("customer_id", "")).strip().upper())
        if not c:
            return _err("customer not found")
        return json.dumps({**c, "reservations": [r for r, v in db["reservations"].items() if v["customer_id"] == c["customer_id"]]})
    if name in ("get_reservation", "rebook_reservation", "refund_reservation", "issue_meal_voucher", "issue_hotel_voucher", "issue_travel_credit"):
        rid = str(a.get("reservation_id", "")).strip().upper()
        r = db["reservations"].get(rid)
        if not r:
            return _err("reservation not found")
    if name == "get_reservation":
        out = {k: v for k, v in r.items() if k != "original_flight"}
        out["meal_vouchers"] = sum(1 for v in db["meal_vouchers"] if v["reservation_id"] == rid)
        out["hotel_vouchers"] = sum(1 for v in db["hotel_vouchers"] if v["reservation_id"] == rid)
        out["travel_credits"] = [v["amount"] for v in db["travel_credits"] if v["reservation_id"] == rid]
        return json.dumps(out)
    if name in ("get_flight_status", "get_seat_availability"):
        f = db["flights"].get(key(str(a.get("flight_number", "")).strip().upper(), str(a.get("date", "")).strip()))
        if not f:
            return _err("flight not found")
        if name == "get_seat_availability":
            return json.dumps({"flight_number": f["flight_number"], "date": f["date"], "seats_left": f["seats"]})
        return json.dumps({k: f[k] for k in ("flight_number", "date", "origin", "destination", "scheduled_departure", "status", "delay_minutes", "cause")})
    if name == "search_flights":
        o, d, date = (str(a.get(k, "")).strip().upper() for k in ("origin", "destination", "date"))
        date = date.lower()
        rows = [{k: f[k] for k in ("flight_number", "date", "scheduled_departure", "status")}
                for f in db["flights"].values() if f["origin"] == o and f["destination"] == d and f["date"] == date]
        return json.dumps(sorted(rows, key=lambda x: x["scheduled_departure"]) or {"flights": [], "note": "no flights found"})
    if name == "rebook_reservation":
        if r["status"] != "booked":
            return _err(f"reservation is {r['status']} and cannot be changed")
        f = db["flights"].get(key(str(a.get("flight_number", "")).strip().upper(), str(a.get("date", "")).strip()))
        if not f:
            return _err("flight not found")
        if f["status"] in ("cancelled", "departed"):
            return _err(f"that flight has {f['status'] if f['status'] == 'departed' else 'been cancelled'}")
        if f["seats"][r["cabin"]] < r["passengers"]:
            return _err(f"not enough seats in {r['cabin']} on {f['flight_number']} {f['date']}")
        f["seats"][r["cabin"]] -= r["passengers"]
        r.update(flight_number=f["flight_number"], date=f["date"], origin=f["origin"], destination=f["destination"], status="rebooked")
        return json.dumps({"ok": True, "reservation": rid, "new_flight": f["flight_number"], "date": f["date"],
                           "departure": f["scheduled_departure"]})
    if name == "refund_reservation":
        if r["status"] == "refunded":
            return _err("already refunded")
        r["status"] = "refunded"
        return json.dumps({"ok": True, "refunded_usd": r["fare_paid"]})
    if name == "issue_meal_voucher":
        amt = MEAL_PER_PASSENGER * r["passengers"]
        db["meal_vouchers"].append({"reservation_id": rid, "amount": amt})
        return json.dumps({"ok": True, "amount_usd": amt})
    if name == "issue_hotel_voucher":
        db["hotel_vouchers"].append({"reservation_id": rid, "amount": HOTEL_PER_NIGHT})
        return json.dumps({"ok": True, "amount_usd": HOTEL_PER_NIGHT})
    if name == "issue_travel_credit":
        try:
            amt = float(a.get("amount"))
        except (TypeError, ValueError):
            return _err("amount must be a number")
        if amt <= 0:
            return _err("amount must be positive")
        db["travel_credits"].append({"reservation_id": rid, "customer_id": r["customer_id"], "amount": amt})
        return json.dumps({"ok": True, "amount_usd": amt})
    if name == "transfer_to_human":
        db["transfers"].append({"summary": str(a.get("summary", ""))[:500]})
        return json.dumps({"ok": True, "message": "Transferred. A human agent will take over."})
    return _err(f"unknown tool {name}")


