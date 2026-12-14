# seasonflip

Move phBot profile conditions between winter and summer time without hand-editing JSON.

`seasonflip` reads the profile files phBot already writes, works out exactly which condition
day ids and times a season change has to move, shows that change per character, and writes it
only when you say so. Every write is backed up first and can be undone.

It never starts the game, phBot or the plugin, and contains no packet, game or automation code.

## The problem it solves

AutoStriya's winter mode moves everything one hour earlier and anchors a session on the
*previous* day, because a session that registers at 23:00 belongs to the day before in phBot's
condition language. That means the conditions inside `<Server>_<Char>.N.json`,
`<Server>_<Char>.Job.json` and the generated `<Server>_<Char>.AutoStyria.json` are not the same
in the two seasons:

| Condition entry | Summer | Winter | Why |
| --- | --- | --- | --- |
| weekday id | `75`-`81` (Monday `75`, Sunday `81`) | one day earlier, wrapping | the session starts the evening before |
| time value | `23:55` | `22:55` | every fixed time shifts by `-60` |

Doing that by hand across a fleet is where mistakes happen: one profile gets the times but not
the day ids, or Monday wraps to `80` instead of `81`, and the character registers on the wrong
night. `seasonflip` does it as one operation, shows you the diff first, and keeps the original.

## The four commands

| Command | Writes? | What it does |
| --- | --- | --- |
| `plan` | never | per-character list of every value that would change, plus `--diff` for the unified diff and `--format json` |
| `apply` | only with `--write` | the same plan, written: backup, atomic write, read-back check, recorded in `.seasonflip/state.json` |
| `revert` | only with `--write` | puts the last migration's backup back, byte for byte |
| `status` | never | the recorded season, every migration, the profiles on disk |

## Install

```bash
python -m pip install .
seasonflip --version     # seasonflip 0.1.0
```

Python 3.10 or newer. No dependencies.

## Try it on the example tree

`examples/botroot` is a synthetic phBot config: fake characters, no real names. Copy it first,
because the last two steps write:

```bash
cp -r examples/botroot /tmp/demo
seasonflip plan --config /tmp/demo/config --to winter
```

Real output, trimmed in the middle and at the end:

```
seasonflip plan  summer -> winter
config: /tmp/demo/config
recorded season: unknown (no migration recorded here)
detected season: summer (2 summer value(s), 0 winter value(s))
schedule mode file: summer

4 character(s), 4 profile file(s), 4 with changes

TestServer/SampleN (AutoStriya)
  TestServer_SampleN.AutoStyria.json  2 block(s), 8 change(s)
    Conditions[0].if[0]          day  79 -> 78  (Friday)
    Conditions[0].if[1]          day  80 -> 79  (Saturday)
    Conditions[0].if[2].value_1  time 23:55 -> 22:55
    Conditions[0].if[3].value_1  time 00:35 -> 23:35
    ...

TestServer/SampleN (Job)
  TestServer_SampleN.Job.json  2 block(s), 8 change(s)
    Conditions[0].if[0]          day  81 -> 80  (Sunday)
    Conditions[0].if[1]          day  75 -> 81  (Monday)
    Conditions[0].if[2].value_1  time 22:00 -> 21:00
    Conditions[0].if[3].value_1  time 22:10 -> 21:10
    ...

TestServer/SampleN (N)
  TestServer_SampleN.N.json  4 block(s), 16 change(s)
    Conditions[0].if[0]          day  79 -> 78  (Friday)
    Conditions[0].if[1]          day  80 -> 79  (Saturday)
    Conditions[0].if[2].value_1  time 23:55 -> 22:55
    Conditions[0].if[3].value_1  time 00:35 -> 23:35
    ...
    Conditions[3].if[2].value_1  time 01:05 -> 00:05
    Conditions[3].if[3].value_1  time 01:20 -> 00:20

notes
  - AutoParty_ScheduleMode.txt says summer; this migration writes winter conditions. seasonflip does not change that file: set the schedule mode in the plugin so the two agree.

4 file(s) would change: 18 day id(s), 18 time(s). Nothing written.
```

