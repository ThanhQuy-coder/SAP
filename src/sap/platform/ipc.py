"""Pure-Python Single-Instance IPC bridge (loopback TCP + per-user HMAC token, zero QtNetwork)."""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import secrets
import socket
import threading
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from sap.application.settings_service import default_app_data_dir

_MAX_PAYLOAD_BYTES = 65_536


def default_ipc_path() -> Path:
    """Return path to per-user Single-Instance IPC descriptor file."""
    return default_app_data_dir() / "run" / "ipc.json"


class SingleInstanceBridge:
    """Lightweight authenticated loopback IPC allowing CLI invocations to reuse a running shell."""

    def __init__(self, ipc_path: Path | None = None) -> None:
        self._ipc_path = (ipc_path or default_ipc_path()).resolve()
        self._token = secrets.token_hex(32)
        self._server_sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._callback: Callable[[str | None, list[Path]], None] | None = None

    @property
    def ipc_path(self) -> Path:
        """Return configured IPC descriptor file path."""
        return self._ipc_path

    def try_send_to_existing(
        self,
        *,
        app_id: str | None = None,
        file_paths: Sequence[Path] = (),
        timeout_s: float = 0.6,
    ) -> bool:
        """Forward CLI target app/files to an existing SAP instance, returning True if accepted."""
        if not self._ipc_path.is_file():
            return False
        try:
            info = json.loads(self._ipc_path.read_text(encoding="utf-8"))
            port = int(info["port"])
            token = str(info["token"])
            if not (1 <= port <= 65535) or not token:
                self._remove_stale_descriptor()
                return False
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            self._remove_stale_descriptor()
            return False

        payload = json.dumps(
            {
                "token": token,
                "app": app_id,
                "files": [str(Path(p).resolve()) for p in file_paths],
            },
            ensure_ascii=False,
        ).encode("utf-8")

        try:
            with socket.create_connection(("127.0.0.1", port), timeout=timeout_s) as conn:
                conn.settimeout(timeout_s)
                conn.sendall(payload + b"\n")
                ack = conn.recv(16).strip()
                return ack == b"OK"
        except OSError:
            self._remove_stale_descriptor()
            return False

    def start_server(self, on_request: Callable[[str | None, list[Path]], None]) -> int:
        """Bind loopback socket, write authenticated descriptor, and return bound port."""
        self.stop()
        self._callback = on_request
        self._stop_event.clear()

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(8)
        sock.settimeout(0.3)
        port = int(sock.getsockname()[1])
        self._server_sock = sock

        self._write_descriptor(port)
        self._thread = threading.Thread(
            target=self._serve_loop,
            name="sap-single-instance-ipc",
            daemon=True,
        )
        self._thread.start()
        return port

    def stop(self) -> None:
        """Shutdown IPC listener thread and clean up descriptor file."""
        self._stop_event.set()
        sock = self._server_sock
        self._server_sock = None
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.close()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        self._remove_stale_descriptor()

    def _serve_loop(self) -> None:
        sock = self._server_sock
        if sock is None:
            return
        while not self._stop_event.is_set():
            try:
                conn, _addr = sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                self._handle_client(conn)

    def _handle_client(self, conn: socket.socket) -> None:
        conn.settimeout(0.5)
        chunks: list[bytes] = []
        total = 0
        while total < _MAX_PAYLOAD_BYTES:
            try:
                part = conn.recv(4096)
            except OSError:
                return
            if not part:
                break
            chunks.append(part)
            total += len(part)
            if b"\n" in part:
                break

        raw = b"".join(chunks).split(b"\n", 1)[0]
        if not raw:
            return
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return

        supplied = str(data.get("token", ""))
        if not hmac.compare_digest(supplied, self._token):
            return

        raw_app = data.get("app")
        app_id = str(raw_app) if isinstance(raw_app, str) and raw_app else None
        raw_files = data.get("files", [])
        files = [Path(str(x)) for x in raw_files[:50]] if isinstance(raw_files, list) else []

        try:
            conn.sendall(b"OK\n")
        except OSError:
            return

        cb = self._callback
        if cb is not None:
            cb(app_id, files)

    def _write_descriptor(self, port: int) -> None:
        self._ipc_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._ipc_path.parent / f".ipc.{uuid.uuid4().hex}.tmp"
        try:
            payload = json.dumps({"port": port, "token": self._token, "pid": os.getpid()})
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, self._ipc_path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def _remove_stale_descriptor(self) -> None:
        with contextlib.suppress(OSError):
            if self._ipc_path.is_file():
                self._ipc_path.unlink(missing_ok=True)
