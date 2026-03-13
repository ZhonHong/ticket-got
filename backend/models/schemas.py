from __future__ import annotations

import enum
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
import uuid


class PlatformType(str, enum.Enum):
    KKTIX = "kktix"
    KHAM = "kham"
    TIXCRAFT = "tixcraft"
    TICKETPLUS = "ticketplus"


class TaskStatus(str, enum.Enum):
    IDLE = "idle"
    RUNNING = "running"
    WAITING = "waiting"
    SUCCESS = "success"
    FAILED = "failed"
    STOPPED = "stopped"


class AccountInfo(BaseModel):
    platform: PlatformType
    username: str
    password: str


class TaskConfig(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    platform: PlatformType
    event_url: str
    ticket_keyword: str = Field(description="票種/區域關鍵字，如 'VIP', 'A區', '搖滾區'")
    quantity: int = Field(default=1, ge=1, le=4)
    account: AccountInfo
    auto_retry: bool = True
    max_retry: int = 100
    retry_interval: float = 0.5
    scheduled_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.now)


class TaskState(BaseModel):
    task_id: str
    status: TaskStatus = TaskStatus.IDLE
    message: str = ""
    retry_count: int = 0
    captcha_attempts: int = 0
    last_updated: datetime = Field(default_factory=datetime.now)


class LogEntry(BaseModel):
    task_id: str
    timestamp: datetime = Field(default_factory=datetime.now)
    level: str = "info"
    message: str


class WSMessage(BaseModel):
    type: str
    payload: dict = {}
