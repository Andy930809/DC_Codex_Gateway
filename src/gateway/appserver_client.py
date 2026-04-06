"""Async JSON-RPC client for `codex app-server` over stdio."""

from __future__ import annotations

import asyncio
from asyncio.subprocess import PIPE
from collections.abc import Awaitable, Callable
from contextlib import suppress
import inspect
import json
import logging
from pathlib import Path
from typing import Any

from .config import CodexSettings


LOGGER = logging.getLogger(__name__)

RequestId = int | str
NotificationHandler = Callable[[str, dict[str, Any]], Awaitable[None] | None]
ServerRequestHandler = Callable[[RequestId, str, dict[str, Any]], Awaitable[None] | None]


class AppServerClientError(RuntimeError):
    """Base error for app-server client failures."""


class AppServerNotRunningError(AppServerClientError):
    """Raised when the subprocess is not running."""


class JSONRPCError(AppServerClientError):
    """Raised when the app-server returns a JSON-RPC error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data


class AppServerClient:
    """Thin async client for the Codex app-server JSONL protocol."""

    def __init__(self, settings: CodexSettings) -> None:
        self.settings = settings
        self.process: asyncio.subprocess.Process | None = None
        self.initialize_response: dict[str, Any] | None = None
        self.initialized = False
        self.notification_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.server_request_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._next_request_id = 0
        self._pending_responses: dict[RequestId, asyncio.Future[Any]] = {}
        self._notification_handlers: list[NotificationHandler] = []
        self._server_request_handlers: list[ServerRequestHandler] = []
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._write_lock = asyncio.Lock()

    async def __aenter__(self) -> "AppServerClient":
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    def add_notification_handler(self, handler: NotificationHandler) -> None:
        self._notification_handlers.append(handler)

    def add_server_request_handler(self, handler: ServerRequestHandler) -> None:
        self._server_request_handlers.append(handler)

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            return

        self.process = await asyncio.create_subprocess_exec(
            *self.settings.command(),
            stdin=PIPE,
            stdout=PIPE,
            stderr=PIPE,
        )
        if self.process.stdin is None or self.process.stdout is None:
            raise AppServerClientError("codex app-server stdio pipes are unavailable")

        self._reader_task = asyncio.create_task(self._read_stdout_loop())
        if self.process.stderr is not None:
            self._stderr_task = asyncio.create_task(self._read_stderr_loop())

        try:
            await asyncio.wait_for(
                self._perform_initialize_handshake(),
                timeout=self.settings.startup_timeout_seconds,
            )
        except Exception:
            await self.stop()
            raise

    async def stop(self) -> None:
        self.initialized = False
        self.initialize_response = None

        if self.process and self.process.stdin is not None:
            with suppress(Exception):
                self.process.stdin.close()

        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=3)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()

        for task in (self._reader_task, self._stderr_task):
            if task is None:
                continue
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

        self._reader_task = None
        self._stderr_task = None
        self._fail_pending(AppServerNotRunningError("codex app-server stopped"))
        self.process = None

    async def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self._ensure_request_allowed(method)
        request_id = self._allocate_request_id()
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending_responses[request_id] = future
        payload: dict[str, Any] = {"id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        await self._write_message(payload)
        try:
            return await asyncio.wait_for(future, timeout=self.settings.request_timeout_seconds)
        except asyncio.TimeoutError as exc:
            self._pending_responses.pop(request_id, None)
            raise AppServerClientError(f"Timed out waiting for {method}") from exc

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"method": method}
        if params is not None:
            payload["params"] = params
        await self._write_message(payload)

    async def respond_server_request(self, request_id: RequestId, payload: dict[str, Any]) -> None:
        await self._write_message({"id": request_id, "result": payload})

    async def thread_start(self, cwd: str | Path | None = None, **kwargs: Any) -> dict[str, Any]:
        params = {
            "experimentalRawEvents": False,
            "persistExtendedHistory": True,
        }
        if cwd is not None:
            params["cwd"] = str(cwd)
        params.update(kwargs)
        return self._as_mapping(await self.request("thread/start", params), "thread/start")

    async def thread_resume(self, thread_id: str, **kwargs: Any) -> dict[str, Any]:
        params = {"threadId": thread_id, "persistExtendedHistory": True}
        params.update(kwargs)
        return self._as_mapping(await self.request("thread/resume", params), "thread/resume")

    async def thread_fork(self, thread_id: str, **kwargs: Any) -> dict[str, Any]:
        params = {"threadId": thread_id, "persistExtendedHistory": True}
        params.update(kwargs)
        return self._as_mapping(await self.request("thread/fork", params), "thread/fork")

    async def thread_list(self, **kwargs: Any) -> dict[str, Any]:
        return self._as_mapping(await self.request("thread/list", kwargs), "thread/list")

    async def turn_start(
        self,
        thread_id: str,
        input_items: list[dict[str, Any]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        params = {"threadId": thread_id, "input": input_items}
        params.update(kwargs)
        return self._as_mapping(await self.request("turn/start", params), "turn/start")

    async def turn_interrupt(self, thread_id: str, turn_id: str) -> dict[str, Any]:
        params = {"threadId": thread_id, "turnId": turn_id}
        return self._as_mapping(await self.request("turn/interrupt", params), "turn/interrupt")

    @staticmethod
    def make_text_input(text: str) -> dict[str, Any]:
        return {"type": "text", "text": text, "text_elements": []}

    async def _perform_initialize_handshake(self) -> None:
        params = {
            "clientInfo": {
                "name": self.settings.client_name,
                "title": self.settings.client_title,
                "version": self.settings.client_version,
            },
            "capabilities": {
                "experimentalApi": self.settings.experimental_api,
                "optOutNotificationMethods": list(self.settings.opt_out_notification_methods),
            },
        }
        response = await self.request("initialize", params)
        self.initialize_response = self._as_mapping(response, "initialize")
        self.initialized = True
        await self.notify("initialized")

    def _ensure_request_allowed(self, method: str) -> None:
        if self.process is None or self.process.returncode is not None:
            raise AppServerNotRunningError("codex app-server is not running")
        if method != "initialize" and not self.initialized:
            raise AppServerClientError(f"{method} requires an initialized connection")

    def _allocate_request_id(self) -> int:
        self._next_request_id += 1
        return self._next_request_id

    async def _read_stdout_loop(self) -> None:
        assert self.process is not None and self.process.stdout is not None
        try:
            while True:
                line = await self.process.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8").strip()
                if not text:
                    continue
                message = json.loads(text)
                await self._dispatch_message(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Failed to read app-server stdout")
            raise
        finally:
            self._fail_pending(AppServerNotRunningError("codex app-server connection closed"))

    async def _read_stderr_loop(self) -> None:
        assert self.process is not None and self.process.stderr is not None
        try:
            while True:
                line = await self.process.stderr.readline()
                if not line:
                    break
                LOGGER.debug("app-server stderr: %s", line.decode("utf-8", errors="replace").rstrip())
        except asyncio.CancelledError:
            raise

    async def _dispatch_message(self, message: dict[str, Any]) -> None:
        if "method" in message and "id" in message:
            await self._handle_server_request(message)
            return
        if "method" in message:
            await self._handle_notification(message)
            return
        if "id" in message:
            self._handle_response(message)
            return
        LOGGER.warning("Ignoring malformed app-server message: %s", message)

    def _handle_response(self, message: dict[str, Any]) -> None:
        request_id = message.get("id")
        future = self._pending_responses.pop(request_id, None)
        if future is None:
            LOGGER.debug("Ignoring response for unknown request id %s", request_id)
            return
        if "error" in message:
            error = message["error"] or {}
            future.set_exception(
                JSONRPCError(
                    int(error.get("code", -32000)),
                    str(error.get("message", "Unknown JSON-RPC error")),
                    error.get("data"),
                )
            )
            return
        future.set_result(message.get("result"))

    async def _handle_notification(self, message: dict[str, Any]) -> None:
        method = str(message["method"])
        params = self._as_mapping(message.get("params", {}), f"notification {method}")
        entry = {"method": method, "params": params}
        await self.notification_queue.put(entry)
        await self._run_notification_handlers(method, params)

    async def _handle_server_request(self, message: dict[str, Any]) -> None:
        request_id = message["id"]
        method = str(message["method"])
        params = self._as_mapping(message.get("params", {}), f"server request {method}")
        entry = {"id": request_id, "method": method, "params": params}
        await self.server_request_queue.put(entry)
        for handler in list(self._server_request_handlers):
            result = handler(request_id, method, params)
            if inspect.isawaitable(result):
                await result

    async def _run_notification_handlers(self, method: str, params: dict[str, Any]) -> None:
        for handler in list(self._notification_handlers):
            result = handler(method, params)
            if inspect.isawaitable(result):
                await result

    async def _write_message(self, message: dict[str, Any]) -> None:
        if self.process is None or self.process.stdin is None or self.process.returncode is not None:
            raise AppServerNotRunningError("codex app-server is not running")
        payload = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        async with self._write_lock:
            self.process.stdin.write(payload + b"\n")
            await self.process.stdin.drain()

    def _fail_pending(self, error: Exception) -> None:
        for future in self._pending_responses.values():
            if not future.done():
                future.set_exception(error)
        self._pending_responses.clear()

    @staticmethod
    def _as_mapping(value: Any, name: str) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return value
        raise AppServerClientError(f"{name} payload is not an object")
