## v0.3.0 (2026-12-12)

### Feat

- **engine**: let params.yaml override the trip thresholds and fix the home
- **app**: show the trips of each year run
- **engine**: detect trips per year, report them and add the event variant

### Fix

- **host**: refuse an empty trips table
- **engine**: measure trips by the median distance, find home by months and report the trip rule

## v0.2.0 (2026-12-12)

### Feat

- **app**: withdraw a waiting request and tell write errors from a busy run
- **app**: admin section with the last run, the backtest and a run request
- **host**: bridge requests and status between the app and the host runs

### Fix

- **app**: tell a refused link from a busy run and show the detail in parentheses
- **host**: keep the failed trap until the last step and write with mktemp
- **host**: let a request wait while any run is active and name inner units per instance
- **app**: treat ranked as busy, publish requests with link and explain each state
- **host**: read the verdict from the report and word the apply summary
- **host**: skip a unit run while a run of the service user is active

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
