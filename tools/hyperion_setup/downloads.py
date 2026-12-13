import hashlib
import re
import shutil
import urllib.request
from pathlib import Path

from .report import SetupError
from .shell import run

TIMEOUT_SECONDS = 60


def fetch_text(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8", errors="replace")
    except OSError as error:
        raise SetupError(f"could not fetch {url}: {error}") from error


def download_file(url: str, destination: Path) -> None:
    print(f"+ download {url}", flush=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response, open(partial, "wb") as file:
            shutil.copyfileobj(response, file)
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise SetupError(f"could not download {url}: {error}") from error
    partial.replace(destination)


def expected_sha256(checksum_listing: str, filename: str) -> str:
    """Read the hash for `filename` from '<sha256>  <filename>' lines."""
    for line in checksum_listing.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+?)\s*", line)
        if match and match.group(2) == filename:
            return match.group(1).lower()
    raise SetupError(f"no SHA-256 listed for {filename}")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download_verified(url: str, checksum_listing_url: str, destination: Path) -> None:
    download_file(url, destination)
    expected = expected_sha256(fetch_text(checksum_listing_url), destination.name)
    if sha256_of(destination) != expected:
        destination.unlink()
        raise SetupError(f"{destination.name} failed its SHA-256 check")


def extract_tar_gz(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    run(["tar", "-xzf", str(archive), "-C", str(destination)])
