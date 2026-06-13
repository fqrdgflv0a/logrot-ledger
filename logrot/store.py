'''SQLite ledger that records every rotated log archive.'''

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = '''
CREATE TABLE IF NOT EXISTS rotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    archive TEXT NOT NULL UNIQUE,
    size_bytes INTEGER NOT NULL,
    digest TEXT NOT NULL,
    rotated_at TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class Rotation:
    '''One archived log file.'''

    source: str
    archive: str
    size_bytes: int
    digest: str
    rotated_at: str


class Ledger:
    '''Context-managed wrapper around a sqlite3 database file.'''

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        '''Close the underlying connection.'''
        self._conn.close()

    def __enter__(self) -> 'Ledger':
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def record(self, rotation: Rotation) -> None:
        '''Insert or refresh the ledger row for *rotation*.'''
        with self._conn:
            self._conn.execute(
                'INSERT OR REPLACE INTO rotations'
                ' (source, archive, size_bytes, digest, rotated_at)'
                ' VALUES (?, ?, ?, ?, ?)',
                (
                    rotation.source,
                    rotation.archive,
                    rotation.size_bytes,
                    rotation.digest,
                    rotation.rotated_at,
                ),
            )

    def archives_for(self, source: str) -> list[Rotation]:
        '''Return recorded archives for *source*, oldest first.'''
        rows = self._conn.execute(
            'SELECT source, archive, size_bytes, digest, rotated_at'
            ' FROM rotations WHERE source = ? ORDER BY id',
            (source,),
        ).fetchall()
        return [Rotation(**dict(row)) for row in rows]

    def forget(self, archive: str) -> bool:
        '''Drop the row for *archive* and report whether one existed.'''
        with self._conn:
            cursor = self._conn.execute(
                'DELETE FROM rotations WHERE archive = ?', (archive,)
            )
        return cursor.rowcount > 0

    def total_bytes(self) -> int:
        '''Sum of recorded payload sizes across all sources.'''
        row = self._conn.execute(
            'SELECT COALESCE(SUM(size_bytes), 0) AS total FROM rotations'
        ).fetchone()
        return int(row['total'])
