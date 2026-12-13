import os
from pathlib import Path
from typing import List, Optional

from .plan import Task
from .report import SetupError
from .shell import IS_WINDOWS, find_executable, prepend_to_path, run, shell_command

if IS_WINDOWS:
    import winreg

WINGET_NO_UPDATE_FOUND = 0x8A15002B
WINGET_ALREADY_INSTALLED = 0x8A150061
WINGET_RESTART_REQUIRED_TO_FINISH = 0x8A150109
WINGET_SUCCESS_CODES = (0, WINGET_NO_UPDATE_FOUND, WINGET_ALREADY_INSTALLED, WINGET_RESTART_REQUIRED_TO_FINISH)

ENVIRONMENT_REGISTRY_KEYS = (
    ("HKEY_LOCAL_MACHINE", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ("HKEY_CURRENT_USER", "Environment"),
)


def registry_path_entries() -> List[str]:
    entries: List[str] = []
    for hive_name, subkey in ENVIRONMENT_REGISTRY_KEYS:
        with winreg.OpenKey(getattr(winreg, hive_name), subkey) as key:
            try:
                value, _ = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                continue
        entries += os.path.expandvars(value).split(os.pathsep)
    return [entry for entry in entries if entry]


def refresh_path_from_registry() -> None:
    """Make tools that were just installed visible without restarting this terminal."""
    current = os.environ.get("PATH", "").split(os.pathsep)
    known = {entry.lower() for entry in current}
    added = [entry for entry in registry_path_entries() if entry.lower() not in known]
    os.environ["PATH"] = os.pathsep.join(current + added)


def winget_command(package_id: str, *, installer_arguments: Optional[str] = None, unattended: bool) -> List[str]:
    command = ["winget", "install", "--exact", "--source", "winget", "--id", package_id]
    if unattended:
        command += ["--accept-package-agreements", "--accept-source-agreements", "--silent"]
    if installer_arguments:
        command += ["--override", installer_arguments]
    return command


def winget_task(
    label: str,
    summary: str,
    package_id: str,
    details: Optional[List[str]] = None,
    installer_arguments: Optional[str] = None,
    program_directory: Optional[Path] = None,
) -> Task:
    """`program_directory` is put first on PATH after installing, ahead of an older copy that Visual Studio may provide."""
    if not find_executable("winget"):
        raise SetupError("winget not found; install or enable 'App Installer' from the Microsoft Store and rerun")

    def install() -> None:
        run(winget_command(package_id, installer_arguments=installer_arguments, unattended=True), allowed_exit_codes=WINGET_SUCCESS_CODES)
        refresh_path_from_registry()
        if program_directory:
            prepend_to_path(program_directory)

    return Task(
        label=label,
        summary=summary,
        details=details or [],
        manual_commands=[shell_command(winget_command(package_id, installer_arguments=installer_arguments, unattended=False))],
        execute=install,
    )
