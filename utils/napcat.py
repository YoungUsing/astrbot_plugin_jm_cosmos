"""通过 OneBot 上传至 NapCat，远端路径只交给 NapCat 读取。"""

import asyncio
import base64
from pathlib import Path, PureWindowsPath
from urllib.parse import quote
from uuid import uuid4

from astrbot.api import logger

_CHUNK_SIZE = 512 * 1024


async def _upload(bot, path: Path) -> str:
    size = path.stat().st_size
    if not size:
        raise ValueError("不能上传空文件")
    count = (size + _CHUNK_SIZE - 1) // _CHUNK_SIZE
    stream_id = uuid4().hex
    with path.open("rb") as source:
        for index in range(count):
            chunk = await asyncio.to_thread(source.read, _CHUNK_SIZE)
            if len(chunk) != min(_CHUNK_SIZE, size - index * _CHUNK_SIZE):
                raise OSError("上传期间文件长度发生变化")
            ack = await bot.call_action(
                "upload_file_stream",
                stream_id=stream_id,
                filename=stream_id + path.suffix,
                file_size=size,
                total_chunks=count,
                chunk_index=index,
                chunk_data=base64.b64encode(chunk).decode("ascii"),
                file_retention=600_000,
            )
            if (
                not isinstance(ack, dict)
                or ack.get("stream_id") != stream_id
                or ack.get("status") != "chunk_received"
                or ack.get("received_chunks") != index + 1
            ):
                raise RuntimeError(f"NapCat 未确认分块 {index + 1}/{count}")

    result = await bot.call_action(
        "upload_file_stream", stream_id=stream_id, is_complete=True
    )
    if (
        not isinstance(result, dict)
        or result.get("status") != "file_complete"
        or result.get("stream_id") != stream_id
        or result.get("file_size") != size
        or not result.get("file_path")
    ):
        raise RuntimeError("NapCat 未确认文件合并成功")
    # 两端可能使用不同操作系统，不能按 AstrBot 本机的路径规则转换。
    remote = result["file_path"]
    if remote.startswith("/"):
        return "file://" + quote(remote)
    windows = PureWindowsPath(remote)
    if not windows.is_absolute() or len(windows.drive) != 2:
        raise ValueError("NapCat 未返回本地绝对路径")
    return "file:///" + quote(windows.as_posix(), safe="/:")


async def send_stream_file(event, path: Path, summary: str, recall_delay: int) -> None:
    bot = event.bot
    group = event.get_group_id()
    if group:
        action, target = "send_group_msg", {"group_id": int(group)}
    else:
        action, target = "send_private_msg", {"user_id": int(event.get_sender_id())}
    uri = await _upload(bot, path)

    async def send(kind, data):
        response = await bot.call_action(
            action, **target, message=[{"type": kind, "data": data}]
        )
        if not isinstance(response, dict) or response.get("message_id") is None:
            raise RuntimeError("NapCat 未返回消息 ID")
        if recall_delay > 0:
            from .recall import _delayed_recall

            asyncio.create_task(
                _delayed_recall(bot, response["message_id"], recall_delay)
            )

    # 文件单独发送，确保撤回使用文件自己的消息 ID。超时后避免重复投递。
    try:
        await send("text", {"text": summary})
    except Exception as exc:
        logger.warning(f"下载摘要发送失败，继续发送文件: {exc}")
    await send("file", {"file": uri, "name": path.name})
