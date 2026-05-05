# Order Supervisor

A long-running AI supervisor system that oversees order lifecycles using Temporal workflows and Claude AI.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Next.js UI                              │
│  Supervisors | New Run | Run Detail (Timeline, Memory, Events)  │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTP/REST
┌──────────────────────────▼──────────────────────────────────────┐
│                      FastAPI Backend                            │
│   /api/supervisors   /api/runs   /api/runs/{id}/events          │
└──────┬────────────────────────────────┬───────────────────────┘
       │ asyncpg                         │ Temporal SDK
       ▼                                 ▼
┌─────────────┐              ┌──────────────────────────────────┐
│  PostgreSQL │              │        Temporal Server           │
│             │              │                                  │
│ supervisors │              │  OrderSupervisorWorkflow         │
│ runs        │              │  ┌─────────────────────────┐    │
│ activities  │◄─────────────┤  │  Signal Handlers         │    │
└─────────────┘  asyncpg     │  │  - order_event           │    │
                             │  │  - add_instruction       │    │
                             │  │  - interrupt/resume      │    │
                             │  │  - terminate             │    │
                             │  │                         │    │
                             │  │  Main Loop               │    │
                             │  │  1. Wait (sleep/signal) │    │
                             │  │  2. Classify events      │    │
                             │  │  3. Run agent if needed  │    │
                             │  │  4. Execute tools        │    │
                             │  │  5. Update memory        │    │
                             │  │  6. Set wake interval    │    │
                             │  └─────────────────────────┘    │
                             └──────────────┬───────────────────┘
                                            │ Activities
                             ┌──────────────▼───────────────────┐
                             │     Temporal Worker Process       │
                             │  - classify_event_activity        │
                             │  - run_agent_activity (Claude)    │
                             │  - store_activity_record          │
                             │  - update_run_status_activity     │
                             │  - compact_memory_activity        │
                             │  - generate_final_summary_activity│
                             └───────────────────────────────────┘
```

### Key Design Decisions

**1. One Workflow Per Order**  
Each order gets its own `OrderSupervisorWorkflow` instance. Temporal's durable execution guarantees the workflow survives restarts, network failures, and worker crashes.

**2. Three Wake Triggers**  
- **Workflow start**: Agent runs immediately to assess initial order state  
- **Signal (event/instruction)**: Signals wake the workflow; a lightweight classifier decides if the main agent should run  
- **Scheduled timer**: `workflow.wait_condition(..., timeout=N minutes)` implements sleep with guaranteed wakeup

**3. Event Classification Layer**  
Every incoming event hits a fast classifier before potentially waking the main agent. This prevents unnecessary LLM calls for routine events while ensuring critical events (payment_failed, shipment_delayed) always trigger the agent.

**4. Tool-Based Agent Loop**  
The main agent uses Claude with tool-calling:
- **Business tools**: `message_*_team`, `message_customer`, `create_internal_note`
- **Runtime tools**: `update_memory`, `set_wake_interval`, `record_reasoning`  
All tool calls create activity records in PostgreSQL, providing a complete audit trail.

**5. Memory Compaction**  
After every 20 events, the workflow compacts its timeline into a rolling summary. This keeps the LLM context window manageable for long-running orders.

**6. Workflow Completion Rules**  
The workflow only ends when:
- A terminal event arrives (`delivered`, `refund_resolved`, `order_cancelled`)
- A human terminates it via UI
- Max age (72 hours) is reached  
The agent cannot self-terminate — it can only recommend, but workflow-owned rules decide.

---

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Anthropic API key

### 1. Clone and configure

```bash
git clone <repo>
cd order-supervisor
cp backend/.env.example backend/.env
# Edit backend/.env and set ANTHROPIC_API_KEY
```

### 2. Start all services

```bash
ANTHROPIC_API_KEY=your_key_here docker compose up -d
```

Services started:
| Service | URL |
|---|---|
| Frontend (Next.js) | http://localhost:3000 |
| Backend (FastAPI) | http://localhost:8000 |
| Temporal UI | http://localhost:8080 |
| PostgreSQL | localhost:5432 |

### 3. Local Development (without Docker)

**Prerequisites**: Python 3.12+, Node 20+, PostgreSQL 16, Temporal CLI

```bash
# Install Temporal CLI (Mac)
brew install temporal

# Start local Temporal server
temporal server start-dev

# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # edit with your values

# Start API server
uvicorn app.main:app --reload --port 8000

# Start Temporal worker (new terminal)
python -m app.temporal.worker

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### 4. Create Database

The FastAPI app auto-creates tables on startup via SQLAlchemy. Alternatively:

```sql
CREATE DATABASE order_supervisor;
```

---

## Using the System

### 1. Configure a Supervisor
Go to **Supervisors** → **New Supervisor** (or use built-in templates):
- Standard Order Supervisor (60m intervals, moderate aggressiveness)
- High-Priority Supervisor (30m intervals, high aggressiveness)
- Passive Monitor (120m intervals, low aggressiveness)

### 2. Start a Run
Go to **Runs** → **New Run** → select supervisor + order → **Start**.

A Temporal workflow starts immediately and the agent runs its first assessment.

### 3. Inject Events
On the run detail page, use the **Inject Event** panel to simulate order lifecycle events:
```
order_created → payment_confirmed → shipment_created → delivered
```

Or use the simulator script:
```bash
python scripts/simulate_order.py <run_id> --scenario delayed
```

### 4. Monitor
- **Timeline tab**: Real-time activity feed (events, agent reasoning, tool calls)
- **Memory tab**: Compact rolling memory summary + extra instructions
- **Final tab**: End-of-run summary, learnings, feedback

### 5. Control
- **Interrupt**: Pause the workflow (agent stops running, sleeps indefinitely)
- **Resume**: Wake from interrupt
- **Terminate**: End workflow and generate final summary

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/supervisors` | List all supervisor configs |
| POST | `/api/supervisors` | Create supervisor config |
| GET | `/api/supervisors/{id}` | Get supervisor |
| POST | `/api/runs` | Start new order run |
| GET | `/api/runs` | List all runs |
| GET | `/api/runs/{id}` | Get run with activities |
| POST | `/api/runs/{id}/events` | Inject event signal |
| POST | `/api/runs/{id}/instructions` | Add runtime instruction |
| POST | `/api/runs/{id}/interrupt` | Pause workflow |
| POST | `/api/runs/{id}/resume` | Resume workflow |
| POST | `/api/runs/{id}/terminate` | Terminate workflow |
| GET | `/api/runs/{id}/workflow-state` | Query Temporal workflow state |

---

## Event Types

| Event | Severity | Default Wake Behavior |
|---|---|---|
| `payment_failed` | 🔴 Critical | Always wakes agent |
| `shipment_delayed` | 🔴 Critical | Always wakes agent |
| `refund_requested` | 🔴 Critical | Always wakes agent |
| `customer_message_received` | 🟡 High | Always wakes agent |
| `delivered` | 🟢 Terminal | Always wakes agent, then ends workflow |
| `payment_confirmed` | 🟡 Medium | Wakes on moderate/high aggressiveness |
| `shipment_created` | 🟡 Medium | Wakes on moderate/high aggressiveness |
| `no_update_for_n_hours` | 🔵 Info | Wakes on moderate/high aggressiveness |

---

## Scope Notes

This is a POC. Not included:
- Authentication/authorization
- Real messaging integrations (all actions are simulated/logged)
- Multi-tenant isolation
- Production Temporal cluster setup
- Advanced retrieval for memory
