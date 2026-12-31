# procwatch-pid

A tiny supervisor for the awkward case where a program writes a PID file and
nothing else watches it. procwatch reads the file, checks whether the PID is
still alive, and runs your restart command when it is not.

## Why it exists

Cron jobs and sidecar scripts usually die quietly. The PID file stays behind,
so the next reader thinks the process is still there. procwatch treats the
file as a hint and always confirms with a signal before deciding.

## Behaviour

- reads only the first line of the PID file; blank or non-numeric content counts as missing
- a missing file, a directory, or a permission error all mean "restart"
- `--max-restarts` caps the number of spawns so a crash loop cannot spin forever
- every observation is written to a sqlite3 table (`--db`, default `procwatch.db`)
- `--dry-run` records what would happen and skips the spawn
- `--once` runs a single cycle, which is handy from cron or a test

## Usage

python -m src.procwatch run run/app.pid --restart run/app --interval 5

The restart command is passed through as-is:

python -m src.procwatch run /var/run/worker.pid --restart python -m worker

Check the log afterwards:

sqlite3 procwatch.db 'select kind, pid, at from events order by id desc limit 5'

## Exit codes

- `0` the watcher stopped without spending its restart budget
- `2` arguments were rejected by argparse
- `3` the restart budget is exhausted; the process is left alone after that

## Caveats

- PIDs get reused, so a stale file can point at an unrelated live process
- the watcher does not daemonise itself; pair it with systemd or a terminal
- restart budget is per database file, not per run

## Tests

python -m unittest discover -s tests -t .
