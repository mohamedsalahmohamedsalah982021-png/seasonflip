# Checked against the plugin itself

The season rules in this tool were not invented here. Two independent sources back them.

## 1. striya-plan, the public repo

`seasonflip/days.py` and `seasonflip/clock.py` are adapted from striya-plan's condition model,
where the day-id mapping and the winter shift were already written and tested. `tests/test_days.py`
compares the mapping against a reference copy of that formula for both seasons.

## 2. The plugin source

The AutoStriya plugin contains the same rule in two places, and both were read directly:

- `_SCHED_DAY_WINTER_MAP` holds `{75: 81, 76: 75, 77: 76, 78: 77, 79: 78, 80: 79, 81: 80}`,
  which is exactly the table `seasonflip/days.py` applies.
- `transform_conditions_for_active_schedule_mode` is what the plugin does to a profile when the
  schedule mode changes: for every condition block, shift `value_1` and `value_2` by `-60` when
  the entry is `if: 47`, and remap day ids only when the same block also contains an `if: 47`
  entry. The second half of that sentence is a rule this tool did not have at first, and now
  does.

## What was compared

The plugin's condition constants were read out of its source with Python's `ast` module (no
plugin code is imported or run), and the tool was run on them:

| Constant | Blocks | Changes | Same result as the plugin's own transform |
| --- | --- | --- | --- |
| `AUTOSTYRIA_PROFILE_CONDITIONS_SUMMER` | 7 | 20 | yes |
| `N_PROFILE_STYRIA_PREPARE_CONDITIONS_SUMMER` | 2 | 6 | yes |
| `PC1_SCHEDULED_CONDITIONS` | 2 | 4 | yes |
| `PC1_EXIT_PROFILE_CONDITIONS` | 2 | 4 | yes |

The comparison also covers the two edge cases the rule distinguishes: a block with day ids and no
time condition (both leave it alone), and a block with both (both remap and shift).

## What that means, and what it does not

It means a profile this tool migrates is the same profile the plugin would write itself for that
season, for the condition shapes the plugin actually uses: `if: 47` time entries, `op: 2` weekday
entries, and the other `op: 2` markers the plugin uses for non-weekday conditions (`52`, `53`,
`58`, `59`), which sit outside `75`-`81` and are left untouched.

It does not mean the tool has been run against a live profile from his machine. That check needs
the profile files, and it is the one thing still outstanding.
