from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from models.schemas import TaskConfig, TaskState, TaskStatus, WSMessage, PlatformType
from platforms import get_platform
from platforms.base import BasePlatform
from core.browser import browser_manager
from api.websocket import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter()

tasks: dict[str, TaskConfig] = {}
task_states: dict[str, TaskState] = {}
running_platforms: dict[str, BasePlatform] = {}
running_tasks: dict[str, asyncio.Task] = {}
task_preopened: set[str] = set()  # task_id opened via 開啟網站 for manual OAuth login
scheduler_task: asyncio.Task | None = None


async def _run_task(task_id: str, skip_login: bool = False) -> None:
    """Internal: execute a task (used by start_task and scheduler)."""
    if task_id not in tasks:
        return
    if task_id in running_tasks and not running_tasks[task_id].done():
        return

    config = tasks[task_id]
    platform = get_platform(config.platform)

    async def status_callback(status: str, message: str):
        state = task_states.get(task_id, TaskState(task_id=task_id))
        state.status = status
        state.message = message
        state.last_updated = datetime.now()
        if status == TaskStatus.WAITING:
            state.retry_count = platform.retry_engine.attempt_count
        task_states[task_id] = state
        await ws_manager.send_to_task(task_id, {
            "type": "status_update",
            "payload": state.model_dump(mode="json"),
        })

    async def log_callback(tid: str, level: str, message: str):
        await ws_manager.send_to_task(task_id, {
            "type": "log",
            "payload": {
                "task_id": tid,
                "level": level,
                "message": message,
                "timestamp": datetime.now().isoformat(),
            },
        })

    platform.set_callbacks(status_callback, log_callback)
    running_platforms[task_id] = platform

    async def run_task():
        try:
            await platform.run(config, skip_login=skip_login)
        except asyncio.CancelledError:
            logger.info("Task %s was cancelled", task_id)
        except Exception as e:
            logger.error("Task %s error: %s", task_id, e)
            await status_callback(TaskStatus.FAILED, str(e))

    async_task = asyncio.create_task(run_task())
    running_tasks[task_id] = async_task


async def scheduler_loop() -> None:
    """
    排程任務需由使用者點擊「開始」先完成登入，登入後會在頁面等待排程時間，
    時間到才轉導至購票頁面。此 loop 保留供未來擴充（如：定時檢查等）。
    """
    while True:
        try:
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.exception("Scheduler error: %s", e)


def start_scheduler() -> None:
    """Start the background scheduler (call from app lifespan)."""
    global scheduler_task
    if scheduler_task is None or scheduler_task.done():
        scheduler_task = asyncio.create_task(scheduler_loop())
        logger.info("Scheduler started")


async def stop_scheduler() -> None:
    """Stop the scheduler (call on shutdown)."""
    global scheduler_task
    if scheduler_task and not scheduler_task.done():
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


@router.get("/api/platforms")
async def list_platforms():
    return [
        {"id": "kktix", "name": "KKTIX", "url": "https://kktix.com"},
        {"id": "kham", "name": "寬宏售票", "url": "https://www.kham.com.tw"},
        {"id": "tixcraft", "name": "拓元售票", "url": "https://tixcraft.com"},
        {"id": "ticketplus", "name": "Ticket Plus", "url": "https://ticketplus.com.tw"},
    ]


@router.get("/api/tasks")
async def list_tasks():
    result = []
    for tid, config in tasks.items():
        state = task_states.get(tid, TaskState(task_id=tid))
        result.append({
            "config": config.model_dump(mode="json"),
            "state": state.model_dump(mode="json"),
        })
    return result


@router.post("/api/tasks")
async def create_task(config: TaskConfig):
    tasks[config.id] = config
    task_states[config.id] = TaskState(task_id=config.id)
    await ws_manager.broadcast({
        "type": "task_created",
        "payload": {
            "task_id": config.id,
            "config": config.model_dump(mode="json"),
        },
    })
    return {"task_id": config.id, "status": "created"}


@router.post("/api/tasks/{task_id}/open-site")
async def open_site(task_id: str):
    """Open browser to platform login page for manual OAuth login."""
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    if task_id in running_tasks and not running_tasks[task_id].done():
        raise HTTPException(status_code=400, detail="Task already running")

    config = tasks[task_id]
    platform = get_platform(config.platform)

    page = await browser_manager.new_page(task_id)
    # Ticket Plus: use event_url when available (會員登入 visible there)
    if config.platform == PlatformType.TICKETPLUS and config.event_url:
        login_url = config.event_url
    else:
        login_url = getattr(platform, "LOGIN_URL", None) or getattr(
            platform, "HOME_URL", getattr(platform, "BASE_URL", "")
        )
    if not login_url:
        login_url = config.event_url or "https://"
    await page.goto(login_url, wait_until="domcontentloaded")
    task_preopened.add(task_id)

    return {"task_id": task_id, "status": "opened", "url": login_url}


@router.post("/api/tasks/{task_id}/start")
async def start_task(task_id: str):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    if task_id in running_tasks and not running_tasks[task_id].done():
        raise HTTPException(status_code=400, detail="Task already running")

    skip_login = task_id in task_preopened
    if skip_login:
        task_preopened.discard(task_id)
    await _run_task(task_id, skip_login=skip_login)
    return {"task_id": task_id, "status": "started"}


@router.post("/api/tasks/{task_id}/stop")
async def stop_task(task_id: str):
    if task_id in running_platforms:
        await running_platforms[task_id].stop()
    if task_id in running_tasks and not running_tasks[task_id].done():
        running_tasks[task_id].cancel()
    return {"task_id": task_id, "status": "stopped"}


@router.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str):
    if task_id in running_tasks and not running_tasks[task_id].done():
        await stop_task(task_id)

    tasks.pop(task_id, None)
    task_states.pop(task_id, None)
    running_platforms.pop(task_id, None)
    running_tasks.pop(task_id, None)
    task_preopened.discard(task_id)

    await browser_manager.close_page(task_id)

    return {"task_id": task_id, "status": "deleted"}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket, "global")
    try:
        while True:
            data = await websocket.receive_json()
            msg = WSMessage(**data)
            if msg.type == "subscribe":
                task_id = msg.payload.get("task_id", "global")
                ws_manager.subscribe(websocket, task_id)
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
