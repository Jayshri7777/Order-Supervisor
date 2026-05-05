"""
Temporal client service - used by FastAPI to start/signal workflows.
"""

import os
import json
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.service import RPCError

TEMPORAL_HOST = os.getenv("TEMPORAL_HOST", "localhost:7233")
TASK_QUEUE = "order-supervisor"

_client: Client | None = None


async def get_temporal_client() -> Client:
    global _client
    if _client is None:
        _client = await Client.connect(TEMPORAL_HOST)
    return _client


async def start_order_workflow(
    run_id: str,
    order_id: str,
    order_context: dict,
    supervisor_config: dict,
) -> tuple[str, str]:
    client = await get_temporal_client()
    workflow_id = f"order-{order_id}-run-{run_id}"

    from app.temporal.workflows.order_supervisor import OrderSupervisorWorkflow

    handle = await client.start_workflow(
        OrderSupervisorWorkflow.run,
        args=[{
            "run_id": run_id,
            "order_id": order_id,
            "order_context": order_context,
            "supervisor_config": supervisor_config,
        }],
        id=workflow_id,
        task_queue=TASK_QUEUE,
    )

    return workflow_id, handle.result_run_id


async def send_event_signal(workflow_id: str, event: dict) -> None:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    await handle.signal("order_event", json.dumps(event))


async def send_instruction_signal(workflow_id: str, instruction: str) -> None:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    await handle.signal("add_instruction", instruction)


async def send_interrupt_signal(workflow_id: str, reason: str) -> None:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    await handle.signal("interrupt_run", reason)


async def send_resume_signal(workflow_id: str) -> None:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    await handle.signal("resume_run")


async def send_terminate_signal(workflow_id: str, reason: str) -> None:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    await handle.signal("terminate_run", reason)


async def get_workflow_state(workflow_id: str) -> dict:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    try:
        state = await handle.query("get_state")
        return state
    except RPCError:
        return {}


async def get_workflow_status(workflow_id: str) -> str:
    client = await get_temporal_client()
    handle = client.get_workflow_handle(workflow_id)
    try:
        desc = await handle.describe()
        return desc.status.name if desc.status else "UNKNOWN"
    except RPCError:
        return "UNKNOWN"
