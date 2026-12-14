"""The LunarG Vulkan SDK, which provides glslc. Windows and Linux share one flow: use an SDK that is already there and new enough,
otherwise download the configured version from LunarG, verify its SHA-256, unpack it under the tools directory and point VULKAN_SDK at it.

Only the file and the unpacking differ. Linux ships a .tar.xz that is unpacked directly. Windows ships only a .exe installer,
which is run unattended in copy-only mode: no registry entries, no PATH changes, no administrator rights for a folder of ours."""

import os
import platform
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .downloads import download_file, extract_tar_xz, fetch_text, first_sha256, sha256_of
from .plan import Task
from .prerequisites import MINIMUM_VULKAN_SDK_VERSION, TOOLS_DIRECTORY, VULKAN_SDK_VERSION_TO_DOWNLOAD
from .report import SetupError, report
from .shell import IS_WINDOWS, capture, find_executable, prepend_to_path, run, shell_command
from .toolchain import Version, format_version

PLATFORM = "windows" if IS_WINDOWS else "linux"
FILE_SUFFIX = ".exe" if IS_WINDOWS else ".tar.xz"
GLSLC = "glslc.exe" if IS_WINDOWS else "glslc"

DOWNLOAD_URL = "https://sdk.lunarg.com/sdk/download/{version}/{platform}/vulkan_sdk" + FILE_SUFFIX
CHECKSUM_URL = "https://sdk.lunarg.com/sdk/sha/{version}/{platform}/vulkan_sdk" + FILE_SUFFIX + ".txt"

SDK_DIRECTORY = TOOLS_DIRECTORY / "vulkan-sdk"
VERSION_PATTERN = re.compile(r"\d+\.\d+\.\d+\.\d+")
PENDING_ROOT = "<Vulkan SDK folder>"  # stands in for VULKAN_SDK in the plan until the download has run

# Where glslc sits relative to a folder that is, or contains, the SDK: Linux unpacks to <version>/x86_64/bin, Windows to <root>\Bin.
BIN_FOLDERS = ("bin", "Bin", "*/bin", "*/Bin", "*/*/bin")


def sdk_root_in(directory: Path) -> Optional[Path]:
    """The folder to use as VULKAN_SDK (the parent of the bin folder holding glslc), or None."""
    if not directory.is_dir():
        return None
    for pattern in BIN_FOLDERS:
        for bin_folder in sorted(directory.glob(pattern)):
            if (bin_folder / GLSLC).is_file():
                return bin_folder.parent
    return None


def downloaded_versions() -> List[Path]:
    """Version folders under the tools directory, newest first."""
    found = [folder for folder in SDK_DIRECTORY.glob("*") if folder.is_dir() and VERSION_PATTERN.fullmatch(folder.name)]
    return sorted(found, key=lambda folder: tuple(int(part) for part in folder.name.split(".")), reverse=True)


def version_of(root: Path) -> Optional[Version]:
    """The SDK version, read from the folder names (C:\\VulkanSDK\\1.4.341.0, .../1.4.341.0/x86_64); None if the path does not say."""
    for part in reversed(root.parts):
        if VERSION_PATTERN.fullmatch(part):
            return tuple(int(number) for number in part.split("."))
    return None


def installed_sdks() -> List[Tuple[Path, Optional[Version]]]:
    """Every SDK found: the one VULKAN_SDK names first, then the ones downloaded earlier, newest first."""
    roots = []
    configured = os.environ.get("VULKAN_SDK")
    if configured:
        roots.append(sdk_root_in(Path(configured)))
    roots += [sdk_root_in(folder) for folder in downloaded_versions()]
    return [(root, version_of(root)) for root in roots if root]


def glslc_in(root: Path) -> Path:
    return next(folder / GLSLC for folder in (root / "bin", root / "Bin") if (folder / GLSLC).is_file())


def activate(root: Path) -> None:
    """Make this process (and so CMake, which looks in $VULKAN_SDK/bin) use the SDK."""
    os.environ["VULKAN_SDK"] = str(root)
    prepend_to_path(glslc_in(root).parent)


def download_verified_sdk(version: str, destination: Path) -> None:
    url = DOWNLOAD_URL.format(version=version, platform=PLATFORM)
    try:
        download_file(url, destination)
    except SetupError:
        # LunarG refuses repeated automated downloads ("too many downloads") unless the request says a person made it.
        download_file(url + "?Human=true", destination)
    expected = first_sha256(fetch_text(CHECKSUM_URL.format(version=version, platform=PLATFORM)))
    actual = sha256_of(destination)
    if actual != expected:
        destination.unlink()
        raise SetupError(f"the Vulkan SDK download failed its SHA-256 check (expected {expected}, got {actual})")


