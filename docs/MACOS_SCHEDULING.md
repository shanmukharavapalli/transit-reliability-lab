# macOS collection schedule

This is a user LaunchAgent, independent of Codex, for 7 AM, 11 AM, 3 PM, and
7 PM daily.
It uses the existing Projects checkout and its `.venv`, with `caffeinate -i`.
The checked-in plist contains absolute paths for Shanmukh's Mac: launchd
does not expand `~`, shell variables, or activate virtual environments.
If the checkout moves, update those paths and reload the agent.

## Safety and timing

- The calendar follows the Mac's local timezone (intended: America/New_York).
  Evaluation dates remain America/New_York even if the Mac's timezone changes.
- Stay logged in, connected to the internet, and keep the Mac awake with the
  lid open at the intended times. Screen locking is fine.
- `caffeinate -i` prevents idle system sleep only while the job runs. It does
  not power on the Mac or prevent lid-close/manual sleep. Calendar events
  missed during sleep can run on wake, coalesced into one run. Do not assume
  runs missed while powered off or logged out will be recovered.
- 31 attempts have 30 waits of 60 seconds, plus request and evaluation time.
  This is a little over 30 minutes, not exact one-minute sampling.
- There is no `RunAtLoad` or `KeepAlive`: registration does not start collection
  immediately, and failures do not cause an automatic retry loop.
- The job lock prevents overlapping collection jobs. Do not run the separate
  collector scripts concurrently. `kickstart -p` does not kill an active run;
  avoid `kickstart -k`, which does.
- The existing evaluator replaces `data/processed/live_evaluations/DATE.json`
  with a report using all available snapshots on that local date. Thus the
  evening run normally replaces the afternoon aggregate. Raw snapshots,
  historical reports, published reports under `docs/`, and models are not
  rewritten by this workflow. Resolve whether daily report replacement is
  acceptable before activating real collection.

## 1. Install in dry-run mode

Paste this entire block into the VS Code terminal. It refuses to replace an
existing plist or registered service. It creates one agent with `--dry-run`
temporarily appended, so testing registration cannot collect or evaluate data.
No `sudo` is needed.

```bash
(
set -eu
cd "$HOME/Projects/transit-reliability-lab"
agent="$HOME/Library/LaunchAgents/com.shanmukh.transit-collection.plist"
service="gui/$(id -u)/com.shanmukh.transit-collection"
test ! -e "$agent" || { echo "Plist already exists; stop and inspect it."; exit 1; }
if launchctl print "$service" >/dev/null 2>&1; then
    echo "Service already registered; stop and inspect it."
    exit 1
fi
test -x .venv/bin/python
readlink /etc/localtime
/usr/bin/plutil -lint macos/com.shanmukh.transit-collection.plist
mkdir -p "$HOME/Library/LaunchAgents" data/processed/collection_jobs
.venv/bin/python - <<'PY'
from pathlib import Path
import plistlib

source = Path("macos/com.shanmukh.transit-collection.plist")
config = plistlib.loads(source.read_bytes())
assert config["WorkingDirectory"] == str(Path.cwd())
config["ProgramArguments"].append("--dry-run")
target = Path.home() / "Library/LaunchAgents" / source.name
with target.open("xb") as handle:
    plistlib.dump(config, handle)
target.chmod(0o644)
PY
/usr/bin/plutil -lint "$agent"
launchctl enable "$service"
launchctl bootstrap "gui/$(id -u)" "$agent"
launchctl print "$service"
)
```

Expected: both plist checks say `OK`; `launchctl print` shows the Projects
paths, `--dry-run`, and calendar entries for hours 7, 11, 15, and 19, minute 0.
An idle service may say `state = not running`; that is normal.
If bootstrap fails, retain its exact error and inspect before retrying.
Do not install another label to work around an error.

## 2. Verify execution through launchd without changing results

```bash
launchctl kickstart -p "gui/$(id -u)/com.shanmukh.transit-collection"
```

After a few seconds, paste:

```bash
launchctl print "gui/$(id -u)/com.shanmukh.transit-collection"
tail -n 30 "$HOME/Projects/transit-reliability-lab/data/processed/collection_jobs/launchd.stdout.log"
tail -n 30 "$HOME/Projects/transit-reliability-lab/data/processed/collection_jobs/launchd.stderr.log"
```

Expected: `last exit code = 0`, the correct project and `.venv` Python,
31 planned attempts, 60-second waits, and
`Dry run: no requests, files, training, or evaluation.` The launchd stdout
log itself is written; the Python dry run writes no data. This verifies
launchd execution, not SEPTA connectivity or a complete collection session.

## 3. Activate real collection only after resolving report replacement

The following replaces the temporary dry-run configuration with the reviewed
production plist, keeping the same label and schedule. First finish the dry
run above. Do not unload a real collection job while it is running.

