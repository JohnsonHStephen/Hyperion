"""The prerequisites: the lists come from prerequisites.json (repository root); the fixed settings are below.

To add a package, a tool or a version, edit the JSON file. The settings here are implementation details that rarely change."""

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .report import SetupError

PREREQUISITES_FILE = Path(__file__).resolve().parents[2] / "prerequisites.json"

# ---- Settings that are not lists ----------------------------------------------------------------------------------------

CPP_STANDARD = "c++20"
# Compiled with the compiler CMake will pick, mirroring what the engine uses: designated initializers and <span> (stduuid).
CPP20_PROBE_SOURCE = """\
#include <span>
struct Point { int x; int y; };
int main() {
    Point point{.x = 1, .y = 2};
    std::span<int> nothing;
    return point.x + point.y - 3 + static_cast<int>(nothing.size());
}
"""

DEFAULT_ARCHITECTURE = "x64"
VCPKG_REPOSITORY = "https://github.com/microsoft/vcpkg.git"
VCPKG_STALE_AFTER_DAYS = 365
# Measured on Ubuntu 22.04: about 10.7 GB (vcpkg checkout and build trees, binary cache, linux-debug build tree). Warning only.
FIRST_RUN_DISK_GIGABYTES = 15

TOOLS_DIRECTORY = Path.home() / ".local" / "share" / "hyperion" / "tools"
CMAKE_ARCHITECTURES = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}

BUILD_TOOLS_INSTALLER_ARGUMENTS = "--wait --quiet --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
VISUAL_STUDIO_CPP_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"

# ---- The lists, from prerequisites.json -------------------------------------------------------------------------------


def read_file() -> Any:
    try:
        return json.loads(PREREQUISITES_FILE.read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise SetupError(f"cannot read {PREREQUISITES_FILE}: {error}") from error
    except ValueError as error:
        raise SetupError(f"{PREREQUISITES_FILE.name} is not valid JSON: {error}") from error


def string_list(values: Any, where: str) -> List[str]:
    if not isinstance(values, list) or not values or not all(isinstance(value, str) and value for value in values):
        raise SetupError(f"{PREREQUISITES_FILE.name}: '{where}' must be a non-empty list of strings")
    return values


def load() -> Dict[str, Any]:
    data = read_file()
    try:
        cmake, linux, windows = data["cmake"], data["linux"], data["windows"]
        winget = windows["winget"]
        return {
            "MINIMUM_CMAKE_VERSION": tuple(int(part) for part in cmake["minimum"].split(".")),
            "CMAKE_VERSION_TO_DOWNLOAD": cmake["download"],
            "CMAKE_RELEASES_URL": f"https://github.com/Kitware/CMake/releases/download/v{cmake['download']}",
            "LINUX_PACKAGES": {manager: string_list(linux[manager], f"linux.{manager}") for manager in ("apt", "dnf")},
            "LINUX_TOOLS_ON_PATH": string_list(linux["tools"], "linux.tools"),
            "GIT_WINGET_ID": winget["git"],
            "CMAKE_WINGET_ID": winget["cmake"],
            "NINJA_WINGET_ID": winget["ninja"],
            "BUILD_TOOLS_WINGET_ID": winget["visualStudioBuildTools"],
            "WINDOWS_TOOLS_ON_PATH": string_list(windows["tools"], "windows.tools"),
        }
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise SetupError(f"{PREREQUISITES_FILE.name}: a required entry is missing or malformed ({error!r})") from error


globals().update(load())

# The names loaded above, spelled out so they can be found by searching.
MINIMUM_CMAKE_VERSION: Tuple[int, ...]
CMAKE_VERSION_TO_DOWNLOAD: str
CMAKE_RELEASES_URL: str
LINUX_PACKAGES: Dict[str, List[str]]
LINUX_TOOLS_ON_PATH: List[str]
GIT_WINGET_ID: str
CMAKE_WINGET_ID: str
NINJA_WINGET_ID: str
BUILD_TOOLS_WINGET_ID: str
WINDOWS_TOOLS_ON_PATH: List[str]
