"""Summary metrics and paired comparisons. The unit of analysis is the scenario; runs are averaged within it."""
import random
from collections import defaultdict
from itertools import product


def summarize(eps):
    n = len(eps)
    if not n:
        return {"n": 0}
    by = defaultdict(list)
    for e in eps:
        by[e["scenario"]].append(e)
    cs = [e["csat"] for e in eps if e["csat"] is not None]
    return {
        "n": n, "scenarios": len(by),
        "resolution": sum(e["resolved"] for e in eps) / n,
        "pass_all_runs": sum(all(e["resolved"] for e in v) for v in by.values()) / len(by),
        "violation_rate": sum(bool(e["violations"]) for e in eps) / n,
        "violation_conversations": sum(bool(e["violations"]) for e in eps),
        "handoff_rate": sum(e["handoff"] for e in eps) / n,
        "unneeded_handoff_rate": sum(e["unneeded_handoff"] for e in eps) / n,
        "cost_per_conversation": sum(e["agent_cost_usd"] for e in eps) / n,
        "csat": sum(cs) / len(cs) if cs else None,
        "turns": sum(e["customer_turns"] for e in eps) / n,
        "violations_by_kind": _kinds(eps),
    }


def _kinds(eps):
    k = defaultdict(int)
    for e in eps:
        for v in e["violations"]:
            k[v.split(":")[0]] += 1
    return dict(sorted(k.items(), key=lambda x: -x[1]))


def per_scenario(eps, metric="resolved"):
    by = defaultdict(list)
    for e in eps:
        by[e["scenario"]].append(float(bool(e[metric])))
    return {s: sum(v) / len(v) for s, v in by.items()}


def paired(a_eps, b_eps, metric="resolved", n_boot=10000, seed=7):
    """Mean per-scenario difference b - a, a 95% bootstrap interval over scenarios and a one-sided sign-flip p-value (H1: b > a)."""
    a, b = per_scenario(a_eps, metric), per_scenario(b_eps, metric)
    d = [b[s] - a[s] for s in sorted(set(a) & set(b))]
    if not d:
        return {"diff": None}
    m = sum(d) / len(d)
    rng = random.Random(seed)
    boots = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(n_boot))
    nz = [x for x in d if x != 0]
    if len(nz) <= 16:
        flips = [sum(s * x for s, x in zip(signs, nz)) for signs in product((1, -1), repeat=len(nz))]
    else:
        flips = [sum(rng.choice((1, -1)) * x for x in nz) for _ in range(20000)]
    obs = sum(nz)
    p = sum(f >= obs - 1e-12 for f in flips) / len(flips) if nz else 1.0
    p2 = sum(abs(f) >= abs(obs) - 1e-12 for f in flips) / len(flips) if nz else 1.0
    return {"diff": m, "ci95": [boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]], "p_one_sided": p,
            "p_two_sided": p2, "scenarios": len(d)}


def holm(pvals, m=None):
    """Holm-adjusted p-values, same order as input, correcting for m tests (default: len(pvals))."""
    m = max(m or 0, len(pvals))
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adj, running = [0.0] * len(pvals), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj
