from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.models import Supervisor
from app.schemas.schemas import SupervisorCreate, SupervisorOut
import uuid

router = APIRouter()

DEFAULT_TEMPLATES = [
    {
        "id": "tmpl-standard",
        "name": "Standard Order Supervisor",
        "base_instruction": """You are a diligent order supervisor. Your job is to:
- Monitor the order lifecycle and proactively address issues
- Communicate clearly with the appropriate team when action is needed
- Keep the customer informed about significant changes
- Escalate urgent issues (payment failures, delivery problems) immediately
- Be conservative with customer communications - only message when truly necessary
- Document your reasoning in internal notes""",
        "available_actions": [
            "message_fulfillment_team",
            "message_payments_team",
            "message_logistics_team",
            "message_customer",
            "create_internal_note",
        ],
        "wake_up_interval_minutes": "60",
        "wake_aggressiveness": "moderate",
        "model": "claude-sonnet-4-20250514",
    },
    {
        "id": "tmpl-aggressive",
        "name": "High-Priority Order Supervisor",
        "base_instruction": """You are an aggressive order supervisor for VIP or high-value orders. Your job is to:
- Proactively monitor every event and respond immediately to any anomaly
- Escalate at the first sign of delay or payment issues
- Keep the customer updated at every major milestone
- Coordinate across all teams to ensure fastest possible resolution
- Prioritize speed over cost in all decisions
- Create detailed internal notes for every action taken""",
        "available_actions": [
            "message_fulfillment_team",
            "message_payments_team",
            "message_logistics_team",
            "message_customer",
            "create_internal_note",
        ],
        "wake_up_interval_minutes": "30",
        "wake_aggressiveness": "high",
        "model": "claude-sonnet-4-20250514",
    },
    {
        "id": "tmpl-passive",
        "name": "Passive Monitor (Low Touch)",
        "base_instruction": """You are a passive order monitor. Your job is to:
- Only intervene when there is a clear, urgent issue (payment failure, delivery failure)
- Avoid messaging customers unless absolutely necessary
- Let normal order events proceed without intervention
- Check in periodically and document status
- Escalate only in genuine emergencies""",
        "available_actions": [
            "message_fulfillment_team",
            "message_payments_team",
            "message_logistics_team",
            "message_customer",
            "create_internal_note",
        ],
        "wake_up_interval_minutes": "120",
        "wake_aggressiveness": "low",
        "model": "claude-sonnet-4-20250514",
    },
]


@router.get("", response_model=list[SupervisorOut])
async def list_supervisors(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Supervisor).order_by(Supervisor.created_at.desc()))
    supervisors = result.scalars().all()

    # Return DB supervisors + templates if DB is empty
    if not supervisors:
        return [SupervisorOut(**{**t, "created_at": __import__("datetime").datetime.utcnow()}) for t in DEFAULT_TEMPLATES]

    return supervisors


@router.get("/templates")
async def get_templates():
    return DEFAULT_TEMPLATES


@router.post("", response_model=SupervisorOut)
async def create_supervisor(data: SupervisorCreate, db: AsyncSession = Depends(get_db)):
    supervisor = Supervisor(
        id=str(uuid.uuid4()),
        **data.model_dump()
    )
    db.add(supervisor)
    await db.commit()
    await db.refresh(supervisor)
    return supervisor


@router.get("/{supervisor_id}", response_model=SupervisorOut)
async def get_supervisor(supervisor_id: str, db: AsyncSession = Depends(get_db)):
    # Check templates first
    for tmpl in DEFAULT_TEMPLATES:
        if tmpl["id"] == supervisor_id:
            return SupervisorOut(**{**tmpl, "created_at": __import__("datetime").datetime.utcnow()})

    result = await db.execute(select(Supervisor).where(Supervisor.id == supervisor_id))
    supervisor = result.scalar_one_or_none()
    if not supervisor:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    return supervisor
