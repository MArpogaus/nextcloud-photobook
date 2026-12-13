## v0.4.0 (2026-12-13)

### Feat

- **motives**: fix tau at 0.9 in the config instead of a fit
- **metrics**: measure near picks and event cover in evaluate
- **run**: write the photos and shown files of a selection
- **models**: draw surprise picks inside the selection
- **models**: add the motive variant with fitted tau
- **run**: embed optional extra years after the target
- **engine**: replace DVC by a driver with a per-photo cache
- **engine**: report the embedding progress with an estimate
- **engine**: limit a year to a window of days

### Fix

- **host**: clear the job pid after each wait
- **host**: stop the inner units also after a manual stop
- **host**: send TERM only to the run script (KillMode=mixed)
- **host**: retry the stop until the container is gone
- **host**: stop the named engine and export containers on TERM
- **metrics**: decide the verdict on the reported margin
- **motives**: widen the float32 tolerance of the cut to 1e-5
- **motives**: merge float32 copies at the tau bound
- **run**: check embed and select.surprise in the config check
- **transparency**: replace the shown file whole
- **run**: read the embed years inside the config check
- **models**: plan a target year without previews as empty
- **models**: never draw a negative surprise budget
- **models**: check the training years in fit again
- **run**: read the manifest outside the config check
- **run**: one variant-name rule and one exit path
- **run**: accept only plain variant names and 4-digit years
- **run**: keep cached rows outside a window, load the model lazily
- **run**: recompute in full a cache file that cannot be read
- **entrypoint**: keep the state directory off sys.path
- **run**: require every used book year in years
- **run**: give an empty embedding the width of the embedder
- **run**: judge unreadable previews over the whole year list
- **host**: check for symlinks before the export too
- **engine**: time the progress from the loaded model
- **host**: check for symlinks before the engine run too
- **host**: count a failed tag add and go on in apply
- **sql**: count only favorite images and videos as not indexed
- **ci**: name the base images by tag for the image builder
- **host**: follow no symlink from the engine's state

### Refactor

- **metrics**: build the trip rule once per backtest
- **models**: pass the events down; plan replaces suggest
- **motives**: one linkage per event, inclusive cosine bound
- **models**: drop the double training check and a dead filter
- **run**: drop the fileid sort of both cache files
- **run**: sort both caches by fileid, empty typed quality
- **run**: build the embedder up front, require keep
- **run**: share the training checks with the engine
- **engine**: count the photos with a preview in one place
- **simulations**: drop the sort of rows that are already in order
- **models**: move the pick loop of select_events into a helper
- **trips**: split detect into away runs and trip rows
- **simulations**: split warm_taste into helpers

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
