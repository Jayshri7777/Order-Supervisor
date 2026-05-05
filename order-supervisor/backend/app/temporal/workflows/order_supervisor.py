"""
Order Supervisor Temporal Workflow

Architecture:
- One workflow run per order
- Signal handler collects incoming events
- Main loop: sleep until wakeup time OR signal arrives
- On wakeup: classify events -> run main agent if needed
- Agent reasons, calls tools, updates memory, sets next sleep interval
- Workflow ends on terminal events, manual termination, or max age
"""

import asyncio
from datetime import timedelta
from typing import Any
from temporalio import workflow
from temporalio.common import RetryPolicy
import json

with workflow.unsafe.imports_passed_through():
    from app.temporal.activities import (
        classify_event_activity,
        run_agent_activity,
        store_activity_record,
        generate_final_summary_activity,
        update_run_status_activity,
        compact_memory_activity,
    )


TERMINAL_EVENTS = {"delivered", "refund_resolved", "order_cancelled", "order_closed"}
MAX_WORKFLOW_AGE_HOURS = 72  # auto-terminate after 3 days
HISTORY_COMPACT_THRESHOLD = 20  # compact memory after N events


@workflow.defn
class OrderSupervisorWorkflow:
    def __init__(self):
        self._pending_events: list[dict] = []
        self._should_wake: bool = False
        self._should_terminate: bool = False
        self._termination_reason: str = ""
        self._is_interrupted: bool = False
        self._extra_instructions: list[str] = []
        self._memory_summary: str = ""
        self._timeline: list[dict] = []
        self._wake_interval_minutes: int = 60

    @workflow.signal
    async def order_event(self, event_data: str):
        """Receive order lifecycle events as signals."""
        event = json.loads(event_data)
        self._pending_events.append(event)
        self._should_wake = True

    @workflow.signal
    async def add_instruction(self, instruction: str):
        """Add runtime instructions to a live run."""
        self._extra_instructions.append(instruction)
        self._should_wake = True

    @workflow.signal
    async def interrupt_run(self, reason: str):
        """Pause the workflow (operator intervention)."""
        self._is_interrupted = True
        self._termination_reason = reason

    @workflow.signal
    async def resume_run(self):
        """Resume after interrupt."""
        self._is_interrupted = False
        self._should_wake = True

    @workflow.signal
    async def terminate_run(self, reason: str):
        """Manually terminate the workflow."""
        self._should_terminate = True
        self._termination_reason = reason
        self._should_wake = True

    @workflow.query
    def get_state(self) -> dict:
        return {
            "memory_summary": self._memory_summary,
            "timeline": self._timeline[-20:],
            "pending_events": len(self._pending_events),
            "is_interrupted": self._is_interrupted,
            "extra_instructions": self._extra_instructions,
            "wake_interval_minutes": self._wake_interval_minutes,
        }

    @workflow.run
    async def run(self, params: dict) -> dict:
        run_id = params["run_id"]
        order_id = params["order_id"]
        order_context = params.get("order_context", {})
        supervisor_config = params["supervisor_config"]
        self._wake_interval_minutes = int(
            supervisor_config.get("wake_up_interval_minutes", 60)
        )

        # Record workflow start
        await workflow.execute_activity(
            store_activity_record,
            args=[run_id, "event", None, {
                "event_type": "workflow_started",
                "message": f"Order supervisor started for order {order_id}",
                "order_context": order_context,
            }],
            start_to_close_timeout=timedelta(seconds=30),
        )

        # Update run status to active
        await workflow.execute_activity(
            update_run_status_activity,
            args=[run_id, "active", None, ""],
            start_to_close_timeout=timedelta(seconds=30),
        )

        # Initial agent run on workflow start
        agent_result = await self._run_agent(
            run_id, order_id, order_context, supervisor_config, "workflow_start"
        )
        self._memory_summary = agent_result.get("memory_summary", "")

        event_count = 0
        start_time = workflow.now()

        # Main supervisor loop
        while True:
            # Check termination conditions
            if self._should_terminate:
                break

            # Check max age
            age_hours = (workflow.now() - start_time).total_seconds() / 3600
            if age_hours >= MAX_WORKFLOW_AGE_HOURS:
                self._termination_reason = f"max_age_reached_{MAX_WORKFLOW_AGE_HOURS}h"
                break

            # Sleep until next scheduled wakeup OR signal arrives
            await workflow.execute_activity(
                update_run_status_activity,
                args=[run_id, "sleeping", workflow.now() + timedelta(minutes=self._wake_interval_minutes), self._memory_summary],
                start_to_close_timeout=timedelta(seconds=30),
            )

            # Wait for either a signal or scheduled wakeup
            self._should_wake = False
            try:
                await workflow.wait_condition(
                    lambda: self._should_wake or self._should_terminate,
                    timeout=timedelta(minutes=self._wake_interval_minutes),
                )
                wakeup_reason = "signal" if not self._should_terminate else "terminate"
            except asyncio.TimeoutError:
                wakeup_reason = "scheduled"

            if self._should_terminate:
                break

            # Handle interrupted state - wait for resume
            if self._is_interrupted:
                await workflow.execute_activity(
                    store_activity_record,
                    args=[run_id, "sleep_decision", None, {
                        "message": "Workflow interrupted, waiting for resume",
                        "reason": self._termination_reason,
                    }],
                    start_to_close_timeout=timedelta(seconds=30),
                )
                await workflow.execute_activity(
                    update_run_status_activity,
                    args=[run_id, "interrupted", None, self._memory_summary],
                    start_to_close_timeout=timedelta(seconds=30),
                )
                await workflow.wait_condition(lambda: not self._is_interrupted)
                continue

            # Drain pending events and classify them
            events_to_process = list(self._pending_events)
            self._pending_events.clear()

            should_run_agent = wakeup_reason == "scheduled"  # always run on schedule
            terminal_event_found = None

            for event in events_to_process:
                event_type = event.get("event_type", "unknown")
                event_count += 1
                self._timeline.append({"type": "event", "event": event_type, "ts": str(workflow.now())})

                # Record the incoming event
                await workflow.execute_activity(
                    store_activity_record,
                    args=[run_id, "event", None, event],
                    start_to_close_timeout=timedelta(seconds=30),
                )

                # Check terminal events
                if event_type in TERMINAL_EVENTS:
                    terminal_event_found = event_type
                    should_run_agent = True
                    break

                # Classify: should this wake the agent?
                if not should_run_agent:
                    classification = await workflow.execute_activity(
                        classify_event_activity,
                        args=[event, self._memory_summary, supervisor_config],
                        start_to_close_timeout=timedelta(seconds=60),
                        retry_policy=RetryPolicy(maximum_attempts=2),
                    )
                    wake_decision = classification.get("should_wake", True)
                    reason = classification.get("reason", "")

                    await workflow.execute_activity(
                        store_activity_record,
                        args=[run_id, "wake_decision", None, {
                            "event_type": event_type,
                            "should_wake": wake_decision,
                            "reason": reason,
                        }],
                        start_to_close_timeout=timedelta(seconds=30),
                    )

                    if wake_decision:
                        should_run_agent = True

            # Record new instructions if any
            if self._extra_instructions:
                latest_instruction = self._extra_instructions[-1]
                await workflow.execute_activity(
                    store_activity_record,
                    args=[run_id, "instruction", None, {
                        "instruction": latest_instruction,
                        "message": "New instruction added to run context",
                    }],
                    start_to_close_timeout=timedelta(seconds=30),
                )
                should_run_agent = True

            # Compact memory every N events
            if event_count > 0 and event_count % HISTORY_COMPACT_THRESHOLD == 0:
                compacted = await workflow.execute_activity(
                    compact_memory_activity,
                    args=[run_id, self._memory_summary, self._timeline],
                    start_to_close_timeout=timedelta(seconds=60),
                )
                self._memory_summary = compacted.get("memory_summary", self._memory_summary)

            # Run main agent if needed
            if should_run_agent:
                await workflow.execute_activity(
                    update_run_status_activity,
                    args=[run_id, "active", None, self._memory_summary],
                    start_to_close_timeout=timedelta(seconds=30),
                )

                agent_result = await self._run_agent(
                    run_id, order_id, order_context, supervisor_config,
                    wakeup_reason,
                    terminal_event=terminal_event_found
                )
                self._memory_summary = agent_result.get("memory_summary", self._memory_summary)

                # Agent can suggest new wake interval
                if "wake_interval_minutes" in agent_result:
                    self._wake_interval_minutes = agent_result["wake_interval_minutes"]

                # If terminal event, exit after agent runs
                if terminal_event_found:
                    self._termination_reason = f"terminal_event:{terminal_event_found}"
                    break
            else:
                # No agent run needed, log sleep decision
                await workflow.execute_activity(
                    store_activity_record,
                    args=[run_id, "sleep_decision", None, {
                        "message": f"No important events, staying asleep. Next wakeup in {self._wake_interval_minutes}m",
                        "wakeup_reason": wakeup_reason,
                    }],
                    start_to_close_timeout=timedelta(seconds=30),
                )

        # Generate final summary
        final_output = await workflow.execute_activity(
            generate_final_summary_activity,
            args=[run_id, order_id, order_context, self._memory_summary, self._timeline, self._termination_reason, supervisor_config],
            start_to_close_timeout=timedelta(seconds=120),
            retry_policy=RetryPolicy(maximum_attempts=2),
        )

        await workflow.execute_activity(
            update_run_status_activity,
            args=[run_id, "completed", None, self._memory_summary],
            start_to_close_timeout=timedelta(seconds=30),
        )

        return final_output

    async def _run_agent(
        self, run_id, order_id, order_context, supervisor_config, trigger, terminal_event=None
    ) -> dict:
        return await workflow.execute_activity(
            run_agent_activity,
            args=[{
                "run_id": run_id,
                "order_id": order_id,
                "order_context": order_context,
                "supervisor_config": supervisor_config,
                "trigger": trigger,
                "memory_summary": self._memory_summary,
                "timeline": self._timeline[-15:],
                "extra_instructions": self._extra_instructions,
                "terminal_event": terminal_event,
            }],
            start_to_close_timeout=timedelta(seconds=180),
            retry_policy=RetryPolicy(maximum_attempts=2),
        )
