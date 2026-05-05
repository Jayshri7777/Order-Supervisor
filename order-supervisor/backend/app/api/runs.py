from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db.database import get_db
from app.models.models import Run, Activity, Supervisor
from app.schemas.schemas import (
    RunCreate, RunOut, ActivityOut,
    InjectEventRequest, AddInstructionRequest, InterruptRequest
)
from app.services import temporal_client
from app.api.supervisors import DEFAULT_TEMPLATES
import uuid
from datetime import datetime

router = APIRouter()


def get_supervisor_config(supervisor_id: str, db_supervisor) -> dict:
    """Get supervisor config from DB or templates."""
    if db_supervisor:
        return {
            "name": db_supervisor.name,
            "base_instruction": db_supervisor.base_instruction,
            "available_actions": db_supervisor.available_actions,
            "wake_up_interval_minutes": db_supervisor.wake_up_interval_minutes,
            "wake_aggressiveness": db_supervisor.wake_aggressiveness,
            "model": db_supervisor.model,
        }
    for tmpl in DEFAULT_TEMPLATES:
        if tmpl["id"] == supervisor_id:
            return tmpl
    return {}


@router.post("", response_model=RunOut)
async def create_run(data: RunCreate, db: AsyncSession = Depends(get_db)):
    # Fetch supervisor config
    result = await db.execute(select(Supervisor).where(Supervisor.id == data.supervisor_id))
    db_supervisor = result.scalar_one_or_none()
    supervisor_config = get_supervisor_config(data.supervisor_id, db_supervisor)

    if not supervisor_config:
        raise HTTPException(status_code=404, detail="Supervisor not found")

    run_id = str(uuid.uuid4())

    # Create run in DB first
    run = Run(
        id=run_id,
        supervisor_id=data.supervisor_id,
        order_id=data.order_id,
        order_context=data.order_context,
        status="starting",
        memory_summary="",
        extra_instructions=[],
    )
    db.add(run)
    await db.commit()

    # Start Temporal workflow
    try:
        workflow_id, run_id_temporal = await temporal_client.start_order_workflow(
            run_id=run_id,
            order_id=data.order_id,
            order_context=data.order_context,
            supervisor_config=supervisor_config,
        )
        run.temporal_workflow_id = workflow_id
        run.temporal_run_id = run_id_temporal
        run.status = "active"
        await db.commit()
    except Exception as e:
        run.status = "error"
        run.memory_summary = f"Failed to start workflow: {str(e)}"
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to start Temporal workflow: {str(e)}")

    await db.refresh(run)
    # Load activities
    result = await db.execute(
        select(Run).options(selectinload(Run.activities)).where(Run.id == run_id)
    )
    run = result.scalar_one()
    return run


@router.get("", response_model=list[RunOut])
async def list_runs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Run)
        .options(selectinload(Run.activities))
        .order_by(Run.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{run_id}", response_model=RunOut)
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Run).options(selectinload(Run.activities)).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.post("/{run_id}/events")
async def inject_event(run_id: str, data: InjectEventRequest, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    if run.status in ("completed", "terminated"):
        raise HTTPException(status_code=400, detail=f"Run is {run.status}, cannot inject events")

    event = {
        "event_type": data.event_type,
        "payload": data.payload,
        "injected_at": datetime.utcnow().isoformat(),
    }

    try:
        await temporal_client.send_event_signal(run.temporal_workflow_id, event)
        return {"success": True, "message": f"Event '{data.event_type}' sent to workflow"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send signal: {str(e)}")


@router.post("/{run_id}/instructions")
async def add_instruction(run_id: str, data: AddInstructionRequest, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    if run.status in ("completed", "terminated"):
        raise HTTPException(status_code=400, detail=f"Run is {run.status}")

    # Update DB
    instructions = list(run.extra_instructions or [])
    instructions.append(data.instruction)
    run.extra_instructions = instructions
    run.updated_at = datetime.utcnow()
    await db.commit()

    # Signal workflow
    try:
        await temporal_client.send_instruction_signal(run.temporal_workflow_id, data.instruction)
        return {"success": True, "message": "Instruction added to run"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send instruction: {str(e)}")


@router.post("/{run_id}/interrupt")
async def interrupt_run(run_id: str, data: InterruptRequest, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    try:
        await temporal_client.send_interrupt_signal(run.temporal_workflow_id, data.reason)
        run.status = "interrupted"
        run.updated_at = datetime.utcnow()
        await db.commit()
        return {"success": True, "message": "Run interrupted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{run_id}/resume")
async def resume_run(run_id: str, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    try:
        await temporal_client.send_resume_signal(run.temporal_workflow_id)
        run.status = "active"
        run.updated_at = datetime.utcnow()
        await db.commit()
        return {"success": True, "message": "Run resumed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{run_id}/terminate")
async def terminate_run(run_id: str, data: InterruptRequest, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    try:
        await temporal_client.send_terminate_signal(run.temporal_workflow_id, data.reason)
        run.status = "terminated"
        run.updated_at = datetime.utcnow()
        run.completed_at = datetime.utcnow()
        await db.commit()
        return {"success": True, "message": "Run terminated"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{run_id}/workflow-state")
async def get_workflow_state(run_id: str, db: AsyncSession = Depends(get_db)):
    run = await _get_run(run_id, db)
    try:
        state = await temporal_client.get_workflow_state(run.temporal_workflow_id)
        status = await temporal_client.get_workflow_status(run.temporal_workflow_id)
        return {"state": state, "temporal_status": status}
    except Exception as e:
        return {"state": {}, "temporal_status": "UNKNOWN", "error": str(e)}


async def _get_run(run_id: str, db: AsyncSession) -> Run:
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
