# logrot-ledger

Size-driven rotation for nginx access logs. A file is gzipped and truncated once it
crosses `--max-bytes`; every archive is recorded in a sqlite ledger, so retention is
enforced from recorded history rather than from filenames.

Repository: https://github.com/fqrdgflv0a/logrot-ledger

## Quick start

```
python -m logrot --dir /var/log/nginx --max-bytes 10485760 --keep 7 --db /var/lib/logrot.sqlite3
```

Check the decision before touching a live directory:

```
python -m logrot --dir /var/log/nginx --dry-run --json
```

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
| `--dir` | required | Directory scanned for `--pattern` |
| `--pattern` | `access.log` | Glob matched inside `--dir` |
| `--max-bytes` | `10485760` | Rotate at or above this size |
| `--keep` | `7` | Archives retained per source file |
| `--db` | `logrot.sqlite3` | Ledger database path |
| `--dry-run` | off | Report decisions, write nothing |
| `--json` | off | Print the report as JSON |

Exit codes: `0` success, `2` invalid argument or unreadable directory.

## Sample run

Input: `access.log` at 12 MiB with `--max-bytes 10485760 --keep 2`.

```
$ python -m logrot --dir /var/log/nginx --keep 2
/var/log/nginx/access.log: threshold-reached
```

The archive lands beside the source as `access.log.20240117T094500Z.gz`, the ledger
gains one row, and archives beyond the retention window are removed from disk and
from the ledger in the same pass.

## Tests

```
python -m unittest discover -s tests -v
```

Standard library only. The ledger file is created on first run and can be deleted
when the archives it describes are also gone.
