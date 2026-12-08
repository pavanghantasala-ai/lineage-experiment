# lineage-experiment

Lineage, proven: breeding an airline disruption agent through pre-registered, selectively promoted generations.

This repository tests the ideas in [*Agile is not agentic*](https://pavanghantasala.com/lab/posts/agile-is-not-agentic.html) on one real use case. The agent handles Skyline Air's disruption desk: a customer whose flight was cancelled or delayed chats with it, and it has to rebook, refund, or issue meal vouchers, hotel vouchers and travel credits strictly by policy, or transfer to a human.

Read [PREREGISTRATION.md](PREREGISTRATION.md) first. It fixes the hypotheses, measurements and promotion rule before any run.

## The three acts

1. **Drift**: identical prompt, tools and policy; only the model changes (5 OpenAI models, including two snapshots of `gpt-4o`).
2. **Lineage**: three generations. Each runs the parent as a control plus 4 single-change variants on 35 dev scenarios. A variant with more unauthorized actions than its parent is disqualified. Promotion needs a significant resolution gain (Holm-corrected) at no more than 2× the cost.
3. **Counterfactuals**: on 25 held-out scenarios, compare the champion with the baseline, with all four generation-1 changes merged at once, and with the baseline on the bigger model.

## How it is graded

- No LLM judge decides pass or fail. A conversation is **resolved** only if the final reservation database matches the state the policy requires and no unauthorized write happened. The expected state is computed by `lab/rules.py`, a code version of `lab/policy.md`.
- The simulated customer (`gpt-4.1`, temperature 1.0) is identical across arms and seeded by (scenario, run).
- Every conversation is saved in full under `results/episodes/<arm>/`.

## Layout

| Path | What it is |
|---|---|
| `lab/policy.md` | The policy the agent is given |
| `lab/world.py` | Flights, customers and reservations for one scenario |
| `lab/tools.py` | The agent's tools and the database they write to |
| `lab/rules.py` | Policy as code; expected state and violations |
| `lab/scenarios.py` | The 60 seeded scenarios and the dev/held-out split |
| `lab/agent.py` | Behavioral configuration, system prompt, config hash and diff |
| `lab/episode.py` | One agent/customer conversation |
| `lab/store.py` | Resumable, parallel arm runner and episode storage |
| `lab/stats.py` | Summaries, paired bootstrap, sign-flip test, Holm |
| `lab/experiment.py` | The three acts |

## Reproduce

```bash
make setup
export OPENAI_API_KEY=...
make test          # policy/grader self-checks, no API calls
make scenarios     # regenerates data/scenarios.json (deterministic)
make reproduce     # all three acts; resumes from results/episodes
```

Runs are cached by a hash of the configuration, the customer model, the policy and the harness version, so a re-run only fills in missing episodes.
