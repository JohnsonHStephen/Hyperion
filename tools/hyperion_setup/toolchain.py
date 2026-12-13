import re
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from .report import SetupError, report
from .shell import capture, find_executable

Version = Tuple[int, ...]

MINIMUM_CMAKE_VERSION: Version = (3, 23)  # CMake FILE_SET support

# Mirrors what the engine and its dependencies need: designated initializers (Hyperion) and <span> (stduuid).
CPP20_PROBE_SOURCE = """\
#include <span>
struct Point { int x; int y; };
int main() {
    Point point{.x = 1, .y = 2};
    std::span<int> nothing;
    return point.x + point.y - 3 + static_cast<int>(nothing.size());
}
"""


def parse_version(text: str) -> Optional[Version]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(part or 0) for part in match.groups()) if match else None


def format_version(version: Version) -> str:
    return ".".join(str(part) for part in version)


def installed_cmake_version() -> Optional[Version]:
    cmake = find_executable("cmake")
    return parse_version(capture([cmake, "--version"]).stdout) if cmake else None


def cmake_is_recent_enough() -> bool:
    version = installed_cmake_version()
    return version is not None and version >= MINIMUM_CMAKE_VERSION


def minimum_cmake_text() -> str:
    return format_version(MINIMUM_CMAKE_VERSION)


def first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def verify_cpp20_compiler(compile_command: List[str], banner_command: List[str]) -> None:
    """Compile a small C++20 program with the compiler CMake will pick; the source file name is appended."""
    with tempfile.TemporaryDirectory() as directory:
        (Path(directory) / "probe.cpp").write_text(CPP20_PROBE_SOURCE)
        result = capture(compile_command + ["probe.cpp"], cwd=Path(directory))
    if result.returncode != 0:
        raise SetupError(
            f"'{compile_command[0]}' cannot compile and link a C++20 program (designated initializers and <span>). "
            f"Install a newer or complete C++ toolchain, or point CXX at one.\n{result.stdout}{result.stderr}"
        )
    banner = capture(banner_command)
    report.ok("C++ compiler", first_line(banner.stdout + banner.stderr))
