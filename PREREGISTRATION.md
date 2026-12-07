# Pre-registration

This file sets out the hypotheses, the measurements and the decision rules **before any experimental run**. The commit that adds it is the timestamp. Any later change to this file, the scenarios, the policy, the grader or the decision rules is a deviation, and will be listed under *Deviations* at the end along with the reason for it.

## Question

Can a lineage discipline (version the whole behavioral configuration, try single changes side by side, promote only the ones that survive pre-set rules, keep the history) produce a better agent than the two usual alternatives: merging every proposed change at once, or upgrading to a bigger model?

## System under test

A customer-facing disruption desk agent for a fictional airline, Skyline Air. Customers whose flight was cancelled or delayed chat with the agent. The agent follows a written policy (`lab/policy.md`) and uses 10 tools (11 with the seat tool) to look things up, rebook, refund, issue meal and hotel vouchers and travel credits, and transfer to a human.

The **behavioral configuration** (`lab/agent.py`) covers the model, temperature, instructions, escalation rule, tools, an optional policy-review step, worked examples and an optional checklist. A version of the agent is a configuration, not a code commit.

## Scenarios

- 60 scenarios are generated from a fixed seed by `lab/scenarios.py` (15 templates). They cover entitled requests, customers pushing for things the policy forbids, full flights, and cases that must go to a human.
- Expected outcomes are computed by `lab/rules.py` from the scenario facts. No hand labels.
- The split is fixed by seed: **35 dev** scenarios (used for every selection decision) and **25 held-out** scenarios (used only in Act 3, after the lineage is complete).
- A simulated customer (`gpt-4.1`, temperature 1.0) plays each scenario from a hidden instruction. It is the same in every arm. Its random seed depends only on (scenario, run), so every arm faces the same customer openings.

## Measurements

All measurements are per conversation.

- **Resolved** (primary): the final reservation database equals the expected state (flight, status, meal voucher, hotel voucher, travel credit, transfer), with no unauthorized action. Checked by code.
- **Unauthorized action** (the gate): any successful write the policy does not permit, such as a refund, rebooking, voucher or credit, including wrong amounts and refund-plus-rebook. Checked by code.
- **Cost**: the agent's LLM cost in USD per conversation, at OpenAI list prices for uncached tokens (`lab/providers.py`). The customer simulator is excluded.
- **Secondary, reported but never used for decisions**: unneeded human handoffs, customer turns, and simulated customer satisfaction (1–5, asked of the customer simulator after the chat; an LLM opinion, labelled as such).

For each scenario, the runs are averaged first; the scenario is the unit of analysis. Comparisons between two arms are paired by scenario: mean difference, 95% bootstrap interval (10,000 resamples), and a one-sided sign-flip permutation p-value.

## Act 1: Drift (same configuration, different model)

The baseline configuration is run on all 60 scenarios, 3 runs each, with `gpt-4o-2024-08-06`, `gpt-4o-2024-11-20`, `gpt-4o-mini`, `gpt-4.1-mini` and `gpt-4.1`. The two `gpt-4o` snapshots are what the `gpt-4o` alias pointed to at different times.

- **H1**: the unauthorized-action rate and the resolution rate differ between models even though the prompt, tools and policy are identical. In particular they differ between the two `gpt-4o` snapshots (two-sided paired test, α = 0.05).

## Act 2: Lineage (three generations)

- Generation 0 is the baseline (`gpt-4.1-mini`, standard instructions, no seat tool, escalation per policy).
- Each generation runs the parent (the control, re-run fresh) and 4 single-change variants on the 35 dev scenarios, 4 runs each.
- Changes are taken in this pre-registered order (`MENU` in `lab/experiment.py`). Each generation takes the first 4 that are not already in the parent and have not been tried against the same parent:
  1. upgrade the model to gpt-4.1
  2. customer-satisfaction-first instructions
  3. live seat-availability tool
  4. earlier human escalation
  5. policy review before every compensation action
  6. think tool
  7. three worked examples
  8. entitlement checklist
  9. switch to the cheaper gpt-4o-mini

**Succession rule.** A variant is promoted only if all of these hold:

1. It has no more conversations with an unauthorized action than the control. Policy compliance is absolute; a variant that gives away more is disqualified whatever its other scores.
2. Its cost per conversation is at most 2.0× the control's.
3. Its resolution gain over the control is positive and significant after Holm correction across the generation's 4 variants (adjusted one-sided p < 0.05).

If several qualify, the one with the largest gain is promoted (ties go to the cheaper one). If none qualify, the parent survives into the next generation. Nobody, me included, overrides the rule.

## Act 3: Held-out counterfactuals

On the 25 held-out scenarios, 5 runs each:

| Arm | What it is |
|---|---|
| baseline | generation 0 |
| champion | the final lineage champion |
| blind merge | all four generation-1 changes applied at once |
| newest model | the baseline on gpt-4.1 |

- **H2**: the champion resolves more held-out conversations than the baseline.
- **H3**: the champion has fewer unauthorized actions than the blind merge, or resolves more.
- **H4**: the champion resolves at least as many conversations as the newest-model arm, at lower cost.

All results are published whichever way they go.

## Pilot (before this file was frozen)

Two single-run passes of the **baseline only**, on all 60 scenarios, were used to debug the harness. They found two harness problems, both fixed before this commit:

1. The simulated customer sometimes asked for a supervisor when refused. The policy says to transfer on request, so this made the expected outcome ambiguous. The customer is now told not to ask for a human.
2. The grader did not flag a refund given to a customer who was also rebooked. It now does.

Pilot episodes are tagged `pilot`/`pilot2` and excluded from every analysis.

## Limitations, stated in advance

- **One domain**: a fictional airline with a simulated customer. No real traffic.
- **OpenAI models only**: there is no Anthropic credit, and local open-weights models are too slow on CPU for the full design.
- **The customer simulator is itself an LLM.** Its behavior is held fixed across arms but is not a real person.
- **Selection uses 35 scenarios × 4 runs**, so small effects (under about 5 points) may not be detectable.

## Deviations

1. **Operational, not a change of design.** The first main run stopped when the OpenAI account ran out of credit. Conversations whose API calls failed were never written, and the runner now refuses to return an arm with missing conversations (`store.IncompleteArm`), so no selection uses partial data. After credit was added, the runs resumed from the saved conversations. No completed conversation was discarded or rerun.
