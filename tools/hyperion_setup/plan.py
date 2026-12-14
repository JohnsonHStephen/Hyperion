import sys
from dataclasses import dataclass, field
from typing import Callable, List, Protocol

from .report import SetupError, report


@dataclass
class Task:
    """Something the machine needs, shown to the user and run only with their consent."""

    label: str
    summary: str
    execute: Callable[[], None]
    manual_commands: List[str]
    details: List[str] = field(default_factory=list)
    needs_administrator: bool = False


class Platform(Protocol):
    def plan(self) -> List[Task]:
        """Inspect the machine without changing it: record what is already fine in the report, return a task for each thing that is not."""
        ...

    def prepare_for_configure(self, verify: bool = True) -> None:
        """Once every task has run: set up this process's environment for CMake and, unless `verify` is off (--force), confirm the tools are usable."""
        ...


class InstallDeclined(SetupError):
    """The user said no, or there was nobody to ask."""


def describe(tasks: List[Task]) -> str:
    lines = []
    for number, task in enumerate(tasks, start=1):
        administrator = "  [needs administrator rights]" if task.needs_administrator else ""
        lines.append(f"  {number}. {task.summary}{administrator}")
        lines += [f"       {detail}" for detail in task.details]
    return "\n".join(lines)


def manual_instructions(tasks: List[Task]) -> str:
    lines = []
    for number, task in enumerate(tasks, start=1):
        lines.append(f"  # {number}. {task.summary}")
        lines += [f"  {command}" for command in task.manual_commands]
        lines.append("")
    return "\n".join(lines)


def ask_permission() -> bool:
    if not sys.stdin.isatty():
        print("\nThere is no terminal to ask on; rerun with --yes to install without asking.")
        return False
    return input("\nInstall these now? [y/N] ").strip().lower() in ("y", "yes")


def run_with_consent(tasks: List[Task], assume_yes: bool) -> None:
    satisfied = report.satisfied()
    if satisfied:
        print("\nAlready in place:")
        for entry in satisfied:
            print(f"  - {entry.label}" + (f": {entry.detail}" if entry.detail else ""))
    print(f"\nMissing or outdated (nothing has been changed yet):\n{describe(tasks)}")
    if not (assume_yes or ask_permission()):
        raise InstallDeclined(
            "Nothing was installed. To set things up yourself, run:\n\n"
            f"{manual_instructions(tasks)}\nThen run this script again."
        )
    for task in tasks:
        print(f"\n==> {task.summary}", flush=True)
        task.execute()
        report.changed(task.label, "done")
