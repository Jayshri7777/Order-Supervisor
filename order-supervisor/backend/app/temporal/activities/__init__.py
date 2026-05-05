"""
Temporal Activities

Activities are the actual work units that run outside the workflow sandbox.
They can call external services (DB, LLM, etc.)
"""

import json
import os
from datetime import datetime
from typing import Any
from temporalio import activity
import anthropic
import asyncpg

DATABASE_URL = os.getenv(
    "DATABASE_URL_SYNC",
    "postgresql://postgres:postgres@localhost:5432/order_supervisor"
)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MODEL = "claude-sonnet-4-20250514"


async def get_db_conn():
    return await asyncpg.connect(DATABASE_URL)


@activity.defn
async def store_activity_record(
    run_id: str,
    activity_type: str,
    action_name: str | None,
    content: dict,
) -> str:
    conn = await get_db_conn()
    try:
        import uuid
        record_id = str(uuid.uuid4())
        await conn.execute(
            """
            INSERT INTO activities (id, run_id, activity_type, action_name, content, created_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            record_id, run_id, activity_type, action_name,
            json.dumps(content), datetime.utcnow()
        )
        return record_id
    finally:
        await conn.close()


@activity.defn
async def update_run_status_activity(
    run_id: str,
    status: str,
    next_wakeup_at: datetime | None,
    memory_summary: str,
) -> None:
    conn = await get_db_conn()
    try:
        completed_at = datetime.utcnow() if status == "completed" else None
        await conn.execute(
            """
            UPDATE runs
            SET status = $1, next_wakeup_at = $2, memory_summary = $3,
                updated_at = $4, completed_at = COALESCE($5, completed_at)
            WHERE id = $6
            """,
            status, next_wakeup_at, memory_summary,
            datetime.utcnow(), completed_at, run_id
        )
    finally:
        await conn.close()


@activity.defn
async def classify_event_activity(
    event: dict,
    memory_summary: str,
    supervisor_config: dict,
) -> dict:
    """
    Lightweight classifier: should this event wake the main agent?
    Uses simple rules + optional LLM for unknown events.
    """
    event_type = event.get("event_type", "unknown")
    aggressiveness = supervisor_config.get("wake_aggressiveness", "moderate")

    # Rule-based classification first
    always_wake = {
        "payment_failed", "shipment_delayed", "refund_requested",
        "customer_message_received", "delivered", "order_cancelled"
    }
    never_wake = set()  # always classify
    sometimes_wake = {
        "payment_confirmed", "shipment_created", "no_update_for_n_hours"
    }

    if event_type in always_wake:
        return {"should_wake": True, "reason": f"{event_type} is a high-priority event"}

    if aggressiveness == "high":
        return {"should_wake": True, "reason": "high aggressiveness: wake on all events"}

    if aggressiveness == "low" and event_type in sometimes_wake:
        return {"should_wake": False, "reason": "low aggressiveness: routine event, skip"}

    if event_type in sometimes_wake:
        return {"should_wake": True, "reason": f"{event_type} warrants agent review"}

    # Unknown event: use LLM to classify
    if not ANTHROPIC_API_KEY:
        return {"should_wake": True, "reason": "unknown event, defaulting to wake"}

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=MODEL,
        max_tokens=200,
        system="You are an event classifier. Respond ONLY with JSON: {\"should_wake\": bool, \"reason\": \"string\"}",
        messages=[{
            "role": "user",
            "content": f"""Order context memory: {memory_summary[:500]}

Incoming event: {json.dumps(event)}

Should the AI supervisor wake up to handle this event? Consider urgency, customer impact, and whether action is needed now."""
        }]
    )
    try:
        result = json.loads(response.content[0].text)
        return result
    except Exception:
        return {"should_wake": True, "reason": "classification parse error, defaulting to wake"}


@activity.defn
async def run_agent_activity(params: dict) -> dict:
    """
    Main agent runtime. Uses Claude with tool-calling to:
    1. Reason about the current order state
    2. Execute business actions
    3. Update memory summary
    4. Decide next sleep interval
    """
    run_id = params["run_id"]
    order_id = params["order_id"]
    order_context = params.get("order_context", {})
    supervisor_config = params["supervisor_config"]
    trigger = params.get("trigger", "unknown")
    memory_summary = params.get("memory_summary", "")
    timeline = params.get("timeline", [])
    extra_instructions = params.get("extra_instructions", [])
    terminal_event = params.get("terminal_event")

    if not ANTHROPIC_API_KEY:
        # Mock response for testing without API key
        mock_summary = f"Monitoring order {order_id}. Triggered by: {trigger}."
        await store_activity_record(run_id, "agent_reasoning", None, {
            "trigger": trigger,
            "reasoning": "Mock agent response (no API key configured)",
            "actions_taken": [],
            "memory_summary": mock_summary,
            "wake_interval_minutes": 30,
        })
        return {"memory_summary": mock_summary, "wake_interval_minutes": 30}

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Build available tools
    tools = _build_tools(supervisor_config.get("available_actions", []))

    # Build system prompt
    base_instruction = supervisor_config.get("base_instruction", "You are an order supervisor.")
    extra_inst_text = "\n".join(f"- {i}" for i in extra_instructions) if extra_instructions else "None"

    system_prompt = f"""{base_instruction}

You are an AI supervisor managing order {order_id}.
You were triggered by: {trigger}
{f'IMPORTANT: Terminal event received: {terminal_event}' if terminal_event else ''}

CURRENT MEMORY SUMMARY:
{memory_summary or 'No prior context. This is the start of the workflow.'}

ORDER CONTEXT:
{json.dumps(order_context, indent=2)}

RECENT TIMELINE (last 15 events):
{json.dumps(timeline, indent=2)}

EXTRA INSTRUCTIONS FOR THIS RUN:
{extra_inst_text}

Your job:
1. Review the current situation
2. Decide if any actions are needed
3. Execute relevant business actions using tools
4. Update the memory summary with key facts
5. Set an appropriate next wake-up interval (in minutes)
6. If this is a terminal event, produce a comprehensive final assessment

Be concise and action-oriented. Don't take unnecessary actions.
After taking actions, always call update_memory and set_wake_interval before finishing."""

    messages = [{"role": "user", "content": f"Please review the order situation and take appropriate actions. Trigger: {trigger}"}]

    actions_taken = []
    final_memory = memory_summary
    wake_interval = int(supervisor_config.get("wake_up_interval_minutes", 60))

    # Agentic loop with tool use
    for iteration in range(10):  # max 10 tool calls
        response = client.messages.create(
            model=MODEL,
            max_tokens=1500,
            system=system_prompt,
            tools=tools,
            messages=messages,
        )

        # Collect text reasoning
        reasoning_text = ""
        tool_uses = []
        for block in response.content:
            if block.type == "text":
                reasoning_text += block.text
            elif block.type == "tool_use":
                tool_uses.append(block)

        if response.stop_reason == "end_turn" or not tool_uses:
            break

        # Process tool calls
        tool_results = []
        for tool_use in tool_uses:
            tool_name = tool_use.name
            tool_input = tool_use.input
            result = await _execute_tool(run_id, tool_name, tool_input, actions_taken)

            if tool_name == "update_memory":
                final_memory = tool_input.get("summary", final_memory)
            elif tool_name == "set_wake_interval":
                wake_interval = tool_input.get("minutes", wake_interval)

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_use.id,
                "content": json.dumps(result),
            })

        # Continue conversation with tool results
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    # Store agent reasoning record
    await store_activity_record(run_id, "agent_reasoning", None, {
        "trigger": trigger,
        "reasoning": reasoning_text[:2000] if reasoning_text else "Agent completed tool loop",
        "actions_taken": actions_taken,
        "memory_summary": final_memory,
        "wake_interval_minutes": wake_interval,
    })

    return {
        "memory_summary": final_memory,
        "wake_interval_minutes": wake_interval,
        "actions_taken": actions_taken,
    }


@activity.defn
async def compact_memory_activity(
    run_id: str,
    current_memory: str,
    timeline: list,
) -> dict:
    """Compact older timeline into a rolling memory summary."""
    if not ANTHROPIC_API_KEY:
        return {"memory_summary": current_memory}

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system="You are a memory compaction assistant. Produce a concise summary that preserves all critical facts.",
        messages=[{
            "role": "user",
            "content": f"""Compact this order history into a 3-5 sentence summary preserving all critical facts:

Current memory: {current_memory}

Recent timeline: {json.dumps(timeline)}

Produce a compact, factual summary."""
        }]
    )
    new_summary = response.content[0].text
    await store_activity_record(run_id, "agent_action", "compact_memory", {
        "message": "Memory compacted",
        "new_summary": new_summary,
    })
    return {"memory_summary": new_summary}


@activity.defn
async def generate_final_summary_activity(
    run_id: str,
    order_id: str,
    order_context: dict,
    memory_summary: str,
    timeline: list,
    termination_reason: str,
    supervisor_config: dict,
) -> dict:
    """Generate end-of-run summary, learnings, and feedback."""
    # Fetch all activities from DB for final summary
    conn = await get_db_conn()
    try:
        rows = await conn.fetch(
            "SELECT activity_type, action_name, content, created_at FROM activities WHERE run_id = $1 ORDER BY created_at",
            run_id
        )
        all_activities = [
            {
                "type": r["activity_type"],
                "action": r["action_name"],
                "content": json.loads(r["content"]),
                "time": str(r["created_at"]),
            }
            for r in rows
        ]
    finally:
        await conn.close()

    if not ANTHROPIC_API_KEY:
        # Mock final summary
        final = {
            "summary": f"Order {order_id} workflow completed. Reason: {termination_reason}",
            "important_actions": [],
            "learnings": "Workflow ran successfully in mock mode.",
            "feedback": "Configure ANTHROPIC_API_KEY for real AI summaries.",
        }
    else:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model=MODEL,
            max_tokens=1000,
            system="You are producing a final end-of-workflow report. Be concise but thorough.",
            messages=[{
                "role": "user",
                "content": f"""Produce a final summary for order workflow.

Order ID: {order_id}
Order Context: {json.dumps(order_context)}
Termination Reason: {termination_reason}
Memory Summary: {memory_summary}

All Activities ({len(all_activities)} total):
{json.dumps(all_activities[-30:], indent=2)}

Respond with JSON only (no markdown):
{{
  "summary": "2-3 sentence overview of the order lifecycle",
  "important_actions": ["list of key actions taken"],
  "learnings": "What patterns or issues were observed",
  "feedback": "Recommendations for future similar orders"
}}"""
            }]
        )
        try:
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            final = json.loads(text)
        except Exception:
            final = {
                "summary": f"Order {order_id} completed. Reason: {termination_reason}",
                "important_actions": [a["action"] for a in all_activities if a["type"] == "agent_action"],
                "learnings": "See activity log for details.",
                "feedback": "Review timeline for optimization opportunities.",
            }

    # Persist final summary to DB
    conn = await get_db_conn()
    try:
        await conn.execute(
            """
            UPDATE runs SET
                final_summary = $1,
                final_actions = $2,
                final_learnings = $3,
                final_feedback = $4,
                status = 'completed',
                completed_at = $5,
                updated_at = $5
            WHERE id = $6
            """,
            final["summary"],
            json.dumps(final.get("important_actions", [])),
            final.get("learnings", ""),
            final.get("feedback", ""),
            datetime.utcnow(),
            run_id,
        )
    finally:
        await conn.close()

    await store_activity_record(run_id, "final_output", None, final)
    return final


def _build_tools(available_actions: list) -> list:
    """Build Claude tool definitions for agent."""
    business_tools = {
        "message_fulfillment_team": {
            "name": "message_fulfillment_team",
            "description": "Send a message to the fulfillment team about order status or issues.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "The message to send"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"], "description": "Message priority"},
                },
                "required": ["message"],
            },
        },
        "message_payments_team": {
            "name": "message_payments_team",
            "description": "Send a message to the payments team regarding payment issues or confirmations.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "The message to send"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["message"],
            },
        },
        "message_logistics_team": {
            "name": "message_logistics_team",
            "description": "Send a message to the logistics/shipping team about delivery issues.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "The message to send"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["message"],
            },
        },
        "message_customer": {
            "name": "message_customer",
            "description": "Send a message to the customer about their order.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "The message to send to the customer"},
                    "channel": {"type": "string", "enum": ["email", "sms", "push"], "description": "Communication channel"},
                },
                "required": ["message"],
            },
        },
        "create_internal_note": {
            "name": "create_internal_note",
            "description": "Create an internal note about the order for the operations team.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "note": {"type": "string", "description": "The internal note content"},
                    "tags": {"type": "array", "items": {"type": "string"}, "description": "Optional tags"},
                },
                "required": ["note"],
            },
        },
    }

    runtime_tools = [
        {
            "name": "update_memory",
            "description": "Update the compact memory summary with current order state. Always call this after taking actions.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Compact summary of current order state and key facts (max 500 chars)"},
                },
                "required": ["summary"],
            },
        },
        {
            "name": "set_wake_interval",
            "description": "Set when the supervisor should next wake up. Call this to control sleep duration.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "minutes": {"type": "integer", "description": "Minutes until next scheduled wake-up (e.g., 30, 60, 120, 480)"},
                    "reason": {"type": "string", "description": "Why this interval was chosen"},
                },
                "required": ["minutes"],
            },
        },
        {
            "name": "record_reasoning",
            "description": "Record a key reasoning decision or observation to the timeline.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "observation": {"type": "string", "description": "Key observation or decision"},
                },
                "required": ["observation"],
            },
        },
    ]

    tools = []
    for action in available_actions:
        if action in business_tools:
            tools.append(business_tools[action])
    tools.extend(runtime_tools)
    return tools


async def _execute_tool(run_id: str, tool_name: str, tool_input: dict, actions_taken: list) -> dict:
    """Execute a tool call and persist the activity record."""
    result = {"success": True, "tool": tool_name}

    if tool_name in {"message_fulfillment_team", "message_payments_team",
                     "message_logistics_team", "message_customer", "create_internal_note"}:
        await store_activity_record(run_id, "agent_action", tool_name, {
            **tool_input,
            "simulated": True,
            "message": tool_input.get("message") or tool_input.get("note", ""),
        })
        actions_taken.append({"action": tool_name, "input": tool_input})
        result["message"] = f"Action '{tool_name}' recorded successfully (simulated)"

    elif tool_name == "update_memory":
        result["message"] = "Memory updated"

    elif tool_name == "set_wake_interval":
        result["message"] = f"Wake interval set to {tool_input.get('minutes')} minutes"

    elif tool_name == "record_reasoning":
        await store_activity_record(run_id, "agent_reasoning", "record_reasoning", {
            "observation": tool_input.get("observation", ""),
        })
        result["message"] = "Reasoning recorded"

    return result
