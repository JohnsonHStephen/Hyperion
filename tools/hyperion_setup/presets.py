import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .prerequisites import DEFAULT_ARCHITECTURE
from .report import SetupError
from .shell import IS_WINDOWS, REPO_ROOT

PRESETS_FILE = REPO_ROOT / "CMakePresets.json"


def default_preset(arch: str, config: str) -> str:
    return f"{arch}-{config}" if IS_WINDOWS else f"linux-{config}"


def binary_directory(preset: str) -> Path:
    """Matches 'binaryDir' in CMakePresets.json."""
    return REPO_ROOT / "out" / "build" / preset


def load_configure_presets() -> Dict[str, Dict[str, Any]]:
    if not PRESETS_FILE.is_file():
        raise SetupError(f"{PRESETS_FILE} not found; the repository root is {REPO_ROOT}")
    try:
        # Visual Studio saves this file with a byte-order mark, which only the utf-8-sig codec accepts.
        contents = json.loads(PRESETS_FILE.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise SetupError(f"{PRESETS_FILE.name} is not valid JSON: {error}") from error
    return {entry["name"]: entry for entry in contents.get("configurePresets", [])}


def require_defined(preset: str) -> None:
    configure_presets = load_configure_presets()
    runnable = [name for name, entry in configure_presets.items() if not entry.get("hidden")]
    if preset not in runnable:
        raise SetupError(f"no configure preset '{preset}' (available: {', '.join(runnable)}); see --preset")


def architecture_of(preset: str) -> str:
    """The preset's own 'architecture', or the nearest ancestor's."""
    configure_presets = load_configure_presets()

    def search(name: str) -> Optional[str]:
        entry = configure_presets.get(name, {})
        architecture = entry.get("architecture")
        if architecture:
            return architecture["value"] if isinstance(architecture, dict) else architecture
        parents: List[str] = entry.get("inherits", [])
        for parent in [parents] if isinstance(parents, str) else parents:
            found = search(parent)
            if found:
                return found
        return None

    return search(preset) or DEFAULT_ARCHITECTURE


def vcpkg_triplet(preset: str) -> str:
    cache = binary_directory(preset) / "CMakeCache.txt"
    prefix = "VCPKG_TARGET_TRIPLET:STRING="
    for line in cache.read_text(encoding="utf-8", errors="replace").splitlines() if cache.is_file() else []:
        if line.startswith(prefix):
            return line[len(prefix):]
    return "unknown"
