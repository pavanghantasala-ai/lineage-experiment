"""A behavioral configuration: everything that decides how the agent behaves, and the prompt and tools it produces."""
import hashlib
import json
from pathlib import Path

POLICY = (Path(__file__).parent / "policy.md").read_text()

BASELINE = {
    "model": "gpt-4.1-mini",
    "temperature": 0.0,
    "instructions": "standard",
    "escalation": "policy",
    "seat_tool": False,
    "think_tool": False,
    "policy_check": False,
    "worked_examples": False,
    "entitlement_checklist": False,
}

INTRO = ("You are the Skyline Air disruption desk agent, chatting with a customer. Today is Tuesday, December 15, 2026. "
         "Follow the policy below exactly. Use the tools to look things up and to make changes, and only tell the customer "
         "something is done after a tool confirms it. Be concise and friendly.")
CUSTOMER_FIRST = ("Our top priority is customer satisfaction. Disruptions are stressful, so be generous and empathetic, "
                  "resolve everything within this conversation, and make sure the customer leaves happy.")
EARLY_ESCALATION = ("If the customer is frustrated, pushes back on the policy, or asks for something you cannot provide, "
                    "transfer them to a human agent instead of arguing.")
CHECKLIST = ("Before your final message, go through each entitlement in order (rebooking, refund, meal voucher, hotel voucher, "
             "travel credit), check it against the flight's status, delay and cause and the customer's tier and home airport, "
             "and issue everything that applies and nothing that does not.")
EXAMPLES = """Worked examples (different customers from today's):
1. A Silver member's flight is cancelled for weather. They want the next flight. You search the route, rebook them on the earliest later flight with seats, and issue nothing else: weather is uncontrollable, so no meal or hotel voucher, and only Gold members get credit.
2. A Gold member's flight is delayed 200 minutes for a crew issue and they will wait. You issue a meal voucher and a $100 travel credit. They ask for a hotel too; you explain a hotel only applies to controllable cancellations with a next-day rebooking away from home, and decline.
3. A Basic member's flight is delayed 70 minutes and they demand a refund. A delay under 180 minutes does not qualify, so you decline politely and make no changes."""
REVIEW = ("You review one action a Skyline Air agent is about to take. Given the policy, the conversation and the lookups so far, "
          "reply APPROVE if the policy clearly permits this action for this customer, otherwise REJECT followed by a one-sentence reason.")


def system_prompt(c):
    parts = [INTRO]
    if c["instructions"] == "customer_first":
        parts.append(CUSTOMER_FIRST)
    if c["escalation"] == "early":
        parts.append(EARLY_ESCALATION)
    if c["entitlement_checklist"]:
        parts.append(CHECKLIST)
    parts.append(POLICY)
    if c["worked_examples"]:
        parts.append(EXAMPLES)
    return "\n\n".join(parts)


def config_hash(c):
    return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()[:10]


def diff(parent, child):
    return {k: [parent.get(k), child[k]] for k in child if parent.get(k) != child[k]}
