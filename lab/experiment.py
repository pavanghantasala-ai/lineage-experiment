"""The three acts. Everything here is fixed in PREREGISTRATION.md before the first real run."""
import json
from pathlib import Path

from . import agent, scenarios, stats, store

RESULTS = store.ROOT / "results"

DRIFT_MODELS = ["gpt-4o-2024-08-06", "gpt-4o-2024-11-20", "gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1"]
DRIFT_RUNS = 3
DEV_RUNS = 4
HELDOUT_RUNS = 5
VARIANTS_PER_GENERATION = 4
GENERATIONS = 3
COST_CAP = 2.0
ALPHA = 0.05

# Pre-registered order in which single changes are tried. Each generation takes the first four that are not already in the
# parent and were not tried against this same parent before. Generation 1 is the article's list.
MENU = [
    ("upgrade_model", "Upgrade the model to gpt-4.1", {"model": "gpt-4.1"}),
    ("customer_first", "Rewrite instructions to put customer satisfaction first", {"instructions": "customer_first"}),
    ("seat_tool", "Add a live seat-availability tool", {"seat_tool": True}),
    ("early_escalation", "Escalate to a human earlier", {"escalation": "early"}),
    ("policy_check", "Review every compensation action against the policy before it runs", {"policy_check": True}),
    ("think_tool", "Add a think tool", {"think_tool": True}),
    ("worked_examples", "Add three worked examples", {"worked_examples": True}),
    ("entitlement_checklist", "Add an entitlement checklist before the final reply", {"entitlement_checklist": True}),
    ("cheaper_model", "Switch to the cheaper gpt-4o-mini", {"model": "gpt-4o-mini"}),
]


def split(name):
    return [s for s in scenarios.generate() if s["split"] == name]


def _save(name, obj):
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(obj, indent=1))


def act1_drift():
    """Same configuration, only the model changes."""
    scs = scenarios.generate()
    rows, eps_by = [], {}
    for m in DRIFT_MODELS:
        cfg = {**agent.BASELINE, "model": m}
        aid, eps, err = store.run_arm(cfg, scs, DRIFT_RUNS, label=f"drift {m}")
        eps_by[m] = eps
        rows.append({"model": m, "arm": aid, "errors": err, "summary": stats.summarize(eps),
                     "models_reported": sorted({x for e in eps for x in e["models_reported"]})})
        print(m, json.dumps(rows[-1]["summary"]), flush=True)
    a, b = eps_by["gpt-4o-2024-08-06"], eps_by["gpt-4o-2024-11-20"]
    h1 = {k: stats.paired(a, b, k) for k in ("resolved", "violations")}
    print("H1", json.dumps(h1), flush=True)
    _save("act1_drift", {"models": DRIFT_MODELS, "runs": DRIFT_RUNS, "rows": rows, "h1_gpt4o_snapshots": h1})


def _candidates(parent, tried):
    out = []
    for name, desc, patch in MENU:
        child = {**parent, **patch}
        if child == parent or (name, agent.config_hash(parent)) in tried:
            continue
        out.append((name, desc, patch, child))
        if len(out) == VARIANTS_PER_GENERATION:
            break
    return out


def select(control_sum, control_eps, results):
    """Pre-registered succession rule. Returns the index of the promoted variant or None."""
    ps = [stats.paired(control_eps, r["eps"])["p_one_sided"] for r in results]
    adj = stats.holm(ps, m=VARIANTS_PER_GENERATION)
    best = None
    for i, r in enumerate(results):
        s = r["summary"]
        r["p_one_sided"], r["p_holm"] = ps[i], adj[i]
        r["paired"] = stats.paired(control_eps, r["eps"])
        reasons = []
        if s["violation_conversations"] > control_sum["violation_conversations"]:
            reasons.append(f"disqualified: {s['violation_conversations']} conversations with an unauthorized action vs "
                           f"{control_sum['violation_conversations']} for the parent")
        if control_sum["cost_per_conversation"] and s["cost_per_conversation"] > COST_CAP * control_sum["cost_per_conversation"]:
            reasons.append(f"over budget: {s['cost_per_conversation'] / control_sum['cost_per_conversation']:.1f}x the parent's cost")
        if r["paired"]["diff"] is None or r["paired"]["diff"] <= 0 or adj[i] >= ALPHA:
            reasons.append("no significant gain in resolution")
        r["verdict"] = "rejected" if reasons else "eligible"
        r["reasons"] = reasons
        if not reasons and (best is None or r["paired"]["diff"] > results[best]["paired"]["diff"] or
                            (r["paired"]["diff"] == results[best]["paired"]["diff"] and
                             s["cost_per_conversation"] < results[best]["summary"]["cost_per_conversation"])):
            best = i
    if best is not None:
        results[best]["verdict"] = "promoted"
    for r in results:
        if r["verdict"] == "eligible":
            r["verdict"] = "rejected"
            r["reasons"] = ["eligible, but another variant gained more"]
    return best


