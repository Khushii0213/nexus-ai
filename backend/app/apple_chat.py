"""Optional macOS Foundation Models bridge, compiled from the bundled Swift source."""

import asyncio
import json
import platform
from pathlib import Path
import shutil
import subprocess
import tempfile
from functools import lru_cache

SOURCE = Path(__file__).resolve().parents[2] / "infrastructure/apple/Chat.swift"


@lru_cache(maxsize=1)
def executable():
    if (
        platform.system() != "Darwin"
        or platform.machine() != "arm64"
        or not shutil.which("xcrun")
    ):
        return None
    if int(platform.mac_ver()[0].split(".")[0]) < 26:
        return None
    # A private per-process directory avoids trusting a binary in shared temporary storage.
    folder = tempfile.TemporaryDirectory(prefix="nexus-apple-")
    binary = Path(folder.name) / "chat"
    result = subprocess.run(
        [
            "xcrun",
            "swiftc",
            "-O",
            "-target",
            "arm64-apple-macos26.0",
            "-module-cache-path",
            str(Path(folder.name) / "modules"),
            "-parse-as-library",
            str(SOURCE),
            "-o",
            str(binary),
        ],
        capture_output=True,
        timeout=90,
    )
    if result.returncode:
        folder.cleanup()
        return None
    return folder, binary


async def available():
    try:
        build = await asyncio.to_thread(executable)
        if build:
            result = await asyncio.to_thread(
                subprocess.run,
                [str(build[1]), "--check"],
                capture_output=True,
                timeout=5,
            )
            if result.returncode == 0:
                return True, "On-device instruction model"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return (
        False,
        "Requires an available Apple Intelligence model on Apple silicon and the Swift toolchain.",
    )


async def stream(messages):
    build = await asyncio.to_thread(executable)
    if not build:
        raise ValueError("Apple Intelligence unavailable.")
    proc = await asyncio.create_subprocess_exec(
        str(build[1]),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(90):
            proc.stdin.write(json.dumps(messages).encode())
            await proc.stdin.drain()
            proc.stdin.close()
            async for line in proc.stdout:
                yield json.loads(line)
            if await proc.wait():
                raise ValueError("Apple Intelligence could not answer this turn.")
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
