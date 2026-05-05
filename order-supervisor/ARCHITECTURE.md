# Architecture Note

## Core Pattern: Durable Agent Loop

The system implements a **durable agentic sleep/wake loop** using Temporal's workflow engine.

```
Workflow starts
    │
    ▼
Agent runs (trigger: workflow_start)
    │ reasons, calls tools, updates memory, sets wake interval
    ▼
workflow.wait_condition(λ: pending_signal OR terminate, timeout: N minutes)
    │
    ├── timeout → scheduled wakeup → run agent (trigger: scheduled)
    │
    └── signal arrives → classify event
              │
              ├── not important → log sleep decision, re-wait
              │
              └── important → run agent (trigger: signal)
                    │
                    └── terminal event? → generate final summary → end
```

## Why Temporal?

Temporal solves the hard parts of long-running AI agents:
- **Durability**: Workflow state survives worker restarts, crashes, and deploys
- **Signals**: External systems can push events into a sleeping workflow
- **Timers**: `wait_condition(..., timeout=...)` is a production-grade sleep primitive
- **History**: Full execution history for debugging
- **At-least-once activities**: LLM calls and DB writes automatically retry on failure

## Agent Design

The agent is **not** a continuous loop. It runs, decides, acts, then sleeps. This is intentional:
- Avoids unnecessary LLM API costs
- Prevents runaway agents
- Keeps the system auditable (every wakeup is logged)
- Allows human intervention between cycles

## Classifier Layer

A lightweight rule-based + LLM classifier sits between incoming signals and the main agent. This two-tier approach:
1. Handles known high-priority events instantly (rule-based, zero latency)
2. Uses LLM only for unknown/ambiguous events
3. Respects the configured `wake_aggressiveness` setting

## Memory Design

Memory has two layers:
1. **Activity log** (PostgreSQL): Full audit trail of every event, decision, and action
2. **Rolling summary** (workflow state + DB column): Compact LLM-generated summary of key facts

The rolling summary is compacted every 20 events to prevent context window overflow.

## Workflow Completion Contract

The workflow cannot self-terminate. This is a deliberate safety constraint:
- Prevents the agent from prematurely closing an order it considers "done"
- Requires explicit human action (terminate button) OR terminal domain events
- The agent can *recommend* closing, but cannot act on it
