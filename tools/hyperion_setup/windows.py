import os
from pathlib import Path
from typing import List

from . import environment, vcpkg
from .msvc import find_visual_studio_with_cpp_tools, load_msvc_environment
from .plan import Task
from .report import SetupError, report
from .shell import find_executable
from .toolchain import cmake_is_recent_enough, format_version, installed_cmake_version, minimum_cmake_text, verify_cpp20_compiler
from .winget import refresh_path_from_registry, winget_task

BUILD_TOOLS_PACKAGE = "Microsoft.VisualStudio.2022.BuildTools"
BUILD_TOOLS_INSTALLER_ARGUMENTS = "--wait --quiet --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"

TOOLS_NEEDED_BY_VCPKG_AND_PRESETS = ["git", "cmake", "ninja", "cl"]


def kitware_cmake_directory() -> Path:
    return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "CMake" / "bin"


class WindowsPlatform:
    def __init__(self, arch: str) -> None:
        self.arch = arch

    def plan(self) -> List[Task]:
        refresh_path_from_registry()
        tasks = self.git_tasks()
        visual_studio = find_visual_studio_with_cpp_tools()
        if visual_studio:
            load_msvc_environment(visual_studio, self.arch)
            report.ok("Visual Studio C++ tools", f"{visual_studio.name}, {self.arch} environment loaded")
            tasks += self.cmake_tasks() + self.ninja_tasks()
        else:
            tasks += self.visual_studio_tasks()
        tasks += vcpkg.tasks()
        tasks += environment.windows_variable_tasks({"VCPKG_ROOT": str(vcpkg.chosen_root())})
        return tasks

    def git_tasks(self) -> List[Task]:
        git = find_executable("git")
        if git:
            report.ok("git", git)
            return []
        return [winget_task("git", "Git: install Git.Git with winget", "Git.Git")]

    def visual_studio_tasks(self) -> List[Task]:
        return [winget_task(
            "Visual Studio C++ tools",
            "Visual Studio 2022 Build Tools with the C++ workload (compiler, Windows SDK, CMake and Ninja)",
            BUILD_TOOLS_PACKAGE,
            details=["a large download (several GB); a restart may be requested afterwards"],
            installer_arguments=BUILD_TOOLS_INSTALLER_ARGUMENTS,
        )]

    def cmake_tasks(self) -> List[Task]:
        version = installed_cmake_version()
        if cmake_is_recent_enough():
            report.ok("cmake", format_version(version))
            return []
        found = f"found {format_version(version)}" if version else "none found"
        return [winget_task("cmake", f"CMake: install or update Kitware.CMake ({found}; Hyperion needs {minimum_cmake_text()}+)", "Kitware.CMake", program_directory=kitware_cmake_directory())]

    def ninja_tasks(self) -> List[Task]:
        ninja = find_executable("ninja")
        if ninja:
            report.ok("ninja", ninja)
            return []
        return [winget_task("ninja", "Ninja: install Ninja-build.Ninja with winget", "Ninja-build.Ninja")]

    def prepare_for_configure(self) -> None:
        for tool in TOOLS_NEEDED_BY_VCPKG_AND_PRESETS:
            if not find_executable(tool):
                raise SetupError(f"'{tool}' is still not on PATH after installing; open a new terminal and rerun")
        verify_cpp20_compiler(["cl", "/nologo", "/std:c++20", "/EHsc"], ["cl"])
        os.environ["VCPKG_ROOT"] = str(vcpkg.chosen_root())
