import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .report import SetupError

REPO_ROOT = Path(__file__).resolve().parents[2]
IS_WINDOWS = sys.platform == "win32"


def run(command: List[str], *, allowed_exit_codes: Iterable[int] = (0,), cwd: Optional[Path] = None) -> None:
    print("+", shell_command(command), flush=True)
    try:
        exit_code = subprocess.run(command, cwd=cwd or REPO_ROOT).returncode
    except OSError as error:
        raise SetupError(f"could not run '{command[0]}': {error}") from error
    if exit_code & 0xFFFFFFFF not in {code & 0xFFFFFFFF for code in allowed_exit_codes}:
        raise SetupError(f"'{command[0]}' failed with exit code {exit_code}")


def capture(
    command: List[str], *, cwd: Optional[Path] = None, env: Optional[Dict[str, str]] = None
) -> "subprocess.CompletedProcess[str]":
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace", cwd=cwd, env=env)
    except OSError as error:
        return subprocess.CompletedProcess(command, 127, "", str(error))


def find_executable(name: str) -> Optional[str]:
    return shutil.which(name)


def prepend_to_path(directory: Path) -> None:
    os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")


def shell_command(arguments: List[str]) -> str:
    """The command as a user could paste it into a terminal."""
    return subprocess.list2cmdline(arguments) if IS_WINDOWS else shlex.join(arguments)