`plan` never writes: the exit code is `0`, the files are untouched, and no `.seasonflip` folder
is created.

Add `--diff` to see the same thing as a unified diff of the files themselves:

```
  --- diff TestServer_SampleN.N.json
  --- a/TestServer_SampleN.N.json
  +++ b/TestServer_SampleN.N.json
  @@ -33,13 +33,13 @@
             {
               "if": 47,
               "op": 1,
    -          "value_1": "23:55",
    +          "value_1": "22:55",
```

### Write it

`apply` prints the same plan and refuses without `--write` (exit code `2`):

```bash
seasonflip apply --config /tmp/demo/config --to winter          # dry run, exit 2
seasonflip apply --config /tmp/demo/config --to winter --write  # writes, exit 0
```

```
4 file(s) would change: 18 day id(s), 18 time(s). Wrote 4 file(s).
backup: .seasonflip/backups/20261214T052918Z
migration e898b125173b recorded; `seasonflip revert --config /tmp/demo/config` undoes it
```

```bash
seasonflip status --config /tmp/demo/config
```

```
seasonflip status
config: /tmp/demo/config
schedule mode file: summer
recorded season: winter
  2026-12-14T05:29:18.631521Z  summer -> winter  4 file(s)  open  backup .seasonflip/backups/20261214T052918Z
profiles: 4 file(s), 2 character(s)
  TestServer/SampleN
  Isis/Second
```

Running the same migration again is refused rather than shifting everything a second time:

```
reason: this config was already migrated to winter on 2026-12-14T05:29:18.631521Z;
run `seasonflip revert` first, or pass --force if the profiles really are back in the other season
```

### Undo it

```bash
seasonflip revert --config /tmp/demo/config --write
```

```
restored 4 file(s) from .seasonflip/backups/20261214T052918Z
```

After the revert the tree is byte-identical to the original example (`diff -r` is clean), and
the revert itself is backed up too, so nothing is lost in either direction.

## What it changes, and what it leaves alone

Changed, inside every condition block:

- an `if` entry whose value is `75`-`81` with `op: 2`: remapped to the other season's id for
  the same weekday. Summer to winter: `75 -> 81` (Monday wraps to Sunday), `76 -> 75`,
  `77 -> 76`, `78 -> 77`, `79 -> 78` (Friday), `80 -> 79`, `81 -> 80`. Winter to summer is the
  same table backwards.
- day ids are remapped only inside a block that also carries a time condition (`if: 47`), which
  is what the plugin's own season rewrite does (`transform_conditions_for_active_schedule_mode`
  in `autostyria_only.py`). A block with a weekday and no time is left exactly as the plugin
  would leave it, and the plan says so.
- an `if` entry with `if: 47` (a time comparison): `value_1` shifted by `-60` for winter and
  `+60` for summer, wrapping at midnight. `value_2` is shifted only when it holds a valid
  `HH:MM`, which is the case for a between-range comparison.

Left alone:

- an `if` entry with a day id in `75`-`81` but an `op` other than `2`. That is not a weekday
  comparison, so the tool does not guess; it prints a warning naming the block and the op.
- every other `if` marker, every `then` action, and every other key in the profile: scripts,
  training area, town settings, plugin flags.
- a disabled condition block is migrated like an enabled one, because it may be switched back on.
- the file's formatting: the indentation it was written with, a byte-order mark, and a missing
  final newline are all preserved, so the diff shows the condition values and not a reformat.

Blocks are found by shape, not by key name: any object with an `if` list of condition entries
and a `then` list counts, wherever it sits in the file. That way the tool does not depend on
which key a given phBot build saves conditions under.

## Which season is this?

A profile does not record which season it was written for, and getting the direction wrong shifts
every time a second time. The plugin's own fixed times give it away, because each one has a summer
value and a winter value exactly an hour apart:

| | summer | winter |
| --- | --- | --- |
| BarSaver return window | `01:48` / `01:53` | `00:48` / `00:53` |
| BarSaver logout window | `08:58` / `09:05` | `07:58` / `08:05` |
| Striya prepare start | `23:55` | `22:55` |

