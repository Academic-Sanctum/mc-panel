"""按需核对 MC 实例的在线名单，不使用旧的控制台历史。"""
from __future__ import annotations

import asyncio
import re

from . import bridge, rcon
from .mcdr import manager
from .models import Server

_RCON_TIMEOUT = 1.5
_CONSOLE_TIMEOUT = 3.0
_LIST = re.compile(
    r"There are (\d+)(?: (?:of a max of|out of) |/)\d+ players online\s*:\s*(.*)", re.I
)
_LIST_ZH = re.compile(
    r"当前有\s*(\d+)\s*名玩家在线[，,]\s*最多(?:可容纳|允许|有)\s*\d+\s*名玩家\s*[：:]\s*(.*)"
)
_NAME = re.compile(r"\w{1,16}")
_inflight: dict[int, asyncio.Task[bool]] = {}


def parse_list(text: str) -> set[str] | None:
    """只有人数与完整名称列表相符时才使用。空集表示确实无人，None 表示无法确认。"""
    text = bridge.plain_text(text).removeprefix("System chat:").lstrip()
    match = _LIST.fullmatch(text) or _LIST_ZH.fullmatch(text)
    if not match:
        return None
    count, raw = match.groups()
    names = [part.strip() for part in re.split(r"[,，、]", raw)] if raw else []
    if not all(_NAME.fullmatch(name) for name in names):
        return None
    if len(names) != int(count) or len({name.casefold() for name in names}) != len(names):
        return None
    return set(names)


async def _query(server: Server) -> set[str]:
    if server.rcon_enabled and server.rcon_port and server.rcon_password:
        try:
            async with asyncio.timeout(_RCON_TIMEOUT):
                response = await rcon.query("127.0.0.1", server.rcon_port, server.rcon_password, "list")
            names = parse_list(response)
            if names is not None:
                return names
        except (rcon.RconError, OSError, EOFError, ValueError):
            pass  # RCON 尚未生效或不可用，改走控制台。

    # send_raw 可能在返回之前就收到回显。只订阅本次命令之后的新日志。
    queue = manager.subscribe(server.id)
    try:
        async with asyncio.timeout(_CONSOLE_TIMEOUT):
            await manager.send_raw(server.id, "list")
            while True:
                message = bridge.server_message(await queue.get())
                if message is not None and (names := parse_list(message)) is not None:
                    return names
    finally:
        manager.unsubscribe(server.id, queue)


async def _refresh(server: Server) -> bool:
    sid = server.id
    try:
        for _ in range(2):
            if not manager.is_running(sid):
                bridge.clear_presence(sid)
                return True
            version = bridge.presence_version(sid)
            names = await _query(server)
            # IPC 可能在同一批回显里又收到了退出或转服事件，不能用较旧名单覆盖。
            if version != bridge.presence_version(sid):
                continue
            if not manager.is_running(sid):
                bridge.clear_presence(sid)
                return True
            bridge.reconcile_online(sid, names)
            return True
    except (OSError, RuntimeError):
        pass  # 超时或托管连接异常时保留原事件状态，出图标记未确认。
    return False


async def refresh(server: Server) -> bool:
    """多个 QQ 群同时请求同一个实例时共用一次查询。"""
    task = _inflight.get(server.id)
    if task is None:
        task = asyncio.create_task(_refresh(server))
        _inflight[server.id] = task
        task.add_done_callback(lambda _: _inflight.pop(server.id, None))
    return await asyncio.shield(task)
