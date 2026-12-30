"""Download, verify and convert the recordings."""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

import httpx
import structlog
from joblib import Parallel, delayed

from bearingsense.data.catalog import ALL_BEARINGS, LEARNING_BEARINGS
from bearingsense.data.quality import QualityReport, check_and_repair
from bearingsense.data.raw import read_folder
from bearingsense.data.recording import RecordingError

log = structlog.get_logger(__name__)

MIRROR_COMMIT = "129d43e0aa71e1da992bb4c0f69d54fd990c58cf"
MIRROR_URL = (
    "https://codeload.github.com/Lucky-Loek/ieee-phm-2012-data-challenge-dataset/zip/"
    + MIRROR_COMMIT
)
ARCHIVE_DIGEST = "9dba4c45cce3fbc221207f19123301eafbcb28dc54964c5511fe3c884ffcb21b"
CHUNK_BYTES = 1 << 20
TIMEOUT_S = 60.0


def sha256_of(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def download(destination: Path, url: str = MIRROR_URL) -> Path:
    """Stream the archive to disk; an existing file is kept."""
    if destination.exists():
        log.info("archive_already_present", path=str(destination))
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(".part")
    with (
        httpx.stream("GET", url, follow_redirects=True, timeout=TIMEOUT_S) as response,
        partial.open("wb") as handle,
    ):
        response.raise_for_status()
        for chunk in response.iter_bytes(CHUNK_BYTES):
            handle.write(chunk)
    partial.replace(destination)
    return destination


def member_digest(archive: Path) -> str:
    """SHA-256 over the names and the content of the recordings, whatever the zip looks like."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(archive) as bundle:
        members = {
            "/".join(Path(info.filename).parts[-3:]): info
            for info in bundle.infolist()
            if info.filename.endswith(".csv")
        }
        for name in sorted(members):
            content = hashlib.sha256(bundle.read(members[name])).hexdigest()
            digest.update(f"{name}:{content}\n".encode())
    return digest.hexdigest()


def verify(archive: Path) -> None:
    """Check the archive content against the pinned digest."""
    digest = member_digest(archive)
    if digest != ARCHIVE_DIGEST:
        raise RecordingError(
            f"{archive} does not match the expected content ({digest}). "
            "Delete it and run the command again."
        )


def remove_raw(raw_dir: Path) -> None:
    """Delete the extracted CSV files, which the Parquet recordings replace."""
    for subset in ("Learning_set", "Full_Test_Set", "Test_set"):
        shutil.rmtree(raw_dir / subset, ignore_errors=True)


def extract(archive: Path, destination: Path) -> Path:
    """Extract the CSV files only, refusing paths that leave the destination."""
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            if not info.filename.endswith(".csv"):
                continue
            target = (root / Path(*Path(info.filename).parts[-3:])).resolve()
            if not target.is_relative_to(root):
                raise RecordingError(f"Unsafe path in archive: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(info) as source, target.open("wb") as sink:
                shutil.copyfileobj(source, sink)
    return destination


def raw_folder(raw_dir: Path, bearing_id: str) -> Path:
    """Return the folder with the full recording of a bearing."""
    subset = "Learning_set" if bearing_id in LEARNING_BEARINGS else "Full_Test_Set"
    return raw_dir / subset / bearing_id


def _convert_one(raw_dir: Path, output_dir: Path, bearing_id: str) -> QualityReport:
    recording, report = check_and_repair(read_folder(raw_folder(raw_dir, bearing_id)))
    recording.save(output_dir / f"{bearing_id}.parquet")
    return report


def convert_all(
    raw_dir: Path, output_dir: Path, jobs: int = 4, bearings: Iterable[str] = ALL_BEARINGS
) -> list[QualityReport]:
    """Convert every bearing to Parquet in parallel and write a manifest."""
    names = list(bearings)
    reports: list[QualityReport] = Parallel(n_jobs=jobs)(
        delayed(_convert_one)(raw_dir, output_dir, name) for name in names
    )
    manifest = {
        report.bearing_id: {
            **asdict(report),
            "sha256": sha256_of(output_dir / f"{report.bearing_id}.parquet"),
        }
        for report in reports
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return reports
