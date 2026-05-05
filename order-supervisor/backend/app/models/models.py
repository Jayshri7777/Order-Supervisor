from sqlalchemy import Column, String, Text, DateTime, JSON, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.database import Base
import uuid
from datetime import datetime


def gen_uuid():
    return str(uuid.uuid4())


class Supervisor(Base):
    __tablename__ = "supervisors"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    base_instruction = Column(Text, nullable=False)
    available_actions = Column(JSON, default=list)
    wake_up_interval_minutes = Column(String, default="60")
    wake_aggressiveness = Column(String, default="moderate")  # low, moderate, high
    model = Column(String, default="claude-sonnet-4-20250514")
    created_at = Column(DateTime, default=datetime.utcnow)

    runs = relationship("Run", back_populates="supervisor")


class Run(Base):
    __tablename__ = "runs"

    id = Column(String, primary_key=True, default=gen_uuid)
    supervisor_id = Column(String, ForeignKey("supervisors.id"), nullable=False)
    order_id = Column(String, nullable=False)
    order_context = Column(JSON, default=dict)
    status = Column(String, default="active")  # active, sleeping, interrupted, terminated, completed
    temporal_workflow_id = Column(String, unique=True)
    temporal_run_id = Column(String)
    memory_summary = Column(Text, default="")
    next_wakeup_at = Column(DateTime, nullable=True)
    extra_instructions = Column(JSON, default=list)
    final_summary = Column(Text, nullable=True)
    final_actions = Column(JSON, nullable=True)
    final_learnings = Column(Text, nullable=True)
    final_feedback = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    supervisor = relationship("Supervisor", back_populates="runs")
    activities = relationship("Activity", back_populates="run", order_by="Activity.created_at")


class Activity(Base):
    __tablename__ = "activities"

    id = Column(String, primary_key=True, default=gen_uuid)
    run_id = Column(String, ForeignKey("runs.id"), nullable=False)
    activity_type = Column(String, nullable=False)
    # Types: event, wake_decision, sleep_decision, agent_action, instruction, final_output, agent_reasoning
    action_name = Column(String, nullable=True)
    content = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)

    run = relationship("Run", back_populates="activities")