def unpack(archive: Path, directory: Path) -> None:
    if IS_WINDOWS:
        run([str(archive), "--root", str(directory), "--accept-licenses", "--default-answer", "--confirm-command", "install", "copy_only=1"])
        return
    partial = directory.with_name(directory.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    extract_tar_xz(archive, partial)
    entries = list(partial.iterdir())
    source = entries[0] if len(entries) == 1 and entries[0].is_dir() else partial  # LunarG's tarball has one top-level <version> folder
    source.rename(directory)
    if source is not partial:
        partial.rmdir()


def check_cpu() -> None:
    if platform.machine().lower() not in ("x86_64", "amd64"):
        raise SetupError(
            f"LunarG publishes the Vulkan SDK for x86-64 only, not {platform.machine()}; install glslc another way and set VULKAN_SDK to a folder whose bin holds it"
        )


def tasks(variables: Dict[str, str]) -> List[Task]:
    """`variables` are the environment variables to save for new terminals; VULKAN_SDK is added to them, now or once the download has run."""
    minimum = format_version(MINIMUM_VULKAN_SDK_VERSION)
    sdks = installed_sdks()
    for root, version in sdks:
        if version is None or version >= MINIMUM_VULKAN_SDK_VERSION:
            activate(root)
            variables["VULKAN_SDK"] = str(root)
            if version is None:
                report.warn("Vulkan SDK", f"{root} (cannot tell its version from the path; Hyperion needs {minimum}+)")
            else:
                report.ok("Vulkan SDK", f"{format_version(version)} at {root}")
            return []
    check_cpu()
    variables["VULKAN_SDK"] = PENDING_ROOT
    version = VULKAN_SDK_VERSION_TO_DOWNLOAD
    download_url = DOWNLOAD_URL.format(version=version, platform=PLATFORM)
    file_name = "vulkan_sdk" + FILE_SUFFIX
    found = f"found {format_version(sdks[0][1])}" if sdks and sdks[0][1] else "none found"
    directory = SDK_DIRECTORY / version

    def install() -> None:
        SDK_DIRECTORY.mkdir(parents=True, exist_ok=True)
        archive = SDK_DIRECTORY / f"vulkan_sdk-{version}{FILE_SUFFIX}"
        download_verified_sdk(version, archive)
        unpack(archive, directory)
        installed = sdk_root_in(directory)
        if not installed:
            raise SetupError(f"no {GLSLC} found in the unpacked Vulkan SDK under {directory}")
        activate(installed)
        verify()
        archive.unlink(missing_ok=True)
        variables["VULKAN_SDK"] = str(installed)

    if IS_WINDOWS:
        manual = [
            f"curl.exe -fLO {download_url}",
            f"{file_name} --root {shell_command([str(directory)])} --accept-licenses --default-answer --confirm-command install copy_only=1",
            f"setx VULKAN_SDK {shell_command([str(directory)])}",
        ]
        details = ["checksum-verified; runs LunarG's installer in copy-only mode (no registry or PATH changes)"]
    else:
        manual = [
            f"mkdir -p {shell_command([str(SDK_DIRECTORY)])} && cd {shell_command([str(SDK_DIRECTORY)])}",
            f"curl -fLO {download_url}",
            f"tar -xJf {file_name}",
            f"export VULKAN_SDK=\"$PWD/{version}/x86_64\"   # the folder that contains bin/glslc",
        ]
        details = [f"checksum-verified, unpacked under {directory}; no administrator rights needed"]
    return [Task(
        label="Vulkan SDK",
        summary=f"Vulkan SDK (provides glslc): download {version} from LunarG ({found}; Hyperion needs {minimum}+)",
        details=["a large download"] + details,
        manual_commands=manual,
        execute=install,
    )]


def verify() -> None:
    """glslc must run: a download can be unpackable yet unusable, e.g. built for a newer C library than this system has."""
    glslc = find_executable("glslc")
    if not glslc:
        raise SetupError("glslc is not on PATH; install the Vulkan SDK or set VULKAN_SDK to a folder whose bin holds it")
    result = capture([glslc, "--version"])
    if result.returncode != 0:
        raise SetupError(f"'{glslc}' does not run on this system (the SDK may need a newer system C library):\n{result.stdout}{result.stderr}")
    first_line = next((line.strip() for line in (result.stdout or "").splitlines() if line.strip()), "")
    report.ok("glslc", first_line or glslc)
