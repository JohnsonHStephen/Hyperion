import shutil
from pathlib import Path
from typing import List

from .presets import binary_directory
from .report import report
from .shell import IS_WINDOWS, REPO_ROOT

if IS_WINDOWS:
    import winreg

# Measured on Ubuntu 22.04 with shaderc in the manifest: vcpkg checkout and build trees ~8.1 GB, vcpkg binary cache
# ~0.6 GB, linux-debug build tree ~2.0 GB (about 10.7 GB in total). Windows is not measured.
FIRST_RUN_DISK_GIGABYTES = 15


def free_gigabytes(path: Path) -> float:
    existing = next(parent for parent in [path, *path.parents] if parent.exists())
    return shutil.disk_usage(existing).free / 1e9


def running_in_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text().lower()
    except OSError:
        return False


def windows_long_paths_enabled() -> bool:
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
        return winreg.QueryValueEx(key, "LongPathsEnabled")[0] == 1


def warnings(preset: str, vcpkg_root: Path) -> List[str]:
    found: List[str] = []
    if not binary_directory(preset).exists():
        free = min(free_gigabytes(REPO_ROOT), free_gigabytes(vcpkg_root))
        if free < FIRST_RUN_DISK_GIGABYTES:
            found.append(f"only {free:.0f} GB free; the first run needs about {FIRST_RUN_DISK_GIGABYTES} GB (vcpkg builds every dependency)")
    for path in (REPO_ROOT, vcpkg_root):
        if " " in str(path):
            found.append(f"'{path}' contains a space, which some vcpkg ports cannot handle; a path without spaces is safer")
    if running_in_wsl() and str(REPO_ROOT).startswith("/mnt/"):
        found.append("the repository is on the Windows drive (/mnt/...); builds are far slower and file permissions break there, clone it under your Linux home instead")
    if IS_WINDOWS and not windows_long_paths_enabled():
        found.append("Windows long paths are disabled; vcpkg builds can fail on paths over 260 characters (enable LongPathsEnabled or use a short VCPKG_ROOT such as C:\\vcpkg)")
    return found


def check(preset: str, vcpkg_root: Path) -> None:
    for number, message in enumerate(warnings(preset, vcpkg_root), start=1):
        print(f"warning: {message}")
        report.warn(f"Preflight warning {number}", message)
