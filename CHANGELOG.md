## v0.1.0 (2026-12-12)

### Feat

- **pipeline**: keep the backtest table and the image values
- add the host run and apply scripts and the run unit
- add the engine and its DVC pipeline
- add the manifest export and the S1 inventory queries

### Fix

- **metrics**: count favorites without a preview in the backtest K
- **host**: mount the manifest read-only into the engine
- **host**: use the service home of the host in the example
- **models**: train with years without previews

### Refactor

- drop unused options of the engine
- **metrics**: rank the test year in blind_rank
