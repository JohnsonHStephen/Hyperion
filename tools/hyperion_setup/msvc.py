import os
import tempfile
from pathlib import Path
from typing import Dict, Optional

from .report import SetupError
from .shell import capture

CPP_TOOLS_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"


def find_visual_studio_with_cpp_tools() -> Optional[Path]:
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return None
    result = capture([str(vswhere), "-latest", "-products", "*", "-requires", CPP_TOOLS_COMPONENT, "-property", "installationPath"])
    path = result.stdout.strip()
    return Path(path) if result.returncode == 0 and path else None


def parse_environment_listing(listing: str) -> Dict[str, str]:
    """Parse the output of cmd's `set`; its hidden '=C:=C:\\' entries have no name and are skipped."""
    variables = {}
    for line in listing.splitlines():
        name, separator, value = line.partition("=")
        if separator and name:
            variables[name] = value
    return variables


def load_msvc_environment(visual_studio: Path, arch: str) -> None:
    """Run VsDevCmd.bat and copy its environment into this process; the Windows presets call cl.exe directly."""
    dev_cmd = visual_studio / "Common7" / "Tools" / "VsDevCmd.bat"
    if not dev_cmd.is_file():
        raise SetupError(f"{dev_cmd} is missing; repair the Visual Studio installation")
    batch_script = f'@echo off\r\ncall "{dev_cmd}" -arch={arch} -host_arch=x64 -no_logo\r\nif errorlevel 1 exit /b 1\r\nset\r\n'
    environment_without_previous_msvc = {name: value for name, value in os.environ.items() if not name.upper().startswith("VSCMD_")}
    with tempfile.TemporaryDirectory() as directory:
        # A relative script name sidesteps cmd.exe's quoting rules for paths containing spaces.
        (Path(directory) / "load_msvc.bat").write_text(batch_script)
        result = capture(["cmd.exe", "/d", "/c", "load_msvc.bat"], cwd=Path(directory), env=environment_without_previous_msvc)
    if result.returncode != 0:
        raise SetupError(f"VsDevCmd.bat failed for {arch}; restart Windows if an installer asked for it, then rerun")
    os.environ.update(parse_environment_listing(result.stdout))
