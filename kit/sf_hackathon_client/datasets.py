"""Checksum-verified downloads for a released historical dataset."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import tempfile
import time
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from sf_hackathon_client.client import APIError, GameClient, _retry_after

_HASH = re.compile(r"[0-9a-f]{64}\Z")
_DATA_PATH = re.compile(
    r"(?:forecasts|outlook_15m|outlook_hourly|prices_hourly|prices_15m|"
    r"day_ahead_curves|base_truth_15m|thermal_notices|commodity_quotes)/[A-Za-z0-9_-]+\.parquet\Z"
)
_MANIFEST_LIMIT = 16 * 1024 * 1024
_CHUNK = 1024 * 1024
_RETRYABLE = {429, 500, 502, 503, 504}
_MAX_RETRY_DELAY = 3.0


class DownloadError(APIError):
    """Historical download failure, including validation errors and exhausted retries."""


@dataclass(frozen=True, slots=True)
class DownloadSummary:
    """Verified extracted files, including the manifest; byte counts exclude ZIP overhead."""

    game_id: str
    archive_sha256: str
    destination: Path
    files: int
    downloaded_files: int
    reused_files: int
    bytes: int
    downloaded_bytes: int
    reused_bytes: int


@dataclass(frozen=True, slots=True)
class _Item:
    path: str
    sha256: str
    url: str


def download_history(
    client: GameClient,
    destination: Path,
    *,
    timeout: float = 30.0,
    max_bytes: int = 2_000_000_000,
    max_refreshes: int = 1,
    transport: httpx.BaseTransport | None = None,
) -> DownloadSummary:
    """Download active-game history under ``destination/<archive SHA-256>``.

    Verify the ZIP, internal manifest and every extracted file before publishing.
    A retained ZIP anchors reuse of matching extracted files. Expired links may
    refresh only while the same game and archive remain active. Credentials are
    never persisted or forwarded from the API client. ``max_bytes`` bounds both
    compressed downloads and total extracted size.
    """
    try:
        return _download_history(
            client,
            destination,
            timeout=timeout,
            max_bytes=max_bytes,
            max_refreshes=max_refreshes,
            transport=transport,
        )
    except (DownloadError, ValueError, TypeError):
        raise
    except OSError:
        raise DownloadError(
            "Cannot read or write history files. Check the destination, permissions and disk space."
        ) from None


def _download_history(
    client: GameClient,
    destination: Path,
    *,
    timeout: float,
    max_bytes: int,
    max_refreshes: int,
    transport: httpx.BaseTransport | None,
) -> DownloadSummary:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes must be a positive integer")
    if isinstance(max_refreshes, bool) or not isinstance(max_refreshes, int) or max_refreshes < 0:
        raise ValueError("max_refreshes must be a non-negative integer")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be positive")

    destination = Path(destination)
    _prepare_root(destination)
    requested_game, archive = _catalogue(client.get_datasets())
    root = destination / archive.sha256
    _prepare_root(root)
    refreshes = 0

    def refresh() -> _Item:
        nonlocal refreshes
        if refreshes >= max_refreshes:
            raise DownloadError("Historical download links expired. Contact the organisers for renewed links.")
        refreshes += 1
        new_game, updated = _catalogue(client.get_datasets())
        if new_game != requested_game or updated.sha256 != archive.sha256:
            raise DownloadError("Active game or historical archive changed during download. Contact the organisers.")
        return updated

    headers = {"User-Agent": "sf-hackathon-client/0.4.9", "Accept-Encoding": "identity"}
    with httpx.Client(timeout=float(timeout), follow_redirects=False, headers=headers, transport=transport) as http:
        return _download_archive(http, root, requested_game, archive, max_bytes, refresh)


def _download_archive(http, root, game_id, archive_item, max_bytes, refresh) -> DownloadSummary:
    def specifications(content: bytes) -> list[dict[str, Any]]:
        files = _manifest(content)
        specs = [
            {"path": "manifest.json", "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}, *files,
        ]
        if sum(spec["bytes"] for spec in specs) > max_bytes:
            raise DownloadError("Historical dataset exceeds max_bytes. Check free disk space before raising the limit.")
        return specs

    def matching(specs: list[dict[str, Any]]) -> set[str]:
        reused = set()
        for spec in specs:
            target = _target(root, spec["path"])
            if target.exists():
                size, checksum = _file_identity(target, spec["bytes"])
                if size == spec["bytes"] and checksum == spec["sha256"]:
                    reused.add(spec["path"])
        return reused

    def summary(specs, reused):
        total = sum(spec["bytes"] for spec in specs)
        reused_bytes = sum(spec["bytes"] for spec in specs if spec["path"] in reused)
        return DownloadSummary(
            game_id=game_id, archive_sha256=archive_item.sha256, destination=root,
            files=len(specs), downloaded_files=len(specs) - len(reused), reused_files=len(reused),
            bytes=total, downloaded_bytes=total - reused_bytes, reused_bytes=reused_bytes,
        )

    # A checksum-verified retained ZIP binds the manifest to the API's archive
    # checksum. Never trust an extracted manifest alone when reusing local files.
    cached_archive = _target(root, "history.zip")
    with tempfile.TemporaryDirectory(prefix=".history-", dir=root) as name:
        staging = Path(name)
        archive_path = cached_archive
        if not cached_archive.exists() or _file_identity(cached_archive, max_bytes)[1] != archive_item.sha256:
            _obtain(http, staging / "history.zip", archive_item, max_bytes, refresh)
            archive_path = staging / "history.zip"
        extracted = staging / "extracted"
        extracted.mkdir(mode=0o700)
        try:
            with zipfile.ZipFile(archive_path) as archive:
                members = archive.infolist()
                if not 2 <= len(members) <= 1001:
                    raise DownloadError("Historical ZIP has an unexpected member inventory")
                seen = set()
                for member in members:
                    mode = stat.S_IFMT(member.external_attr >> 16)
                    if (
                        (member.filename != "manifest.json" and _DATA_PATH.fullmatch(member.filename) is None)
                        or member.filename in seen
                        or member.orig_filename != member.filename
                        or member.is_dir()
                        or member.external_attr & 0x10
                        or mode not in {0, stat.S_IFREG}
                        or member.flag_bits & 1
                    ):
                        raise DownloadError("Historical ZIP contains an unsafe or unexpected member")
                    seen.add(member.filename)
                if "manifest.json" not in seen:
                    raise DownloadError("Historical ZIP has no manifest")
                if sum(member.file_size for member in members) > max_bytes:
                    raise DownloadError("Historical ZIP exceeds max_bytes when extracted")
                if sum(member.compress_size for member in members) > max_bytes:
                    raise DownloadError("Historical ZIP exceeds max_bytes when compressed")
                manifest_member = archive.getinfo("manifest.json")
                if manifest_member.file_size > min(_MANIFEST_LIMIT, max_bytes):
                    raise DownloadError("Historical manifest exceeds its size limit")
                content = archive.read(manifest_member)
                specs = specifications(content)
                if seen != {spec["path"] for spec in specs}:
                    raise DownloadError("Historical ZIP differs from the manifest inventory")
                for spec in specs:
                    if archive.getinfo(spec["path"]).file_size != spec["bytes"]:
                        raise DownloadError(f"Historical ZIP member has the wrong size: {spec['path']}")
                reused = matching(specs)
                if archive_path == cached_archive and len(reused) == len(specs):
                    return summary(specs, reused)
                for spec in specs:
                    member = archive.getinfo(spec["path"])
                    target = _target(extracted, spec["path"])
                    digest = hashlib.sha256()
                    size = 0
                    with archive.open(member) as source, target.open("xb") as output:
                        for chunk in iter(lambda: source.read(_CHUNK), b""):
                            size += len(chunk)
                            if size > spec["bytes"]:
                                raise DownloadError("Historical ZIP member exceeds its size limit")
                            output.write(chunk)
                            digest.update(chunk)
                    if size != spec["bytes"] or digest.hexdigest() != spec["sha256"]:
                        raise DownloadError(f"Historical ZIP member checksum or size mismatch: {spec['path']}")
        except DownloadError:
            raise
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zlib.error):
            raise DownloadError("Historical ZIP is invalid or unsupported") from None
        if archive_path != cached_archive:
            archive_path.replace(cached_archive)
        for spec in specs:
            if spec["path"] not in reused:
                target = _target(root, spec["path"])
                (extracted / spec["path"]).replace(target)
        return summary(specs, reused)


def _uuid(value: UUID | str) -> str:
    try:
        return str(value if isinstance(value, UUID) else UUID(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("game_id must be a UUID") from error


def _prepare_root(root: Path) -> None:
    if root.exists() and (root.is_symlink() or not root.is_dir()):
        raise DownloadError("Choose a download directory that is not a file or symbolic link")
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise DownloadError("Choose a download directory that is not a symbolic link")


def _catalogue(payload: dict[str, Any]) -> tuple[str, _Item]:
    if not isinstance(payload, dict):
        raise DownloadError("Historical catalogue is invalid")
    try:
        game_id = _uuid(payload.get("game_id"))
    except ValueError:
        raise DownloadError("Historical catalogue has an invalid game identity") from None
    entry = payload.get("archive")
    if not isinstance(entry, dict):
        raise DownloadError("Historical catalogue has no archive")
    path, checksum, url = entry.get("path"), entry.get("sha256"), entry.get("url")
    if path != "history.zip":
        raise DownloadError("Historical catalogue contains an unapproved archive path")
    if not isinstance(checksum, str) or _HASH.fullmatch(checksum) is None:
        raise DownloadError("Historical catalogue has an invalid archive checksum")
    if not isinstance(url, str):
        raise DownloadError("Historical catalogue has an invalid download URL")
    _download_url(url)
    return game_id, _Item(path, checksum, url)


def _download_url(url: str) -> None:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise DownloadError("Historical catalogue contains an invalid download URL") from None
    if parsed.username or parsed.password or parsed.fragment or not parsed.hostname or port is not None and port <= 0:
        raise DownloadError("Historical catalogue contains an invalid download URL")
    if parsed.scheme == "https":
        return
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "::1", "localhost"}:
        return
    raise DownloadError("Historical download URLs must use HTTPS")


def _target(root: Path, relative: str) -> Path:
    target = root.joinpath(*relative.split("/"))
    current = root
    for part in relative.split("/")[:-1]:
        current = current / part
        if current.exists() and (current.is_symlink() or not current.is_dir()):
            raise DownloadError(f"Historical destination path is unsafe: {relative}")
        current.mkdir(exist_ok=True)
    if target.is_symlink() or target.exists() and not target.is_file():
        raise DownloadError(f"Historical destination path is unsafe: {relative}")
    return target


def _obtain(http: httpx.Client, target: Path, item: _Item, limit: int, refresh) -> None:
    for attempt in range(3):
        try:
            with http.stream("GET", item.url) as response:
                if response.status_code in {401, 403}:
                    updated = refresh()
                    if updated.url == item.url or attempt == 2:
                        raise DownloadError(
                            "Historical download links expired. Contact the organisers for renewed links."
                        )
                    item = updated
                    continue
                if response.is_redirect:
                    raise DownloadError("Historical download redirected: history.zip")
                if response.status_code >= 400:
                    if response.status_code in _RETRYABLE and attempt < 2:
                        _wait(attempt, response)
                        continue
                    raise DownloadError(f"Historical download failed with HTTP {response.status_code}: history.zip")
                _stream_to_temporary(response, target, limit, item.sha256)
        except DownloadError:
            raise
        except httpx.HTTPError:
            if attempt < 2:
                _wait(attempt, None)
                continue
            raise DownloadError("Historical download failed after retries: history.zip. Rerun to retry.") from None
        return


def _wait(attempt: int, response: httpx.Response | None) -> None:
    requested = _retry_after(response) if response is not None else None
    delay = min(requested, _MAX_RETRY_DELAY) if requested is not None else min(0.25 * (2**attempt), _MAX_RETRY_DELAY)
    if delay > 0:
        time.sleep(delay)


def _stream_to_temporary(
    response: httpx.Response, target: Path, limit: int, expected_checksum: str
) -> None:
    descriptor, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".part", dir=target.parent)
    temporary = Path(name)
    digest = hashlib.sha256()
    size = 0
    try:
        with os.fdopen(descriptor, "wb") as stream:
            for chunk in response.iter_bytes(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise DownloadError("Historical file exceeds its size limit: history.zip")
                stream.write(chunk)
                digest.update(chunk)
            stream.flush()
            os.fsync(stream.fileno())
        if digest.hexdigest() != expected_checksum:
            raise DownloadError("Historical file checksum mismatch: history.zip. Rerun to download it again.")
        os.chmod(temporary, 0o600)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _file_identity(path: Path, limit: int) -> tuple[int, str | None]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            size += len(chunk)
            if size > limit:
                return size, None
            digest.update(chunk)
    return size, digest.hexdigest()


def _manifest(content: bytes) -> list[dict[str, Any]]:
    try:
        value = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DownloadError("Historical manifest is not valid JSON") from None
    files = value.get("files") if isinstance(value, dict) else None
    if not isinstance(files, list) or not 1 <= len(files) <= 1000:
        raise DownloadError("Historical manifest has no valid file inventory")
    result = []
    seen = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise DownloadError("Historical manifest contains an invalid file")
        path, checksum, size = entry.get("path"), entry.get("sha256"), entry.get("bytes")
        if (
            not isinstance(path, str)
            or _DATA_PATH.fullmatch(path) is None
            or path in seen
            or not isinstance(checksum, str)
            or _HASH.fullmatch(checksum) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise DownloadError("Historical manifest contains invalid file metadata")
        seen.add(path)
        result.append({"path": path, "sha256": checksum, "bytes": size})
    return result
