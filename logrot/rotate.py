'''Size-triggered rotation, gzip archiving and retention pruning.'''

from __future__ import annotations

import gzip
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from logrot.store import Ledger, Rotation


class RotationError(RuntimeError):
    '''Raised when a rotation request cannot be satisfied.'''


@dataclass(frozen=True)
class Plan:
    '''Outcome of comparing a log file against the size threshold.'''

    source: Path
    size_bytes: int
    should_rotate: bool
    reason: str


def plan_rotation(source: Path, max_bytes: int) -> Plan:
    '''Decide whether *source* should be archived.'''
    if max_bytes <= 0:
        raise RotationError('max_bytes must be positive')
    if not source.exists():
        return Plan(source, 0, False, 'missing')
    size = source.stat().st_size
    if size == 0:
        return Plan(source, 0, False, 'empty')
    if size < max_bytes:
        return Plan(source, size, False, 'below-threshold')
    return Plan(source, size, True, 'threshold-reached')


def _stamp(now: datetime | None = None) -> str:
    moment = now or datetime.now(timezone.utc)
    return moment.strftime('%Y%m%dT%H%M%SZ')


def _next_archive(source: Path, stamp: str) -> Path:
    candidate = source.with_name(f'{source.name}.{stamp}.gz')
    suffix = 1
    while candidate.exists():
        candidate = source.with_name(f'{source.name}.{stamp}.{suffix}.gz')
        suffix += 1
    return candidate


def rotate(source: Path, ledger: Ledger, now: datetime | None = None) -> Rotation | None:
    '''Gzip *source* into a timestamped archive, record it, then truncate it.'''
    payload = source.read_bytes()
    if not payload:
        return None
    stamp = _stamp(now)
    archive = _next_archive(source, stamp)
    with gzip.open(archive, 'wb', compresslevel=6) as handle:
        handle.write(payload)
    rotation = Rotation(
        source=str(source),
        archive=str(archive),
        size_bytes=len(payload),
        digest=hashlib.sha256(payload).hexdigest(),
        rotated_at=stamp,
    )
    ledger.record(rotation)
    source.write_bytes(b'')
    return rotation


def prune(source: Path, ledger: Ledger, keep: int) -> list[Path]:
    '''Delete the oldest archives for *source* until *keep* remain.'''
    if keep < 0:
        raise RotationError('keep must not be negative')
    archived = ledger.archives_for(str(source))
    removed: list[Path] = []
    for rotation in archived[: max(0, len(archived) - keep)]:
        path = Path(rotation.archive)
        if path.exists():
            path.unlink()
            removed.append(path)
        ledger.forget(rotation.archive)
    return removed
