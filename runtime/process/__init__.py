"""Process helpers for launching and monitoring provider CLIs."""

import asyncio
import shutil
from dataclasses import dataclass
from typing import AsyncIterator


@dataclass
class ProcessResult:
    returncode: int | None
    stdout: str
    stderr: str


async def which(binary: str) -> str | None:
    return shutil.which(binary)


async def run_command(cmd: list[str], timeout: float = 10.0) -> ProcessResult:
    """Run a short command and capture output. Used for version/auth probes."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return ProcessResult(
            returncode=proc.returncode,
            stdout=stdout.decode(errors="replace"),
            stderr=stderr.decode(errors="replace"),
        )
    except asyncio.TimeoutError:
        return ProcessResult(returncode=None, stdout="", stderr="timeout")
    except FileNotFoundError:
        return ProcessResult(returncode=None, stdout="", stderr="not found")
    except Exception as e:
        return ProcessResult(returncode=None, stdout="", stderr=str(e))


async def stream_lines(cmd: list[str]) -> AsyncIterator[str]:
    """Stream stdout lines from a long-running process."""
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    assert proc.stdout is not None
    try:
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            yield line.decode(errors="replace").rstrip()
    finally:
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                proc.kill()