`plan` counts those values in the profiles and names a season when at least two agree and none
disagree. If that season contradicts the direction you asked for, the plan stops:

```
detected season: winter (0 summer value(s), 12 winter value(s))
...
blocked
  - these profiles already look like winter (0 summer value(s), 12 winter value(s)); migrating them
    to winter would shift every time a second time. Run with --to summer instead, or pass --force
    if the guess is wrong
```

The guess is evidence to stop a double shift, not a decision: `--from` still says what you mean,
and `--force` overrides the guess when the profiles really are in the other season.

## The safety model

1. **Diff first.** `plan` and a bare `apply` never write.
2. **`--write` or nothing.** No command writes without it.
3. **A backup before every write**, in `.seasonflip/backups/<UTC stamp>/files/`, with a
   `manifest.json` holding the season pair, the reason and a SHA-256 per file. Backups are
   never pruned by the tool.
4. **Atomic writes**: a temporary file in the same folder, then a rename. A crash mid-write
   leaves the old file intact.
5. **Read-back check**: every written file is parsed again and compared with the planned
   document; a mismatch raises instead of being reported as success.
6. **A recorded state**, `.seasonflip/state.json`, so a second migration in the same direction
   is refused instead of double-shifting the times.
7. **A revert that refuses to guess**: if a profile's SHA-256 no longer matches what the
   migration wrote, `revert` stops, names the file, and asks for `--force`. A hand edit made
   after the migration is never discarded silently.

Exit codes: `0` done, `1` error (bad path, unreadable profile, bad arguments), `2` refused or
nothing to do (missing `--write`, already migrated, drifted file). That makes `plan` usable as a
CI gate.

## What it deliberately does not do

- No game, phBot, packet or automation code, and no network access. It reads and rewrites JSON.
- It does not run or load the plugin, and it does not touch a running client.
- It does not change `AutoParty_ScheduleMode.txt`. The conditions and the plugin's own schedule
  mode have to agree, so when they would disagree the plan says so and leaves the choice to you.
- It does not decide a migration direction for you. `--to winter` means "the profiles are summer
  now" and `--from` states it explicitly; a config the tool has already migrated is refused. When
  the profiles' own time values contradict the direction, the plan is refused until `--force`
  (see "Which season is this?" above).
- It does not touch `.Lamp.json`, `.Exit.json` or any other profile kind: the profiles it
  migrates are `N`, `Job` (including the older `.J.json`) and `AutoStriya`, which are the ones
  that carry conditions a season change moves.
- It does not repair a profile that is not valid JSON: it stops and names the file.

## Credits

The condition model, the `75`-`81` day-id mapping and the `HH:MM` clock arithmetic are adapted
from [striya-plan](https://github.com/mohamedsalahmohamedsalah982021-png/striya-plan) (MIT,
Copyright (c) 2026 Mohamed Salah), where they were already written and tested once. This tool
reuses that logic instead of re-deriving it: `seasonflip/days.py` and `seasonflip/clock.py` say
where each piece came from, and `tests/test_days.py` checks the mapping against a reference copy
of the original formula.

The mapping and the day-only-block rule were then checked against the AutoStriya plugin source
itself (`_SCHED_DAY_WINTER_MAP` and `transform_conditions_for_active_schedule_mode`): on the
plugin's own condition constants the tool's output is identical to the plugin's winter transform.
See `docs/plugin-parity.md`.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest        # 114 tests
python -m ruff check src tests
```

`tests/golden/summer/` and `tests/golden/winter/` hold the same two profiles one season apart;
the tests migrate one to the other in both directions and compare byte for byte, then do a full
round trip through disk. `.github/workflows/ci.yml` runs the suite on Python 3.10-3.13 and runs
`plan` on the example tree, failing if the plan changed a single byte of it.

## Licence
The condition day-id mapping and clock arithmetic were adapted from
[striya-plan](https://github.com/mohamedsalahmohamedsalah982021-png/striya-plan),
which is MIT licensed under the same copyright holder.


MIT. See [LICENSE](LICENSE).
