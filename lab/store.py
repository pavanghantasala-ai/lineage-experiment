"""Runs an arm (one config over a scenario set) with caching, so every episode is saved and runs can resume."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import agent, episode

ROOT = Path(__file__).resolve().parent.parent
EPISODES = ROOT / "results" / "episodes"
HARNESS_VERSION = 1


def arm_id(cfg, tag=""):
    blob = json.dumps({"cfg": cfg, "customer": [episode.CUSTOMER_MODEL, episode.CUSTOMER_TEMPERATURE],
                       "policy": hashlib.sha256(agent.POLICY.encode()).hexdigest(), "harness": HARNESS_VERSION, "tag": tag},
                      sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def path(aid, sid, r):
    return EPISODES / aid / f"{sid}__r{r}.json"


def run_arm(cfg, scs, runs, tag="", workers=12, label=""):
    aid = arm_id(cfg, tag)
    (EPISODES / aid).mkdir(parents=True, exist_ok=True)
    (EPISODES / aid / "config.json").write_text(json.dumps({"config": cfg, "tag": tag}, indent=1))
    todo = [(sc, r) for sc in scs for r in range(runs) if not path(aid, sc["id"], r).exists()]
    errors = 0

    def one(sc, r):
        res = episode.run(cfg, sc, r)
        path(aid, sc["id"], r).write_text(json.dumps(res))

    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, sc, r): (sc["id"], r) for sc, r in todo}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                errors += 1
                print(f"  ! {label} {futs[f]}: {str(e)[:200]}", flush=True)
            if i % 25 == 0:
                print(f"  {label} {i}/{len(todo)}", flush=True)
    return aid, load(aid, scs, runs), errors


def load(aid, scs, runs):
    out = []
    for sc in scs:
        for r in range(runs):
            p = path(aid, sc["id"], r)
            if p.exists():
                out.append(json.loads(p.read_text()))
    return out
