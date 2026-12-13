import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List

from .report import SetupError
from .shell import capture, find_executable


class PackageManager(ABC):
    name: str
    packages: List[str]
    refresh_command: List[str]
    install_prefix: List[str]

    def install_command(self, packages: List[str]) -> List[str]:
        return self.install_prefix + packages

    @abstractmethod
    def is_installed(self, package: str) -> bool: ...

    @abstractmethod
    def preview(self, packages: List[str]) -> List[str]:
        """Lines describing what installing `packages` would change beyond the packages themselves."""


def parse_apt_simulation(output: str) -> Dict[str, List[str]]:
    """Sort the 'Inst'/'Remv' lines of `apt-get --simulate` into new installs, upgrades of installed packages, and removals."""
    changes: Dict[str, List[str]] = {"install": [], "upgrade": [], "remove": []}
    for line in output.splitlines():
        install = re.match(r"Inst (\S+)( \[[^\]]+\])? \(", line)
        remove = re.match(r"Remv (\S+)", line)
        if install:
            changes["upgrade" if install.group(2) else "install"].append(install.group(1))
        elif remove:
            changes["remove"].append(remove.group(1))
    return changes


class Apt(PackageManager):
    name = "apt"
    refresh_command = ["apt-get", "update"]
    install_prefix = ["apt-get", "install", "-y", "--no-install-recommends"]
    packages = [
        "build-essential", "make", "ca-certificates", "curl", "git", "zip", "unzip", "tar", "pkg-config", "python3",
        "xorg-dev", "libxinerama-dev", "libxcursor-dev", "libglu1-mesa-dev", "libwayland-dev", "libxkbcommon-dev",
        "libvulkan-dev",
    ]

    def is_installed(self, package: str) -> bool:
        result = capture(["dpkg-query", "-W", "-f=${db:Status-Status}", package])
        return result.stdout.strip() == "installed"

    def preview(self, packages: List[str]) -> List[str]:
        result = capture(["apt-get", "--simulate", "install", "--no-install-recommends"] + packages)
        if result.returncode != 0:
            return ["(cannot preview the full change list: this machine's package lists are empty or stale; they are refreshed first)"]
        changes = parse_apt_simulation(result.stdout)
        lines = [f"apt will install {len(changes['install'])} package(s) in total, including dependencies"]
        if changes["upgrade"]:
            lines.append(f"and upgrade {len(changes['upgrade'])} installed package(s): {', '.join(changes['upgrade'])}")
        if changes["remove"]:
            lines.append(f"WARNING: it would REMOVE: {', '.join(changes['remove'])}")
        return lines


class Dnf(PackageManager):
    name = "dnf"
    refresh_command = ["dnf", "makecache"]
    install_prefix = ["dnf", "install", "-y"]
    packages = [
        "gcc-c++", "make", "ca-certificates", "curl", "git", "zip", "unzip", "tar", "pkgconf-pkg-config", "python3",
        "libXinerama-devel", "libXcursor-devel", "libXi-devel", "libXrandr-devel", "mesa-libGLU-devel", "wayland-devel",
        "libxkbcommon-devel", "vulkan-loader-devel",
    ]

    def is_installed(self, package: str) -> bool:
        # --whatprovides also accepts curl-minimal in place of curl.
        return capture(["rpm", "-q", "--whatprovides", package]).returncode == 0

    def preview(self, packages: List[str]) -> List[str]:
        output = capture(["dnf", "install", "--assumeno"] + packages).stdout.splitlines()
        summary_start = next((index for index, line in enumerate(output) if "Transaction Summary" in line), None)
        if summary_start is None:
            return ["(cannot preview the full change list; dnf lists it when it runs)"]
        return [line.strip() for line in output[summary_start + 1:summary_start + 7] if line.strip()]


PACKAGE_MANAGER_BY_DISTRO_ID: Dict[str, PackageManager] = {
    "debian": Apt(), "ubuntu": Apt(),
    "fedora": Dnf(), "rhel": Dnf(), "centos": Dnf(),
}


def read_os_release(path: str = "/etc/os-release") -> Dict[str, str]:
    values: Dict[str, str] = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for line in lines:
        key, separator, value = line.partition("=")
        if separator:
            values[key] = value.strip().strip("\"'")
    return values


def detect_package_manager(os_release: Dict[str, str]) -> PackageManager:
    """Derivatives (Mint, Pop!_OS, Rocky, Alma, ...) are matched through ID_LIKE."""
    for distro_id in [os_release.get("ID", "")] + os_release.get("ID_LIKE", "").split():
        if distro_id in PACKAGE_MANAGER_BY_DISTRO_ID:
            return PACKAGE_MANAGER_BY_DISTRO_ID[distro_id]
    raise SetupError(
        f"unsupported distro '{os_release.get('PRETTY_NAME', 'unknown')}'. Supported: Debian/Ubuntu and relatives (apt), "
        "Fedora/RHEL and relatives (dnf). Install the equivalents of the packages in tools/hyperion_setup/linux_packages.py yourself"
    )


def as_administrator(command: List[str]) -> List[str]:
    if os.geteuid() == 0:
        return command
    if not find_executable("sudo"):
        raise SetupError("installing packages needs root: run as root or install sudo")
    return ["sudo"] + command
