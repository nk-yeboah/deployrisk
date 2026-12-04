"""Bounded, traversal-safe extraction for uploaded repository archives."""

from __future__ import annotations

import stat
import tarfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import BinaryIO


class InvalidArchive(ValueError):
    """Raised when an uploaded archive is malformed or unsafe."""


def archive_format(filename: str, content_type: str | None) -> str:
    """Validate the declared extension and optional MIME type."""
    lowered = filename.lower()
    if lowered.endswith(".zip"):
        expected = {
            "application/zip",
            "application/x-zip-compressed",
            "application/octet-stream",
        }
        format_name = "zip"
    elif lowered.endswith(".tar.gz"):
        expected = {
            "application/gzip",
            "application/x-gzip",
            "application/x-compressed-tar",
            "application/x-tar",
            "application/octet-stream",
        }
        format_name = "tar.gz"
    else:
        raise InvalidArchive("Only .zip and .tar.gz archives are supported.")

    if content_type and content_type.lower().split(";", 1)[0].strip() not in expected:
        raise InvalidArchive("The archive MIME type does not match its supported format.")
    return format_name


def _member_destination(root: Path, name: str) -> tuple[Path, bool]:
    """Resolve a POSIX archive member and reject cross-platform path escapes."""
    if not name or "\x00" in name or "\\" in name:
        raise InvalidArchive("The archive contains an invalid member path.")
    windows_path = PureWindowsPath(name)
    posix_path = PurePosixPath(name)
    parts = name.rstrip("/").split("/")
    if (
        posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or ":" in name
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise InvalidArchive("The archive contains an unsafe member path.")
    destination = root.joinpath(*posix_path.parts)
    try:
        destination.resolve(strict=False).relative_to(root.resolve())
    except ValueError as exc:
        raise InvalidArchive("The archive contains an unsafe member path.") from exc
    return destination, name.endswith("/")


def _validate_no_file_directory_conflicts(
    validated: list[tuple[Path, bool]],
    destination: Path,
) -> None:
    """Reject archives that encode one path as both a file and a directory."""
    file_paths = {
        path.relative_to(destination).as_posix().casefold()
        for path, is_directory in validated
        if not is_directory
    }
    for path, is_directory in validated:
        relative = path.relative_to(destination).as_posix().casefold()
        parts = relative.split("/")
        parents = ("/".join(parts[:index]) for index in range(1, len(parts)))
        if any(parent in file_paths for parent in parents):
            raise InvalidArchive("The archive contains conflicting file and directory paths.")
        if not is_directory and any(
            file_path.startswith(relative + "/") for file_path in file_paths
        ):
            raise InvalidArchive("The archive contains conflicting file and directory paths.")


def _copy_bounded(source: BinaryIO, destination: Path, remaining: int) -> int:
    """Copy one member while enforcing the actual decompressed size limit."""
    copied = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        while chunk := source.read(64 * 1024):
            copied += len(chunk)
            if copied > remaining:
                raise InvalidArchive("The archive exceeds the extraction size limit.")
            output.write(chunk)
    return copied


def _extract_zip(
    archive_path: Path,
    destination: Path,
    max_extracted_bytes: int,
    max_archive_files: int,
) -> None:
    try:
        archive = zipfile.ZipFile(archive_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise InvalidArchive("The uploaded file is not a valid ZIP archive.") from exc

    with archive:
        members = archive.infolist()
        if len(members) > max_archive_files:
            raise InvalidArchive("The archive contains too many members.")
        declared_size = 0
        seen: set[str] = set()
        validated: list[tuple[zipfile.ZipInfo, Path, bool]] = []
        path_types: list[tuple[Path, bool]] = []
        for member in members:
            path, trailing_directory = _member_destination(destination, member.filename)
            key = path.relative_to(destination).as_posix().casefold()
            if key in seen:
                raise InvalidArchive("The archive contains duplicate member paths.")
            seen.add(key)
            mode = member.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
                raise InvalidArchive("Symbolic links and special files are not allowed.")
            is_directory = member.is_dir() or trailing_directory or file_type == stat.S_IFDIR
            if member.flag_bits & 0x1:
                raise InvalidArchive("Encrypted archive members are not supported.")
            if is_directory and member.file_size:
                raise InvalidArchive("Invalid directory entry in archive.")
            if not is_directory:
                declared_size += member.file_size
                if declared_size > max_extracted_bytes:
                    raise InvalidArchive("The archive exceeds the extraction size limit.")
            validated.append((member, path, is_directory))
            path_types.append((path, is_directory))
        _validate_no_file_directory_conflicts(path_types, destination)

        actual_size = 0
        for member, path, is_directory in validated:
            if is_directory:
                path.mkdir(parents=True, exist_ok=True)
                continue
            with archive.open(member) as source:
                actual_size += _copy_bounded(
                    source,
                    path,
                    max_extracted_bytes - actual_size,
                )


def _extract_tar_gz(
    archive_path: Path,
    destination: Path,
    max_extracted_bytes: int,
    max_archive_files: int,
) -> None:
    try:
        archive = tarfile.open(archive_path, mode="r:gz")
    except (OSError, tarfile.TarError) as exc:
        raise InvalidArchive("The uploaded file is not a valid .tar.gz archive.") from exc

    with archive:
        members = []
        for member in archive:
            members.append(member)
            if len(members) > max_archive_files:
                raise InvalidArchive("The archive contains too many members.")
        declared_size = 0
        seen: set[str] = set()
        validated: list[tuple[tarfile.TarInfo, Path, bool]] = []
        path_types: list[tuple[Path, bool]] = []
        for member in members:
            path, _ = _member_destination(destination, member.name)
            key = path.relative_to(destination).as_posix().casefold()
            if key in seen:
                raise InvalidArchive("The archive contains duplicate member paths.")
            seen.add(key)
            if not (member.isfile() or member.isdir()):
                raise InvalidArchive("Symbolic links and special files are not allowed.")
            if member.isdir() and member.size:
                raise InvalidArchive("Invalid directory entry in archive.")
            if member.isfile():
                declared_size += member.size
                if declared_size > max_extracted_bytes:
                    raise InvalidArchive("The archive exceeds the extraction size limit.")
            validated.append((member, path, member.isdir()))
            path_types.append((path, member.isdir()))
        _validate_no_file_directory_conflicts(path_types, destination)

        actual_size = 0
        for member, path, is_directory in validated:
            if is_directory:
                path.mkdir(parents=True, exist_ok=True)
                continue
            source = archive.extractfile(member)
            if source is None:
                raise InvalidArchive("The archive contains an unreadable file.")
            with source:
                actual_size += _copy_bounded(
                    source,
                    path,
                    max_extracted_bytes - actual_size,
                )


def extract_archive(
    archive_path: Path,
    format_name: str,
    destination: Path,
    max_extracted_bytes: int,
    max_archive_files: int,
) -> Path:
    """Extract a validated archive without following links or escaping destination."""
    destination.mkdir(parents=True, exist_ok=True)
    try:
        if format_name == "zip":
            if not zipfile.is_zipfile(archive_path):
                raise InvalidArchive("The uploaded file is not a valid ZIP archive.")
            _extract_zip(archive_path, destination, max_extracted_bytes, max_archive_files)
        elif format_name == "tar.gz":
            with archive_path.open("rb") as source:
                if source.read(2) != b"\x1f\x8b":
                    raise InvalidArchive("The uploaded file is not a valid .tar.gz archive.")
            _extract_tar_gz(archive_path, destination, max_extracted_bytes, max_archive_files)
        else:
            raise InvalidArchive("Unsupported archive format.")
    except (
        OSError,
        EOFError,
        RuntimeError,
        tarfile.TarError,
        zipfile.BadZipFile,
        zlib.error,
    ) as exc:
        raise InvalidArchive("The archive could not be extracted safely.") from exc

    children = list(destination.iterdir())
    if len(children) == 1 and children[0].is_dir() and not children[0].is_symlink():
        return children[0]
    return destination


def save_upload(source: BinaryIO, destination: Path, max_upload_bytes: int) -> int:
    """Copy an upload to a server-chosen path while enforcing its byte limit."""
    copied = 0
    with destination.open("xb") as output:
        while chunk := source.read(64 * 1024):
            copied += len(chunk)
            if copied > max_upload_bytes:
                raise InvalidArchive("The uploaded archive exceeds the size limit.")
            output.write(chunk)
    return copied
