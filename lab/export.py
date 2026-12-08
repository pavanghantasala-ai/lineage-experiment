"""Bundle the three acts' results and the held-out transcripts into one self-contained page: docs/index.html."""
import json

from . import experiment, scenarios, store

TEMPLATE = store.ROOT / "lab" / "site_template.html"
OUT = store.ROOT / "docs" / "index.html"


def _load(name):
    p = experiment.RESULTS / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _compact(e):
    msgs = []
    for m in e["messages"]:
        if m["role"] == "system":
            continue
        x = {"r": m["role"], "c": m.get("content") or ""}
        if m.get("tool_calls"):
            x["t"] = [{"n": c["name"], "a": c["arguments"]} for c in m["tool_calls"]]
        msgs.append(x)
    return {"s": e["scenario"], "run": e["run"], "ok": e["resolved"], "v": e["violations"], "exp": e["expected"],
            "fin": e["final"], "csat": e["csat"], "cost": e["agent_cost_usd"], "m": msgs}


def main():
    scs = {s["id"]: s for s in scenarios.generate()}
    act3 = _load("act3_heldout")
    transcripts = {}
    if act3:
        held = [s for s in scs.values() if s["split"] == "heldout"]
        for row in act3["rows"]:
            transcripts[row["arm"]] = [_compact(e) for e in store.load(row["arm_id"], held, act3["runs"])]
    data = {
        "act1": _load("act1_drift"), "act2": _load("act2_lineage"), "act3": act3, "transcripts": transcripts,
        "scenarios": {k: {"template": v["template"], "split": v["split"], "instruction": v["instruction"]} for k, v in scs.items()},
        "menu": [{"name": n, "description": d} for n, d, _ in experiment.MENU],
    }
    html = TEMPLATE.read_text().replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(html)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
