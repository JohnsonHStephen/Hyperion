import os
import shlex
from pathlib import Path
from typing import Dict, List, Optional

from .plan import Task
from .report import report
from .shell import IS_WINDOWS, run, shell_command

if IS_WINDOWS:
    import winreg

BLOCK_START = "# >>> Hyperion bootstrap >>>"
BLOCK_END = "# <<< Hyperion bootstrap <<<"


def profile_block(variables: Dict[str, str], path_entries: List[Path]) -> str:
    lines = [BLOCK_START]
    lines += [f"export {name}={shlex.quote(value)}" for name, value in variables.items()]
    lines += [f'export PATH={shlex.quote(str(entry))}:"$PATH"' for entry in path_entries]
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def replace_block(profile_text: str, block: str) -> str:
    if BLOCK_START in profile_text and BLOCK_END in profile_text:
        before, rest = profile_text.split(BLOCK_START, 1)
        after = rest.split(BLOCK_END, 1)[1].lstrip("\n")
        return before + block + after
    if not profile_text.strip():
        return block
    return profile_text.rstrip("\n") + "\n\n" + block


def shell_profiles() -> List[Path]:
    profiles = [Path.home() / ".bashrc"]
    zshrc = Path.home() / ".zshrc"
    if zshrc.exists() or "zsh" in os.environ.get("SHELL", ""):
        profiles.append(zshrc)
    return profiles


def read_profile(profile: Path) -> str:
    return profile.read_text(encoding="utf-8") if profile.exists() else ""


def write_profile_blocks(variables: Dict[str, str], path_entries: List[Path]) -> None:
    block = profile_block(variables, path_entries)
    for profile in shell_profiles():
        profile.write_text(replace_block(read_profile(profile), block), encoding="utf-8")


def shell_profile_tasks(variables: Dict[str, str], path_entries: List[Path]) -> List[Task]:
    block = profile_block(variables, path_entries)
    outdated = [profile for profile in shell_profiles() if replace_block(read_profile(profile), block) != read_profile(profile)]
    if not outdated:
        report.ok("Environment", "already saved in " + ", ".join(f"~/{profile.name}" for profile in shell_profiles()))
        return []
    names = ", ".join(f"~/{profile.name}" for profile in outdated)
    return [Task(
        label="Environment",
        summary=f"Environment: save {', '.join(variables)} for new terminals ({names})",
        details=["adds one marked block to the file(s); delete the lines between the markers to undo it"],
        manual_commands=[f"# add these lines to {names}:"] + block.splitlines(),
        execute=lambda: write_profile_blocks(variables, path_entries),
    )]


def saved_windows_variable(name: str) -> Optional[str]:
    """The value new terminals will see: the user's own variable, else the machine-wide one."""
    for hive, subkey in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            continue
    return None


def windows_variable_tasks(variables: Dict[str, str]) -> List[Task]:
    """`variables` may still gain values (the Vulkan SDK folder) while earlier tasks run, so what is outdated is worked out again when needed."""

    def outdated() -> Dict[str, str]:
        return {name: value for name, value in variables.items() if saved_windows_variable(name) != value}

    if not outdated():
        report.ok("Environment", "already saved")
        return []

    def save() -> None:
        for name, value in outdated().items():
            run(["setx", name, value])

    return [Task(
        label="Environment",
        summary=f"Environment: save {', '.join(outdated())} as user variable(s) for new terminals",
        manual_commands=[shell_command(["setx", name, value]) for name, value in outdated().items()],
        execute=save,
    )]
