#!/usr/bin/env python3
"""Check what Hyperion needs to build, install the missing parts with your consent, and run the CMake configure preset.

Run from anywhere (Python 3.8 or newer):
    python bootstrap.py                              # debug; on Windows x64
    python bootstrap.py --config release
    python bootstrap.py --arch x86 --config release  # Windows only
    python bootstrap.py --preset NAME                # any configure preset in CMakePresets.json
    python bootstrap.py --yes                        # install without asking
    python bootstrap.py --force                      # for build servers: never ask or pause, skip the warnings and verification
"""

import argparse
import sys
import traceback
from pathlib import Path

if sys.version_info < (3, 8):
    sys.exit("Python 3.8 or newer is required.")

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

from hyperion_setup.report import SetupError  # noqa: E402

try:
    from hyperion_setup import prerequisites  # noqa: E402,F401  (fails here, with a clear message, if prerequisites.json is broken)
except SetupError as error:
    sys.exit(f"FAILED: {error}")

from hyperion_setup import preflight, presets, vcpkg  # noqa: E402
from hyperion_setup.linux import LinuxPlatform  # noqa: E402
from hyperion_setup.plan import InstallDeclined, Platform, run_with_consent  # noqa: E402
from hyperion_setup.report import report  # noqa: E402
from hyperion_setup.shell import IS_WINDOWS, run  # noqa: E402
from hyperion_setup.windows import WindowsPlatform  # noqa: E402

EXIT_OK, EXIT_FAILED, EXIT_DECLINED = 0, 1, 2
MAX_INSTALL_ROUNDS = 3


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install Hyperion's build prerequisites and configure the project.")
    parser.add_argument("--config", choices=("debug", "release"), help="build configuration (default: debug)")
    parser.add_argument("--arch", choices=("x64", "x86"), help="Windows target architecture (default: x64)")
    parser.add_argument("--preset", help="configure preset to run instead of the one --config and --arch select")
    parser.add_argument("--yes", action="store_true", help="install whatever is missing without asking first")
    parser.add_argument(
        "-f", "--force", action="store_true",
        help="for build servers: implies --yes and --no-pause, and skips the warnings and the verification steps; the exit code is the result",
    )
    parser.add_argument("--no-pause", action="store_true", help="exit without waiting for Enter")
    arguments = parser.parse_args()
    if arguments.preset and (arguments.config or arguments.arch):
        parser.error("--preset cannot be combined with --config or --arch")
    if arguments.arch and not IS_WINDOWS:
        parser.error("--arch only applies to Windows")
    return arguments


def choose_preset(arguments: argparse.Namespace) -> str:
    return arguments.preset or presets.default_preset(arguments.arch or presets.DEFAULT_ARCHITECTURE, arguments.config or "debug")


def install_what_is_missing(platform: Platform, assume_yes: bool) -> None:
    """Planning again after each round catches what an install made visible, such as tools that ship with Visual Studio."""
    for _ in range(MAX_INSTALL_ROUNDS):
        tasks = platform.plan()
        if not tasks:
            return
        run_with_consent(tasks, assume_yes)
    leftover = ", ".join(task.label for task in platform.plan())
    if leftover:
        raise SetupError(f"still missing after installing: {leftover}")


def configure(preset: str) -> None:
    run(["cmake", "--preset", preset])
    report.ok("CMake configure", f"{preset} (vcpkg triplet {presets.vcpkg_triplet(preset)})")


def next_step_message(preset: str) -> str:
    build_command = f"cmake --build {presets.binary_directory(preset)}"
    if IS_WINDOWS:
        return f"Build from a Developer Command Prompt with: {build_command}\n(or open this folder in Visual Studio and select the {preset} preset)"
    return f"Build with: {build_command}"


def main() -> int:
    arguments = parse_arguments()
    preset = choose_preset(arguments)
    headline = None
    exit_code = EXIT_OK
    try:
        presets.require_defined(preset)
        platform: Platform = (
            WindowsPlatform(presets.architecture_of(preset), arguments.force) if IS_WINDOWS else LinuxPlatform(arguments.force)
        )
        if not arguments.force:
            preflight.check(preset, vcpkg.chosen_root())
        install_what_is_missing(platform, arguments.yes or arguments.force)
        platform.prepare_for_configure(verify=not arguments.force)
        configure(preset)
    except InstallDeclined as declined:
        headline, exit_code = str(declined), EXIT_DECLINED
    except SetupError as error:
        headline, exit_code = f"FAILED: {error}", EXIT_FAILED
    except KeyboardInterrupt:
        headline, exit_code = "FAILED: cancelled", EXIT_FAILED
    except Exception as error:
        traceback.print_exc()
        headline, exit_code = f"FAILED: unexpected error: {error}", EXIT_FAILED

    report.print_summary(headline, next_step_message(preset))
    if not (arguments.no_pause or arguments.force) and sys.stdin.isatty():
        input("\nPress Enter to exit...")
    return exit_code


if __name__ == "__main__":
    if sys.platform not in ("win32", "linux"):
        sys.exit("Only Windows and Linux are supported.")
    sys.exit(main())
