import os
import time
from pathlib import Path
from typing import List

from .plan import Task
from .report import SetupError, report
from .shell import IS_WINDOWS, capture, run, shell_command

VCPKG_REPOSITORY = "https://github.com/microsoft/vcpkg.git"
BOOTSTRAP_SCRIPT = "bootstrap-vcpkg.bat" if IS_WINDOWS else "bootstrap-vcpkg.sh"
VCPKG_EXECUTABLE = "vcpkg.exe" if IS_WINDOWS else "vcpkg"
STALE_AFTER_DAYS = 365


def chosen_root() -> Path:
    return Path(os.environ.get("VCPKG_ROOT") or Path.home() / "vcpkg")


def warn_if_stale(root: Path) -> None:
    result = capture(["git", "-C", str(root), "log", "-1", "--format=%ct"])
    try:
        days_old = int((time.time() - int(result.stdout.strip())) / 86400)
    except ValueError:
        return
    if days_old > STALE_AFTER_DAYS:
        pull = shell_command(["git", "-C", str(root), "pull"])
        report.warn("vcpkg age", f"checkout is {days_old} days old; if the build misbehaves run '{pull}' and then {BOOTSTRAP_SCRIPT}")


def clone(root: Path) -> None:
    if root.exists() and any(root.iterdir()):
        raise SetupError(f"{root} exists but is not a vcpkg checkout; fix or unset VCPKG_ROOT")
    run(["git", "clone", "--depth=1", VCPKG_REPOSITORY, str(root)])


def build_executable(root: Path) -> None:
    run([str(root / BOOTSTRAP_SCRIPT), "-disableMetrics"], cwd=root)


def tasks() -> List[Task]:
    root = chosen_root()
    clone_command = shell_command(["git", "clone", "--depth=1", VCPKG_REPOSITORY, str(root)])
    bootstrap_command = shell_command([str(root / BOOTSTRAP_SCRIPT), "-disableMetrics"])

    if not (root / BOOTSTRAP_SCRIPT).is_file():
        def clone_and_build() -> None:
            clone(root)
            build_executable(root)

        return [Task(
            label="vcpkg",
            summary=f"vcpkg: clone into {root} and build it",
            details=["downloads the package manager that builds Hyperion's libraries; the libraries themselves build during configure"],
            manual_commands=[clone_command, bootstrap_command],
            execute=clone_and_build,
        )]

    warn_if_stale(root)
    if not (root / VCPKG_EXECUTABLE).is_file():
        return [Task(
            label="vcpkg",
            summary=f"vcpkg: build the executable in {root}",
            manual_commands=[bootstrap_command],
            execute=lambda: build_executable(root),
        )]

    report.ok("vcpkg", str(root))
    return []
