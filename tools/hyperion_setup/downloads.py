import hashlib
import re
import shutil
import tarfile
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
    
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response, open(partial, "wb") as file:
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


def first_sha256(text: str) -> str:
    """The first 64-digit hex string in `text`, for checksum answers that are a bare hash or 'hash  filename'."""
    match = re.search(r"\b[0-9a-fA-F]{64}\b", text)
    if not match:
        raise SetupError("the checksum answer holds no SHA-256 hash")
    return match.group(0).lower()


def extract_tar_xz(archive: Path, destination: Path) -> None:
    """Unpack with Python itself, so neither the tar program nor xz-utils is needed."""
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(archive, "r:xz") as tar:
            if hasattr(tarfile, "tar_filter"):
                tar.extractall(destination, filter="tar")  # keeps links and permissions; the archive's checksum was verified
            else:
                tar.extractall(destination)
    except (tarfile.TarError, OSError) as error:
        raise SetupError(f"could not unpack {archive.name}: {error}") from error