```bash
(
set -eu
cd "$HOME/Projects/transit-reliability-lab"
agent="$HOME/Library/LaunchAgents/com.shanmukh.transit-collection.plist"
service="gui/$(id -u)/com.shanmukh.transit-collection"
/usr/bin/plutil -lint macos/com.shanmukh.transit-collection.plist
launchctl bootout "$service"
cp macos/com.shanmukh.transit-collection.plist "$agent"
chmod 644 "$agent"
launchctl enable "$service"
launchctl bootstrap "gui/$(id -u)" "$agent"
launchctl print "$service"
)
```

Verify that `--dry-run` is absent and all four calendar entries remain present.
To test a real full session immediately, rather than waiting for a scheduled time:

```bash
launchctl kickstart -p "gui/$(id -u)/com.shanmukh.transit-collection"
```

Leave the Mac awake and online for at least 30 minutes. Check progress with
the log commands in step 2. After completion, inspect the newest job summary:

```bash
cd "$HOME/Projects/transit-reliability-lab"
.venv/bin/python - <<'PY'
from pathlib import Path
import json

paths = sorted(Path("data/processed/collection_jobs").glob("*.json"))
if not paths:
    raise SystemExit("No real-job summaries yet.")
path = paths[-1]
summary = json.loads(path.read_text())
print(path)
print(json.dumps(summary, indent=2))
PY
launchctl print "gui/$(id -u)/com.shanmukh.transit-collection"
```

Check that `started_at` belongs to this test, `requested_attempts` is 31,
`successful` is 31, `failed` is 0, `interrupted` is false, `finished_at`
exists, and all `evaluation_return_codes` are zero. A successful evaluation
can still contain zero eligible examples. An old summary or launchd exit code
alone does not establish a new successful collection. Repeat this inspection
after the first automatic run to verify the calendar trigger separately.

## Disable and re-enable

Prefer waiting for the current run to finish. Disabling prevents future
starts; unloading an active service stops it and may leave an incomplete job
summary, though snapshots already saved remain on disk.

```bash
launchctl disable "gui/$(id -u)/com.shanmukh.transit-collection"
launchctl bootout "gui/$(id -u)/com.shanmukh.transit-collection"
launchctl print "gui/$(id -u)/com.shanmukh.transit-collection"
```

The final command should report that the service cannot be found. The plist
stays on disk; the disabled override persists across login. To resume:

```bash
launchctl enable "gui/$(id -u)/com.shanmukh.transit-collection"
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.shanmukh.transit-collection.plist"
launchctl print "gui/$(id -u)/com.shanmukh.transit-collection"
```

For permanent removal, disable/unload first, then remove only this plist:

```bash
rm "$HOME/Library/LaunchAgents/com.shanmukh.transit-collection.plist"
```

Logs and data remain under the Projects checkout and are ignored by Git.
launchd stdout/stderr logs append over time; inspect their size periodically.
No Codex automation, system daemon, or second schedule is involved.

## Verification record

December 16, 2026: initial inspection confirmed the plist and registered
service were absent, and `/etc/localtime` pointed to America/New_York.
The plist passed `plutil -lint`; its exact command with `--dry-run` appended
exited successfully using the Projects `.venv`, 31 attempts, and 60 seconds.
This was a direct command check, not execution through launchd.
Subsequent user-provided terminal output verified installation and execution
through launchd: one run, last exit code 0, correct Projects/venv paths,
calendar triggers at 07:00, 11:00, 15:00, and 19:00, and the expected dry-run output.
The user's affirmative reply to the daily-report replacement question was
interpreted as allowing those updates.

December 17 inspection confirmed production registration without `--dry-run`
and all four calendar triggers. The manually triggered December 16 test ran from
19:50:10 to 20:31:22 Eastern: 31 successful snapshots, zero failed attempts,
and evaluation exit code 0. A later launchd run on December 17 lasted from
15:09:40 to 16:48:04: 30 successes, one DNS lookup failure on attempt 2,
and evaluation exit code 0. launchctl showed two runs and last exit code 1,
consistent with the later job's deliberate failure policy. The later run is
consistent with scheduled execution, but the precise trigger/delay cause was
not independently established.

Snapshot gaps exceeded three minutes in both sessions, including about
53 minutes between today's first and next successful snapshot. A completed
31-attempt job does not establish continuous minute-by-minute coverage.
Sleep or interruption causes were not established by the inspected logs.

### Interpreting exit status

`launchctl print` reports the most recent run, which may be newer than the
specific JSON summary you opened. Compare the latest summary and stdout log.
The collection job intentionally exits 1 if any attempt fails, even when it
continues collecting and evaluation succeeds. Collector errors are redirected
to that run's `.log`, so an empty `launchd.stderr.log` does not mean every
request succeeded. Do not reinstall the agent merely because its last exit
code is 1; inspect the corresponding job log first.