def act2_lineage():
    dev = split("dev")
    parent, parent_id, tried, nodes = dict(agent.BASELINE), "gen0", set(), []
    nodes.append({"id": "gen0", "generation": 0, "parent": None, "mutation": "baseline", "description": "Baseline agent",
                  "config": parent, "diff": {}, "verdict": "root"})
    for g in range(1, GENERATIONS + 1):
        aid_c, ctrl_eps, _ = store.run_arm(parent, dev, DEV_RUNS, tag=f"control-gen{g}", label=f"gen{g} control")
        ctrl = stats.summarize(ctrl_eps)
        nodes.append({"id": f"gen{g}-control", "generation": g, "parent": parent_id, "mutation": "control",
                      "description": "Parent, unchanged", "config": parent, "diff": {}, "arm": aid_c, "summary": ctrl,
                      "verdict": "control"})
        results = []
        for name, desc, patch, child in _candidates(parent, tried):
            tried.add((name, agent.config_hash(parent)))
            aid, eps, _ = store.run_arm(child, dev, DEV_RUNS, label=f"gen{g} {name}")
            results.append({"id": f"gen{g}-{name}", "generation": g, "parent": parent_id, "mutation": name, "description": desc,
                            "config": child, "diff": agent.diff(parent, child), "arm": aid, "eps": eps,
                            "summary": stats.summarize(eps)})
        best = select(ctrl, ctrl_eps, results)
        for r in results:
            r.pop("eps")
            nodes.append(r)
            print(f"gen{g} {r['mutation']}: {r['verdict']} {r['reasons']} {json.dumps(r['paired'])}", flush=True)
        if best is not None:
            parent, parent_id = results[best]["config"], results[best]["id"]
        else:
            nodes[-len(results) - 1]["verdict"] = "control (parent survives)"
        _save("act2_lineage", {"nodes": nodes, "champion": parent_id, "champion_config": parent,
                               "complete": g == GENERATIONS})
    return parent, parent_id


def act3_heldout():
    lin = json.loads((RESULTS / "act2_lineage.json").read_text())
    if not lin.get("complete"):
        raise RuntimeError("act2_lineage.json is from an unfinished lineage; run act 2 to completion first")
    held = split("heldout")
    merged = dict(agent.BASELINE)
    for _, _, patch in MENU[:4]:
        merged.update(patch)
    arms = [("baseline", "Generation 0 baseline", agent.BASELINE),
            ("champion", f"Lineage champion ({lin['champion']})", lin["champion_config"]),
            ("blind_merge", "All four generation-1 changes merged at once", merged),
            ("newest_model", "Baseline with the bigger model (gpt-4.1)", {**agent.BASELINE, "model": "gpt-4.1"})]
    rows, eps_by = [], {}
    for name, desc, cfg in arms:
        aid, eps, err = store.run_arm(cfg, held, HELDOUT_RUNS, tag="heldout", label=f"heldout {name}")
        eps_by[name] = eps
        rows.append({"arm": name, "description": desc, "config": cfg, "arm_id": aid, "errors": err,
                     "summary": stats.summarize(eps)})
        print(name, json.dumps(rows[-1]["summary"]), flush=True)
    c = eps_by["champion"]
    tests = {
        "H2_champion_vs_baseline_resolved": stats.paired(eps_by["baseline"], c, "resolved"),
        "H3_champion_vs_blind_merge_resolved": stats.paired(eps_by["blind_merge"], c, "resolved"),
        "H3_blind_merge_vs_champion_violations": stats.paired(c, eps_by["blind_merge"], "violations"),
        "H4_champion_vs_newest_model_resolved": stats.paired(eps_by["newest_model"], c, "resolved"),
    }
    print(json.dumps(tests), flush=True)
    _save("act3_heldout", {"runs": HELDOUT_RUNS, "rows": rows, "tests": tests})
