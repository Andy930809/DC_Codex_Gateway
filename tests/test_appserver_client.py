import asyncio
import json
from typing import Any

import pytest

from gateway.appserver_client import AppServerClient
from gateway.config import CodexSettings


class QueueReader:
    def __init__(self) -> None:
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()

    async def readline(self) -> bytes:
        return await self._queue.get()

    def feed_json(self, payload: dict[str, Any]) -> None:
        self._queue.put_nowait(json.dumps(payload).encode("utf-8") + b"\n")

    def feed_eof(self) -> None:
        self._queue.put_nowait(b"")


class CallbackWriter:
    def __init__(self, on_message: Any) -> None:
        self.on_message = on_message
        self.messages: list[dict[str, Any]] = []
        self.closed = False

    def write(self, data: bytes) -> None:
        text = data.decode("utf-8").strip()
        if not text:
            return
        payload = json.loads(text)
        self.messages.append(payload)
        self.on_message(payload)

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class FakeProcess:
    def __init__(self, on_message: Any) -> None:
        self.stdout = QueueReader()
        self.stderr = QueueReader()
        self.stdin = CallbackWriter(lambda payload: on_message(self, payload))
        self.returncode: int | None = None

    def terminate(self) -> None:
        self.returncode = 0
        self.stdout.feed_eof()
        self.stderr.feed_eof()

    def kill(self) -> None:
        self.returncode = -9
        self.stdout.feed_eof()
        self.stderr.feed_eof()

    async def wait(self) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


@pytest.mark.asyncio
async def test_start_performs_initialize_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    def on_message(process: FakeProcess, payload: dict[str, Any]) -> None:
        if payload["method"] == "initialize":
            process.stdout.feed_json({"id": payload["id"], "result": {"userAgent": "codex-test"}})

    fake_process = FakeProcess(on_message)

    async def fake_create_subprocess_exec(*_args: Any, **_kwargs: Any) -> FakeProcess:
        return fake_process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    client = AppServerClient(CodexSettings())
    await client.start()

    assert client.initialized is True
    assert client.initialize_response == {"userAgent": "codex-test"}
    assert fake_process.stdin.messages[0]["method"] == "initialize"
    assert fake_process.stdin.messages[1] == {"method": "initialized"}

    await client.stop()


@pytest.mark.asyncio
async def test_thread_start_dispatches_notifications_and_server_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def on_message(process: FakeProcess, payload: dict[str, Any]) -> None:
        method = payload.get("method")
        if method == "initialize":
            process.stdout.feed_json({"id": payload["id"], "result": {"userAgent": "codex-test"}})
            return
        if method == "thread/start":
            process.stdout.feed_json(
                {
                    "id": payload["id"],
                    "result": {
                        "thread": {"id": "thr_123"},
                        "model": "gpt-5",
                        "modelProvider": "openai",
                        "serviceTier": None,
                        "cwd": "D:/Github/codex",
                        "approvalPolicy": "never",
                        "sandbox": {"mode": "workspace-write"},
                        "reasoningEffort": None,
                    },
                }
            )
            process.stdout.feed_json(
                {"method": "thread/started", "params": {"thread": {"id": "thr_123"}}}
            )
            process.stdout.feed_json(
                {
                    "id": "req-1",
                    "method": "item/commandExecution/requestApproval",
                    "params": {
                        "threadId": "thr_123",
                        "turnId": "turn_123",
                        "itemId": "item_123",
                        "command": "git status",
                    },
                }
            )

    fake_process = FakeProcess(on_message)

    async def fake_create_subprocess_exec(*_args: Any, **_kwargs: Any) -> FakeProcess:
        return fake_process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    client = AppServerClient(CodexSettings())
    await client.start()

    result = await client.thread_start(cwd="D:/Github/codex")
    notification = await asyncio.wait_for(client.notification_queue.get(), timeout=1)
    server_request = await asyncio.wait_for(client.server_request_queue.get(), timeout=1)

    assert result["thread"]["id"] == "thr_123"
    assert notification["method"] == "thread/started"
    assert server_request["method"] == "item/commandExecution/requestApproval"

    await client.respond_server_request("req-1", {"decision": "allow_once"})
    assert fake_process.stdin.messages[-1] == {
        "id": "req-1",
        "result": {"decision": "allow_once"},
    }

    await client.stop()
