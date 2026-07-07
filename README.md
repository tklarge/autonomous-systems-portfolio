# Autonomous Systems Portfolio — Troy Large

Production engineering patterns and an architecture case study from **SEAL-SI**, an autonomous multi-agent trading system I designed, built, and have operated solo — running unattended in production on Linux for over 12 months.

The full system is private. What's public here is the engineering: the architecture, the operational safety model, the validation methodology, and extracted, genericized implementations of the core reliability patterns.

> **Why the system itself is private:** the strategy logic, parameters, and performance data are the product. The patterns below are the engineering that keeps that product alive — and they're general-purpose. Everything in this repo is safe to read, reuse, and question me about in an interview.

---

## The system in one paragraph

SEAL-SI ingests market and news data from multiple external APIs on a 60-second cycle, runs it through a layered multi-agent architecture (14 agents) for signal analysis and risk decisions, and operates completely unattended on an Ubuntu VPS under systemd. I am the sole architect, engineer, and operator: design, code, deployment, security, monitoring, and incident response.

**Stack:** Python, pandas, Bash, systemd, cron, Git, Ubuntu Linux, REST APIs, Tailscale. Development uses an AI-augmented workflow (Claude Code); all architecture, design decisions, and validation are self-authored.

---

## Architecture

The core design principle is **layered signal aggregation with gated execution** — no single component can act alone, and every layer can veto or attenuate the layers below it.

```
 ┌────────────────────────────────────────────────┐
 │  Data ingestion (multi-API, rate-limit aware)  │
 └───────────────────┬────────────────────────────┘
                     ▼
 ┌────────────────────────────────────────────────┐
 │  Layer 1 — Strategy agents                     │
 │  (signal generation, per-strategy state)       │
 └───────────────────┬────────────────────────────┘
                     ▼
 ┌────────────────────────────────────────────────┐
 │  Layer 2 — Directional analysis aggregation    │
 │  (weighted macro/market context brains)        │
 └───────────────────┬────────────────────────────┘
                     ▼
 ┌────────────────────────────────────────────────┐
 │  Layer 3 — Anomaly aggregation                 │
 │  (8 domain monitors: banking, geopolitical,    │
 │   commodities, bonds, on-chain, liquidity...)  │
 │  score = 0.7 × breadth + 0.3 × depth           │
 │  → can attenuate sizing or veto execution      │
 └───────────────────┬────────────────────────────┘
                     ▼
 ┌────────────────────────────────────────────────┐
 │  Execution layer                               │
 │  circuit breakers → reconciliation →           │
 │  kill-switch check → sizing → order            │
 └────────────────────────────────────────────────┘
```

Design decisions worth noting:

- **Consolidation over microservices.** Strategies run as entries in a single paper-trading process rather than one service each. This was learned, not assumed: an early standalone strategy service hit the VPS's 4 GB memory ceiling. Microservices earn their complexity at team scale; at solo scale, resource discipline wins.
- **Anomaly detection is breadth-weighted.** A single screaming indicator is usually noise; six domains murmuring at once is signal. Scoring weights how many independent domains show stress (breadth, 0.7) over how loudly any one does (depth, 0.3).
- **Everything can stand down.** Sizing attenuation and hard vetoes are separate thresholds. The system prefers to shrink before it refuses, and refuses before it errs.

## Operational safety model

The system is built on one assumption: **I will not be watching.** Every safety mechanism is designed to fail safe without a human present.

| Mechanism | Pattern | Public implementation |
|---|---|---|
| Kill switch | Live trading is armed by the *presence* of a flag file. Absence reverts the system to dry-run within one 60-second cycle. Disarming requires zero code changes and zero deploys. | [`patterns/killswitch.py`](patterns/killswitch.py) |
| Circuit breakers | Sticky severity states (GREEN/AMBER/RED) that halt execution on anomalous conditions and do not auto-reset — a human must acknowledge RED. | — (described below) |
| Position reconciliation | Every cycle, the system's internal belief about its positions is diffed against the exchange's actual state. Drift halts execution rather than propagating into downstream decisions. | [`patterns/reconciliation.py`](patterns/reconciliation.py) |
| Network isolation | The operations dashboard binds to a Tailscale VPN address and localhost only — no public ports beyond what the system itself requires. | — |
| Runbooks | Written procedures for security events and crash recovery (18-section security runbook), plus handoff documents after every state-changing work session. | — |

## Validation methodology

The part of the work I consider most important. Every strategy is gated behind statistical validation before it is allowed to run, and the gates are designed to catch *my own* wishful thinking:

- **Walk-forward testing** over 5.5 years of historical data (47,000+ hourly rows): parameters locked on training windows, judged only on unseen forward windows.
- **Bootstrap analysis** (10,000 iterations) to put confidence intervals around results instead of trusting point estimates.
- **Holdout validation** on data never touched during development, reported as confidence intervals and probability-of-positive-mean rather than single numbers.
- **Realistic cost modeling.** A fee audit revealed actual round-trip exchange costs were materially higher than my original assumption — which invalidated several strategies that had looked profitable. The surviving work is validated at real fees.
- **Killing my own models.** A trained LSTM regime classifier was shelved when its test accuracy failed to beat a naive baseline — despite significant invested effort. An ensemble search across 2,500 candidate configurations failed to beat the existing simple strategy out-of-sample, and was documented as overfitting evidence rather than deployed.

A skeleton of the walk-forward harness is public here: [`patterns/walkforward.py`](patterns/walkforward.py).

**The standing rule: if it doesn't survive out-of-sample testing at realistic costs, it doesn't ship.**

## Incident post-mortem (sanitized)

The incident that most shaped the system's current design:

**What happened.** During a validation review I discovered that the live-trading flag file had been present for roughly 15 days — left over from earlier scaffolding — silently authorizing real order placement during a period when the active strategy had not yet been validated at realistic fee levels. A small number of real orders had executed.

**Containment.** Blast radius was assessed first: dollar impact was small, capped by conservative position sizing.

**Root cause.** The arming mechanism had no expiry, no startup audit, and no requirement to re-verify that live authority was still intended. It was armed-by-default once set — the opposite of fail-safe.

**Fix.** Beyond removing the flag, I refactored the order-execution layer so that live-arming is an explicit, auditable state checked every cycle, and wrote the post-mortem that this section summarizes. The kill-switch pattern published in this repo is the corrected design.

**Lesson.** Safety mechanisms must fail safe by default, not stay armed by default. A latent state nobody is checking is not a safety mechanism — it's a liability with good intentions.

## Background

I spent 15 years in structural concrete reinforcement — the last decade leading crews as a foreperson on industrial and commercial projects across Western Canada. In 2025 I began applying the same discipline to software: in construction, what matters isn't what you claim the structure can hold, it's what the inspection shows. I build and validate software the same way.

**Contact:** [LinkedIn](https://www.linkedin.com/in/YOUR-PROFILE-HERE) · Open to remote roles in Python development, applied AI, and automation engineering.

---

*All code in this repository is genericized and self-authored. It contains no proprietary strategy logic, parameters, or performance data.*
