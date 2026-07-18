# PoliDrift

**Policy-Verified Customer Support**

PoliDrift is a customer support platform that closes the trust gap in AI-assisted policy answers. Instead of letting an LLM decide what's true, it uses the LLM only for extraction and phrasing, while the Z3 formal logic solver makes the actual decisions.

It has two parts:

- **Policy Audit Engine**: compares two versions of a policy document and formally proves whether a rule can produce a different outcome for the same customer, generating a concrete counterexample when it can.
- **Live Support Chat**: answers customer questions against the current policy, only asking for facts the policy actually requires, and only claiming a verified answer when a rule condition has been proven true by the solver. Otherwise it hands off to a human.

## Trust Lanes

| Lane            | Meaning                                  |
| --------------- | ---------------------------------------- |
| Policy Verified | Solver-proven against the current policy |
| Policy Grounded | Relevant, but not formally proven        |
| Human Handoff   | Out of scope, unverifiable, or uncertain |

A response only earns the Verified label when a current-policy rule was selected, all the facts the solver needs are available, and Z3 evaluates the condition as satisfied. If any of that isn't true, the system drops to Grounded or Handoff rather than guessing. The same solver also powers the audit side: when a policy changes version to version, Z3 checks whether the same customer facts could now lead to a different outcome, and produces a concrete example scenario if they can, instead of just a text diff.

## Stack

FastAPI · Z3 · React + Vite · Groq / Ollama

## Demo Tenants

`meridian_goods` (retail) and `northwind_travel` (travel), each with real version-to-version policy drift baked into the sample data.
