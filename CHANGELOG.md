# Changelog

## [0.1.0] - 2026-12-14

### Added

- Season detection: the plugin's fixed times (BarSaver windows, Striya prepare) tell the tool
  which season a profile is in, and a migration that would shift an already-winter profile to
  winter again is refused until `--force`. `plan` prints the detected season with its evidence.
- `plan`: a per-character, per-file list of every value a season change would
  move, with an optional unified diff (`--diff`) and a JSON form (`--format json`).
- `apply`: writes the migration, only with `--write`. Backs up the originals into
  `.seasonflip/backups/<UTC stamp>/`, writes each file atomically, reads it back
  to check it parses, and records the migration in `.seasonflip/state.json`.
- `revert`: restores the last migration's backup byte for byte, backs up what it
  replaced, and refuses when a profile changed after the migration unless
  `--force` is given.
- `status`: the recorded season, every migration, and the profiles on disk.
- `<Server>_<Char>.AutoStyria.json` is migrated too, alongside `N` and `Job` (and the older
  `.J.json`): the plugin's own season rewriter touches that profile, so leaving it behind would
  leave its conditions an hour off. `.Lamp.json` and `.Exit.json` stay out of scope.
- Day-id remapping for 75-81 and the -60 / +60 time shift, adapted from
  striya-plan's condition model (MIT, credited in `LICENSE` and the modules).
- Day ids are remapped only in blocks that also carry a time condition, matching the plugin's
  own season rewrite; a day-only block is left alone and reported.
- `docs/plugin-parity.md`: the mapping and the day-only rule checked against the plugin source
  and its own condition constants.
- Golden-file tests for both seasons in both directions, a round trip through
  disk, and GitHub Actions running the suite on Python 3.10-3.13 plus a
  dry-run on the example config that fails if the plan writes anything.
