from sqlalchemy import Column, DateTime, Integer, String, Text
from app.core.database import Base
from app.models.identity import utcnow


class OperationalEvent(Base):
    __tablename__ = "operational_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(64), unique=True, nullable=False, index=True)
    event_type = Column(String(48), nullable=False, index=True)
    entity_id = Column(String(64), nullable=False, index=True)
    entity_version = Column(Integer, default=1, nullable=False)
    source = Column(String(64), nullable=False)
    payload_json = Column(Text, nullable=False)
    processing_status = Column(String(32), default="PENDING", nullable=False, index=True)  # PENDING, PROCESSED, DUPLICATE, FAILED, REPLAYED
    error_message = Column(Text, nullable=True)
    event_timestamp = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(64), unique=True, nullable=False, index=True)
    event_type = Column(String(48), nullable=False)
    entity_id = Column(String(64), nullable=False)
    result_summary = Column(Text, nullable=True)
    processed_at = Column(DateTime, default=utcnow, nullable=False)


class DeadLetterEvent(Base):
    __tablename__ = "dead_letter_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(64), unique=True, nullable=False, index=True)
    event_type = Column(String(48), nullable=True)
    source = Column(String(64), nullable=True)
    raw_payload = Column(Text, nullable=False)
    error_reason = Column(Text, nullable=False)
    status = Column(String(24), default="QUARANTINED", nullable=False)  # QUARANTINED, REPLAYED
    failed_at = Column(DateTime, default=utcnow, nullable=False)
    replayed_at = Column(DateTime, nullable=True)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_code = Column(String(32), unique=True, nullable=False, index=True)
    alert_type = Column(String(48), nullable=False, index=True)
    severity = Column(String(16), nullable=False, index=True)  # LOW, MEDIUM, HIGH, CRITICAL
    affected_entity_type = Column(String(32), nullable=False)
    affected_entity_id = Column(String(64), nullable=False)
    title = Column(String(160), nullable=False)
    reason = Column(Text, nullable=False)
    supporting_data_json = Column(Text, nullable=False, default="{}")
    recommended_action = Column(Text, nullable=False)
    assigned_role = Column(String(64), nullable=False)
    resolution_status = Column(String(24), default="OPEN", nullable=False, index=True)  # OPEN, ACKNOWLEDGED, RESOLVED
    resolved_by = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime, nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    status = Column(String(24), default="IDLE", nullable=False)
    issues_detected = Column(Integer, default=0, nullable=False)
    recommendations_generated = Column(Integer, default=0, nullable=False)
    summary = Column(Text, nullable=False)
    confidence = Column(String(16), default="HIGH", nullable=False)
    executed_at = Column(DateTime, default=utcnow, nullable=False, index=True)


class AgentRecommendation(Base):
    __tablename__ = "agent_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(64), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(64), nullable=False)
    recommendation_text = Column(Text, nullable=False)
    supporting_facts_json = Column(Text, nullable=False, default="{}")
    confidence = Column(String(16), default="HIGH", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_username = Column(String(64), nullable=False, index=True)
    actor_role = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False, index=True)
    entity_type = Column(String(48), nullable=False)
    entity_id = Column(String(64), nullable=False)
    details_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
