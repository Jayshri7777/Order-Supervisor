"""
Temporal Worker

Runs as a separate process, polls Temporal server for tasks,
and executes workflow code and activities.
"""

import asyncio
import logging
import os
from temporalio.client import Client
from temporalio.worker import Worker

from app.temporal.workflows.order_supervisor import OrderSupervisorWorkflow
from app.temporal.activities import (
    classify_event_activity,
    run_agent_activity,
    store_activity_record,
    generate_final_summary_activity,
    update_run_status_activity,
    compact_memory_activity,
)

TEMPORAL_HOST = os.getenv("TEMPORAL_HOST", "localhost:7233")
TASK_QUEUE = "order-supervisor"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    logger.info(f"Connecting to Temporal at {TEMPORAL_HOST}")
    client = await Client.connect(TEMPORAL_HOST)

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[OrderSupervisorWorkflow],
        activities=[
            classify_event_activity,
            run_agent_activity,
            store_activity_record,
            generate_final_summary_activity,
            update_run_status_activity,
            compact_memory_activity,
        ],
    )

    logger.info(f"Worker started on task queue: {TASK_QUEUE}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
