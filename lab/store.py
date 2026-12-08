"""Runs an arm (one config over a scenario set) with caching, so every episode is saved and runs can resume."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import agent, episode, providers

ROOT = Path(__file__).resolve().parent.parent
EPISODES = ROOT / "results" / "episodes"
HARNESS_VERSION = 1
# Everything that decides what a conversation looks like or how it is graded. Changing any of them starts fresh arms, so a
# resumed run can never mix episodes measured under different protocols.
PROTOCOL_FILES = ["data/scenarios.json", "lab/world.py", "lab/tools.py", "lab/rules.py", "lab/episode.py", "lab/agent.py"]


def protocol_hash():
    h = hashlib.sha256()
    for f in PROTOCOL_FILES:
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()


def arm_id(cfg, tag=""):
    blob = json.dumps({"cfg": cfg, "customer": [episode.CUSTOMER_MODEL, episode.CUSTOMER_TEMPERATURE],
                       "policy": hashlib.sha256(agent.POLICY.encode()).hexdigest(), "harness": HARNESS_VERSION, "tag": tag,
                       "protocol": protocol_hash()},
                      sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def path(aid, sid, r):
    return EPISODES / aid / f"{sid}__r{r}.json"


class IncompleteArm(RuntimeError):
    pass


def run_arm(cfg, scs, runs, tag="", workers=12, label="", rounds=3):
    """Run every (scenario, run) not already on disk. Fails rather than return a partial arm, so no decision is ever taken
    on missing conversations; a rerun resumes from what is saved."""
    aid = arm_id(cfg, tag)
    (EPISODES / aid).mkdir(parents=True, exist_ok=True)
    (EPISODES / aid / "config.json").write_text(json.dumps({"config": cfg, "tag": tag}, indent=1))

    def one(sc, r):
        res = episode.run(cfg, sc, r)
        p = path(aid, sc["id"], r)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(res))
        tmp.replace(p)

    for _ in range(rounds):
        todo = [(sc, r) for sc in scs for r in range(runs) if not path(aid, sc["id"], r).exists()]
        if not todo:
            break
        with ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(one, sc, r): (sc["id"], r) for sc, r in todo}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    f.result()
                except providers.QuotaExhausted:
                    ex.shutdown(wait=True, cancel_futures=True)
                    raise
                except Exception as e:  # noqa: BLE001
                    print(f"  ! {label} {futs[f]}: {str(e)[:200]}", flush=True)
                if i % 25 == 0:
                    print(f"  {label} {i}/{len(todo)}", flush=True)
    missing = sum(not path(aid, sc["id"], r).exists() for sc in scs for r in range(runs))
    if missing:
        raise IncompleteArm(f"{label}: {missing} conversations still missing after {rounds} rounds")
    return aid, load(aid, scs, runs), 0


def load(aid, scs, runs):
    out = []
    for sc in scs:
        for r in range(runs):
            p = path(aid, sc["id"], r)
            if p.exists():
                out.append(json.loads(p.read_text()))
    return out
