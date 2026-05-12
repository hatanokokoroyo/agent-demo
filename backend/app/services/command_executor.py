from __future__ import annotations

import asyncio
import json
import os
import shlex
import signal
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.settings import Settings
from app.models import CommandExecution, ConfirmationRequest, Session
from app.schemas.history import CommandExecutionRead
from app.services.command_guard import CommandGuard
from app.services.session_service import SessionNotFoundError


class CommandExecutionError(Exception):
    pass


@dataclass(slots=True)
class CommandRunResult:
    stdout: str
    stderr: str
    exit_code: int | None
    timed_out: bool
    truncated: bool
    duration_ms: int
    meta: dict[str, object] | None


@dataclass(slots=True)
class StreamCapture:
    data: bytearray
    exceeded: bool = False


class CommandExecutor:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession], settings: Settings) -> None:
        self.session_maker = session_maker
        self.settings = settings
        self.guard = CommandGuard()

    async def execute(self, session_id: str, command: str, confirmation_id: str | None) -> CommandExecutionRead:
        assessment = self.guard.assess(command)
        if assessment.blocked_reason:
            raise CommandExecutionError(assessment.blocked_reason)

        async with self.session_maker() as db_session:
            session_record = await self._require_session(db_session, session_id)
            confirmation = None
            if confirmation_id is not None:
                confirmation = await self._load_confirmation(db_session, confirmation_id)

            cwd_before = self._resolve_cwd(session_record.working_directory)
            env_before = self._build_environment(session_record.environment_json)
            run_result = await self._run_command(command, cwd_before, env_before)

            cwd_after = cwd_before
            if run_result.meta is not None:
                meta_cwd = run_result.meta.get("cwd")
                if isinstance(meta_cwd, str) and meta_cwd:
                    cwd_after = self._resolve_cwd(meta_cwd)
                    session_record.working_directory = cwd_after

                meta_env = run_result.meta.get("env")
                if isinstance(meta_env, dict):
                    session_record.environment_json = {
                        str(key): str(value)
                        for key, value in meta_env.items()
                    }

            execution = CommandExecution(
                confirmation_request_id=confirmation.id if confirmation is not None else None,
                session_id=session_record.id,
                command=command,
                cwd_before=cwd_before,
                cwd_after=cwd_after,
                stdout=run_result.stdout,
                stderr=run_result.stderr,
                exit_code=run_result.exit_code,
                timed_out=run_result.timed_out,
                truncated=run_result.truncated,
                duration_ms=run_result.duration_ms,
            )
            db_session.add(execution)

            if confirmation is not None:
                if run_result.timed_out or run_result.truncated or run_result.exit_code not in (0, None):
                    confirmation.status = "failed"
                else:
                    confirmation.status = "executed"

            await db_session.commit()
            await db_session.refresh(execution)
            return CommandExecutionRead.model_validate(execution)

    async def _require_session(self, db_session: AsyncSession, session_id: str) -> Session:
        statement = select(Session).where(Session.id == session_id)
        result = await db_session.execute(statement)
        session_record = result.scalar_one_or_none()
        if session_record is None:
            raise SessionNotFoundError(session_id)
        return session_record

    async def _load_confirmation(
        self,
        db_session: AsyncSession,
        confirmation_id: str,
    ) -> ConfirmationRequest | None:
        statement = select(ConfirmationRequest).where(ConfirmationRequest.id == confirmation_id)
        result = await db_session.execute(statement)
        return result.scalar_one_or_none()

    def _resolve_cwd(self, value: str) -> str:
        path = Path(value)
        if path.exists() and path.is_dir():
            return str(path)
        return str(self.settings.workspace_root)

    def _build_environment(self, persisted_env: dict[str, object]) -> dict[str, str]:
        environment = {key: value for key, value in os.environ.items()}
        for key, value in persisted_env.items():
            environment[str(key)] = str(value)
        return environment

    async def _run_command(self, command: str, cwd: str, env: dict[str, str]) -> CommandRunResult:
        python_executable = shlex.quote(sys.executable)
        temp_meta = tempfile.NamedTemporaryFile(prefix="agent-demo-meta-", suffix=".json", delete=False)
        temp_meta.close()
        meta_path = temp_meta.name

        python_code = (
            "import json, os, sys; "
            "from pathlib import Path; "
            "Path(sys.argv[1]).write_text(" 
            "json.dumps({'cwd': os.getcwd(), 'env': dict(os.environ)}), "
            "encoding='utf-8'" 
            ")"
        )
        script = "\n".join(
            [
                "set +e",
                command,
                "__agent_exit=$?",
                f"{python_executable} -c {shlex.quote(python_code)} {shlex.quote(meta_path)}",
                "exit $__agent_exit",
            ]
        )

        process = await asyncio.create_subprocess_exec(
            "/bin/bash",
            "--noprofile",
            "--norc",
            "-lc",
            script,
            cwd=cwd,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )

        stdout_capture = StreamCapture(bytearray())
        stderr_capture = StreamCapture(bytearray())
        output_limit_event = asyncio.Event()
        remaining_budget = {"value": self.settings.command_output_limit}
        budget_lock = asyncio.Lock()

        async def read_stream(
            stream: asyncio.StreamReader | None,
            capture: StreamCapture,
        ) -> None:
            if stream is None:
                return

            while True:
                chunk = await stream.read(4096)
                if not chunk:
                    break

                async with budget_lock:
                    remaining = remaining_budget["value"]
                    if remaining <= 0:
                        capture.exceeded = True
                        output_limit_event.set()
                        continue

                    accepted = chunk[:remaining]
                    capture.data.extend(accepted)
                    remaining_budget["value"] = remaining - len(accepted)
                    if len(chunk) > len(accepted):
                        capture.exceeded = True
                        output_limit_event.set()

        stdout_task = asyncio.create_task(read_stream(process.stdout, stdout_capture))
        stderr_task = asyncio.create_task(read_stream(process.stderr, stderr_capture))
        process_wait_task = asyncio.create_task(process.wait())
        timeout_task = asyncio.create_task(asyncio.sleep(self.settings.command_timeout_seconds))
        limit_task = asyncio.create_task(output_limit_event.wait())
        start = time.perf_counter()

        timed_out = False
        truncated = False

        done, pending = await asyncio.wait(
            {process_wait_task, timeout_task, limit_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if timeout_task in done:
            timed_out = True
            await self._terminate_process(process)
        elif limit_task in done:
            truncated = True
            await self._terminate_process(process)

        for task in pending:
            task.cancel()

        exit_code = await process.wait()
        await asyncio.gather(stdout_task, stderr_task)
        duration_ms = int((time.perf_counter() - start) * 1000)

        meta: dict[str, object] | None = None
        if not timed_out and not truncated and Path(meta_path).exists():
            try:
                meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                meta = None

        try:
            Path(meta_path).unlink(missing_ok=True)
        except OSError:
            pass

        stdout_text = stdout_capture.data.decode("utf-8", errors="replace")
        stderr_text = stderr_capture.data.decode("utf-8", errors="replace")

        if timed_out:
            stderr_text = self._append_agent_message(stderr_text, "Command timed out and was terminated.")
            exit_code = None
        elif truncated or stdout_capture.exceeded or stderr_capture.exceeded:
            truncated = True
            stderr_text = self._append_agent_message(
                stderr_text,
                "Command output exceeded the configured limit and was terminated.",
            )
            exit_code = None

        return CommandRunResult(
            stdout=stdout_text,
            stderr=stderr_text,
            exit_code=exit_code,
            timed_out=timed_out,
            truncated=truncated,
            duration_ms=duration_ms,
            meta=meta,
        )

    async def _terminate_process(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return

    def _append_agent_message(self, existing: str, message: str) -> str:
        if not existing:
            return message
        return f"{existing}\n{message}"
