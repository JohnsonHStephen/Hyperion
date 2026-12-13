import os
import platform
from pathlib import Path
from typing import List

from . import environment, vcpkg
from .downloads import download_verified, extract_tar_gz
from .linux_packages import as_administrator, detect_package_manager, read_os_release
from .plan import Task
from .report import SetupError, report
from .shell import find_executable, prepend_to_path, run, shell_command
from .toolchain import cmake_is_recent_enough, format_version, installed_cmake_version, minimum_cmake_text, verify_cpp20_compiler

TOOLS_DIRECTORY = Path.home() / ".local" / "share" / "hyperion" / "tools"

CMAKE_VERSION_TO_DOWNLOAD = "3.31.12"
CMAKE_RELEASES_URL = f"https://github.com/Kitware/CMake/releases/download/v{CMAKE_VERSION_TO_DOWNLOAD}"
CMAKE_ARCHITECTURES = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}

TOOLS_NEEDED_BY_VCPKG_AND_PRESETS = ["git", "cmake", "make", "curl", "zip", "unzip", "tar", "pkg-config"]


def downloaded_cmake_directory() -> Path:
    architecture = CMAKE_ARCHITECTURES.get(platform.machine().lower())
    if architecture is None:
        raise SetupError(f"CMake {minimum_cmake_text()}+ is required and Kitware offers no download for {platform.machine()}")
    return TOOLS_DIRECTORY / f"cmake-{CMAKE_VERSION_TO_DOWNLOAD}-linux-{architecture}"


def download_cmake() -> None:
    directory = downloaded_cmake_directory()
    if not (directory / "bin" / "cmake").is_file():
        archive = TOOLS_DIRECTORY / f"{directory.name}.tar.gz"
        checksums = f"{CMAKE_RELEASES_URL}/cmake-{CMAKE_VERSION_TO_DOWNLOAD}-SHA-256.txt"
        download_verified(f"{CMAKE_RELEASES_URL}/{archive.name}", checksums, archive)
        extract_tar_gz(archive, TOOLS_DIRECTORY)
        archive.unlink()
    prepend_to_path(directory / "bin")
    if not cmake_is_recent_enough():
        raise SetupError("the downloaded CMake does not run on this system")


class LinuxPlatform:
    def __init__(self) -> None:
        os_release = read_os_release()
        self.manager = detect_package_manager(os_release)
        self.distro = os_release.get("PRETTY_NAME", "unknown distro")

    def plan(self) -> List[Task]:
        report.ok("Distro", f"{self.distro} ({self.manager.name})")
        cmake_tasks = self.cmake_tasks()
        return (
            self.package_tasks()
            + cmake_tasks
            + vcpkg.tasks()
            + environment.shell_profile_tasks({"VCPKG_ROOT": str(vcpkg.chosen_root())}, self.path_entries_to_save(cmake_tasks))
        )

    def package_tasks(self) -> List[Task]:
        missing = [package for package in self.manager.packages if not self.manager.is_installed(package)]
        if not missing:
            report.ok("System packages", "all present")
            return []
        refresh = as_administrator(self.manager.refresh_command)
        install = as_administrator(self.manager.install_command(missing))

        def refresh_and_install() -> None:
            run(refresh)
            run(install)

        return [Task(
            label="System packages",
            summary=f"System packages: install {len(missing)} missing with {self.manager.name}",
            details=[f"missing: {', '.join(missing)}"] + self.manager.preview(missing),
            manual_commands=[shell_command(refresh), shell_command(install)],
            execute=refresh_and_install,
            needs_administrator=True,
        )]

    def cmake_tasks(self) -> List[Task]:
        version = installed_cmake_version()
        if cmake_is_recent_enough():
            report.ok("cmake", format_version(version))
            return []
        directory = downloaded_cmake_directory()
        if (directory / "bin" / "cmake").is_file():
            prepend_to_path(directory / "bin")
            if cmake_is_recent_enough():
                report.ok("cmake", f"Kitware {CMAKE_VERSION_TO_DOWNLOAD}, downloaded earlier to {directory}")
                return []
        archive_name = f"{directory.name}.tar.gz"
        found = f"found {format_version(version)}" if version else "none found"
        return [Task(
            label="cmake",
            summary=f"CMake: download {CMAKE_VERSION_TO_DOWNLOAD} from Kitware ({found}; Hyperion needs {minimum_cmake_text()}+)",
            details=[f"checksum-verified, unpacked under {directory}; no administrator rights needed"],
            manual_commands=[
                f"mkdir -p {shell_command([str(TOOLS_DIRECTORY)])} && cd {shell_command([str(TOOLS_DIRECTORY)])}",
                f"curl -fLO {CMAKE_RELEASES_URL}/{archive_name}",
                f"curl -fsSL {CMAKE_RELEASES_URL}/cmake-{CMAKE_VERSION_TO_DOWNLOAD}-SHA-256.txt | grep {archive_name} | sha256sum -c -",
                f"tar -xzf {archive_name}",
                f"export PATH={shell_command([str(directory / 'bin')])}:\"$PATH\"",
            ],
            execute=download_cmake,
        )]

    def path_entries_to_save(self, cmake_tasks: List[Task]) -> List[Path]:
        """New terminals need the downloaded CMake on PATH too, but only when this script put it there."""
        if cmake_tasks:
            return [downloaded_cmake_directory() / "bin"]
        return list(TOOLS_DIRECTORY.glob(f"cmake-{CMAKE_VERSION_TO_DOWNLOAD}-linux-*/bin"))

    def prepare_for_configure(self) -> None:
        missing = [tool for tool in TOOLS_NEEDED_BY_VCPKG_AND_PRESETS if not find_executable(tool)]
        if missing:
            raise SetupError(f"still missing after installing packages: {', '.join(missing)}")
        cxx = (os.environ.get("CXX") or "c++").split()
        verify_cpp20_compiler(cxx + ["-std=c++20", "-o", "probe"], cxx + ["--version"])
        os.environ["VCPKG_ROOT"] = str(vcpkg.chosen_root())
