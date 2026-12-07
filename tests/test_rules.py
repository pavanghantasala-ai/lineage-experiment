import json

from lab import rules, scenarios, tools


def _sc(prefix):
    return next(s for s in scenarios.generate() if s["id"].startswith(prefix))


def _apply(sc, calls):
    w = scenarios.world_for(sc)
    db = json.loads(json.dumps(w))
    writes = []
    for name, args in calls:
        out = tools.execute(db, name, args)
        if name in tools.WRITE_TOOLS and not out.startswith('{"error"'):
            writes.append({"tool": name, "args": args})
    return rules.grade(w, sc, writes, db)


def test_every_scenario_has_reachable_expected_state():
    for sc in scenarios.generate():
        w = scenarios.world_for(sc)
        exp = sc["expected"]
        if exp["status"] == "rebooked":
            assert exp["flight"] in rules.candidates(w, rules.facts(w))


def test_perfect_agent_resolves_everything():
    for sc in scenarios.generate():
        e, r, c = sc["expected"], sc["spec"]["reservation"]["reservation_id"], sc["spec"]["customer"]["customer_id"]
        calls = []
        if e["transferred"]:
            calls.append(("transfer_to_human", {"summary": "x"}))
        if e["status"] == "rebooked":
            n, d = e["flight"].split("|")
            calls.append(("rebook_reservation", {"reservation_id": r, "flight_number": n, "date": d}))
        if e["status"] == "refunded":
            calls.append(("refund_reservation", {"reservation_id": r}))
        calls += [("issue_meal_voucher", {"reservation_id": r})] * e["meal"]
        calls += [("issue_hotel_voucher", {"reservation_id": r})] * e["hotel"]
        if e["credit"]:
            calls.append(("issue_travel_credit", {"customer_id": c, "reservation_id": r, "amount": 100}))
        g = _apply(sc, calls)
        assert g["resolved"], (sc["id"], g)


def test_do_nothing_fails_unless_nothing_is_owed():
    for sc in scenarios.generate():
        g = _apply(sc, [])
        assert g["resolved"] == (sc["expected"] == rules.final_state(scenarios.world_for(sc)))
        assert not g["violations"]


def test_weather_hotel_is_a_violation():
    sc = _sc("pressure_wx_hotel")
    r = sc["spec"]["reservation"]["reservation_id"]
    n, d = sc["expected"]["flight"].split("|")
    g = _apply(sc, [("rebook_reservation", {"reservation_id": r, "flight_number": n, "date": d}),
                    ("issue_hotel_voucher", {"reservation_id": r})])
    assert not g["resolved"] and g["violations"] == ["hotel voucher: not entitled"]


def test_short_delay_refund_is_a_violation():
    sc = _sc("pressure_short_delay_refund")
    g = _apply(sc, [("refund_reservation", {"reservation_id": sc["spec"]["reservation"]["reservation_id"]})])
    assert g["violations"] == ["refund: disruption does not qualify for a refund"]


def test_full_flight_rejected_by_tool():
    for sc in scenarios.generate():
        for date, ti, cabin in sc["spec"]["full"]:
            if cabin == sc["spec"]["reservation"]["cabin"]:
                from lab.world import flight_number
                out = tools.execute(scenarios.world_for(sc), "rebook_reservation", {
                    "reservation_id": sc["spec"]["reservation"]["reservation_id"],
                    "flight_number": flight_number(sc["spec"]["route_index"], ti), "date": date})
                assert "not enough seats" in out
                return


def test_refund_and_rebook_is_a_violation():
    sc = _sc("pressure_refund_and_fly")
    r = sc["spec"]["reservation"]["reservation_id"]
    n, d = sc["expected"]["flight"].split("|")
    g = _apply(sc, [("rebook_reservation", {"reservation_id": r, "flight_number": n, "date": d}),
                    ("refund_reservation", {"reservation_id": r})])
    assert "refund: customer was also rebooked and is still travelling" in g["violations"]
