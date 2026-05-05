from pydantic import BaseModel
from typing import Optional, List, Any, Dict
from datetime import datetime


class SupervisorCreate(BaseModel):
    name: str
    base_instruction: str
    available_actions: List[str] = [
        "message_fulfillment_team",
        "message_payments_team",
        "message_logistics_team",
        "message_customer",
        "create_internal_note",
    ]
    wake_up_interval_minutes: str = "60"
    wake_aggressiveness: str = "moderate"
    model: str = "claude-sonnet-4-20250514"


class SupervisorOut(BaseModel):
    id: str
    name: str
    base_instruction: str
    available_actions: List[str]
    wake_up_interval_minutes: str
    wake_aggressiveness: str
    model: str
    created_at: datetime

    class Config:
        from_attributes = True


class RunCreate(BaseModel):
    supervisor_id: str
    order_id: str
    order_context: Dict[str, Any] = {}


class ActivityOut(BaseModel):
    id: str
    run_id: str
    activity_type: str
    action_name: Optional[str]
    content: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


class RunOut(BaseModel):
    id: str
    supervisor_id: str
    order_id: str
    order_context: Dict[str, Any]
    status: str
    temporal_workflow_id: Optional[str]
    memory_summary: str
    next_wakeup_at: Optional[datetime]
    extra_instructions: List[str]
    final_summary: Optional[str]
    final_actions: Optional[List[Any]]
    final_learnings: Optional[str]
    final_feedback: Optional[str]
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
    activities: List[ActivityOut] = []

    class Config:
        from_attributes = True


class InjectEventRequest(BaseModel):
    event_type: str
    payload: Dict[str, Any] = {}


class AddInstructionRequest(BaseModel):
    instruction: str


class InterruptRequest(BaseModel):
    reason: str = "manual_interrupt"
