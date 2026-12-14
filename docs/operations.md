# Operations

Host commands for the index, step 1 (the backtest) and step 2 (the
yearly run). The design and its reasons are in `docs/design.md`.

## Before you start

Run the commands on the host as `core`. Test each command on the test
VM first. Open the root gate and set the variables with
the first block of "Before you start" in the
[install guide](https://github.com/MArpogaus/rueckschau/blob/dev/docs/install.md)
of rueckschau.

## One-time setup

The Nextcloud side (export query, host scripts, units, app, state
directory) installs from the repository
[rueckschau](https://github.com/MArpogaus/rueckschau), with its
`docs/install.md`. Do that once. It also copies the parameter template
`params.yaml` out of the image into the state directory.

## Parameters

Edit the parameters with
`run0 -u nextcloud vi /var/services/nextcloud/data/photosieve/params.yaml`.

| Key | Meaning |
|---|---|
| `years` | Every year that the index holds and a run may use: the book years and the years to select. A list of unique 4-digit years, else every target exits 2. The first `index` run embeds every photo of these years, 40 to 80 min per year on the host. A later run embeds only new or changed photos. |
| `books.book_years` | Years with a printed book. Their favorites are the labels. |
| `assisted.assisted_years` | Book years whose favorites came from these suggestions. They are no test years. A yearly run trains on them. In the backtest, they train only test years after them. |
| `variants` | Variants that the backtest compares. A name has only the characters `a-z`, `0-9`, `_` and `-`. |
| `variant` | Variant that the collections use. The name rule of `variants` applies. |
| `collections` | The collections that the target `collection <name>` picks. See "Collections" below. |
| `window` | Optional. First and last day per year, for example `2026: [2026-11-06, 2026-11-25]`. The year keeps only these photos, also in `index`, for a quick look at one trip. Set `trips.home` with it: a window holds no home photos. |
| `copies.cos` | Smallest cosine of two strict copies, a number in (0, 1]; the template sets 0.98. |
| `trips` | Optional. Overrides the trip thresholds of the variants: `away_km` (50), `min_days` (2), `max_gap_days` (1), `cell_deg` (0.1) and `home` (`[lat, lon]`; empty estimates it per year). |

The variant files in the image (`params/<variant>.yaml`) hold the
settings of one variant. Change them only in a new image. A new variant
of the image joins the backtest only once you add it to `variants`. The variant
`motive` adds these rows to `event`:

| Key | Meaning |
|---|---|
| `motives.tau` | Smallest cosine inside a motive: a number in (0, 1] (0.9). A pair at exactly this value merges. |
| `motives.copy` | Smallest cosine of two photos of different events that makes their motives one: a number in (0, 1] (0.95). A pair at exactly this value merges. |
| `select.surprise` | Share of the free places for surprise picks (0.2 in `motive`, 0 when absent). A free place is one that kept favorites leave. Surprise picks are sharp shots of motives that the model did not pick. |
| `select.scene_gap_s` | Largest gap in seconds between two photos of one scene: a positive number (600). A gap of exactly this size joins. |
| `select.per_scene` | Most picks per scene, kept favorites included: a positive integer (2). Without `scene_gap_s` and `per_scene` there is no cap. The two keys go together. |

A test year is a book year that is not assisted. Its model trains on
the `train.n_years` other book years nearest to it, before or after.
It never trains on the test year itself or on an assisted year after
it. The backtest needs 2 test years. Each test year needs 2 training
years with favorites that have a preview. For a first test, list only
the 3 latest book years in both `years` and `book_years`: about one
night of embedding. Later runs reuse the index.

## Collections

A collection is one entry of `collections` in `params.yaml`. The target
`collection <name>` picks its photos from the index and writes
`select/<output>.*`. Each entry has exactly these keys:

| Key | Meaning |
|---|---|
| `name` | Name of the collection, the argument of `collection <name>`. Only `a-z`, `0-9`, `_` and `-`. No two entries share a name. |
| `filter` | `year: YYYY` takes the photos of one year. `trip: YYYY-MM-DD` takes the trip that holds that day, as the trips table shows it. The year must be in `years`. |
| `size` | Number of picks, kept favorites included, at most 500. 0 gives 2 x the median book size, clipped to 200 to 500. Only a `year` filter accepts 0. |
| `spread` | `variant` picks the way the variant says: one photo per moment, event or motive. `days` gives each day of the filter an equal share, one photo per moment or motive. |
| `output` | Name of the output files `select/<output>.*`. The rule of `name` applies. No two entries share an output. |

The template holds two collections:

```yaml
collections:
  - name: book
    filter: {year: 2026}
    size: 0
    spread: variant
    output: '2026'
  - name: trip
    filter: {trip: 2026-11-06}
    size: 40
    spread: days
    output: trip-2026-11-06
```

`book` is the yearly book. It writes the files of step 2. Keep its
`output` equal to its year, because the app reads `select/<year>.*`.
`trip` picks photos of one trip, spread over its days. Set its day to a
day of a trip in `select/<year>.trips.txt`.

Each collection ranks its whole year with the model of `variant`. Then
it picks among the photos of its filter only. Favorites of the filter
stay in the picks and count toward the size. A trip day can have fewer
moments than its share. Its free places go to the best photos of
other unused moments. A trip writes `select/<output>.txt`, `.json`,
`.photos.tsv` and `.shown.tsv`. Its `.json` counts the picks per day.
These cases exit 2 with a message: a day that no trip holds, and more
than 500 favorites in the filter. A trip ends at the end of its year:
a trip over New Year gives two collections, one per year.

## Places

Trips get a place name only when Memories knows the places of the
photos. Without it, the trips table shows the distance from home only;
trip detection itself needs only the GPS positions. The places setup of
Memories downloads the boundary data once from GitHub. It stores the data
in the Nextcloud database, so the database and its backups grow. Then it
assigns the places of all photos. It needs no PostGIS. Run it on the
test VM first, then once on the host:

```sh
ncu podman exec -i -u www-data nextcloud-app php occ memories:places-setup
```

A second run asks before it downloads the data again.

### When the trips table looks wrong

The engine estimates home per year from the GPS photos: the place with
photos in the most months. That fails when few photos at home carry a
position. Set what you know in the `trips` block of `params.yaml`:

| You see | Cause | Set |
|---|---|---|
| A trip at your home town, or your longest trip missing | Home has few GPS photos, or none (location off at home) | `home: [lat, lon]` of your home |
| Many 2-day trips to the same place | A commute or a weekend flat beyond 50 km | `away_km` above that distance |
| A known trip missing | Its photos carry a position only every few days | `max_gap_days` 2 or 3 |

## Index

The target `index` fills `index.sqlite` in the state directory. It
embeds and scores the new or changed photos of all years in `years`.
`collection` and `evaluate` read the index only. When the index lacks a
photo that they need, they exit 2 and count the photos per year.

The index commits after each batch of 32 photos. `--deadline <s>` stops
the run after the batch that passes the deadline. The deadline counts
from the first batch, so each run indexes at least one batch. TERM
finishes the current batch, commits and exits 0. The next run goes on
there. The run
prints the photos, the indexed photos and the photos to index. Then it
prints a line every 30 s with the photos done, the rate and the minutes
left.

The one-off target `import-npz` moves the old cache files
`embed/<year>.npz` and `quality/<year>.feather` into the index. It takes
only rows of the current model hash and features version. The etag and
the preview path of a row must match the manifest. Run it once after the
update to this engine. Then delete `embed/` and `quality/` by hand.

The units of rueckschau still call the targets `<year>` and
`evaluate`. Until rueckschau calls `index` and `collection`, run the
new targets by hand as the Nextcloud user. Set the variables of "Before
you start" first. The block uses the flags of `rueckschau-run.sh`:

```sh
ID=$(ncu podman exec -u www-data nextcloud-app php occ config:system:get instanceid)
STATE=$NCHOME/data/photosieve
engine() {
  ncu podman run --rm --cgroups=split --network=none --cap-drop=all \
    --security-opt=no-new-privileges --read-only --tmpfs /tmp:size=256m \
    --pids-limit=512 -e OMP_NUM_THREADS=3 -e HOME=/tmp \
    -v "$NCHOME/data/data/appdata_$ID/preview:/previews:ro" \
    -v "$STATE:/state:Z" -v "$STATE/export:/state/export:ro" "$IMAGE" "$@"
}
engine import-npz
engine index --deadline 10800
engine collection book
```

The engine reads the manifest of the last export. A run from the app
exports a new manifest first. With this engine, its engine step then
exits 2, because the target `<year>` is gone.

## Step 1: backtest

Run `index` first: the backtest reads the index only. The backtest
holds a shutdown inhibitor, so the staged reboot waits.

```sh
run0 systemd-run --unit=rueckschau-backtest --collect \
  systemd-inhibit --what=shutdown --who=rueckschau --why=backtest \
  systemd-run --machine=nextcloud@ --user --unit=rueckschau-run --wait --pipe --collect \
  -p KillMode=mixed -p RuntimeMaxSec=36h -p MemoryMax=2G -p CPUQuota=300% -p CPUWeight=20 \
  --setenv=RUECKSCHAU_IMAGE="$IMAGE" --setenv=RUECKSCHAU_USER="$NC_USER" \
  /var/services/nextcloud/bin/rueckschau-run.sh evaluate
```

The root gate closes after its timer, long before the backtest ends.
Open it again before each command below.

| Task | Command |
|---|---|
| Follow the log | `run0 journalctl -u rueckschau-backtest -f` |
| Stop a run started in the app | `run0 systemctl stop rueckschau@evaluate.service` |
| Stop | `run0 systemctl --machine=nextcloud@ --user stop rueckschau-run` |
| Read the result | `ncu sh -c 'cat ~/data/photosieve/evaluate/*.txt'` |

The last log line starts with `rueckschau: done evaluate`. Each
variant has a table with the preview coverage per test year, the recall
of the model and of 3 baselines, and the verdict. The variant `motive`
also has the measures `near@0.80`, `near@0.85`, `near@0.90` and `events`
for its picks, for the picks of `moment` and for the favorites. The
recall of the table uses no surprise. Only the variants with one photo
per moment or motive (`moment`, `event`, `motive`) can pass. A stop
sends TERM to the script only (`KillMode=mixed`). With the default
`KillMode`, TERM also ends the podman client, and the container keeps
running. The script stops the container and exits only when it is gone.
The stop takes up to 30 s, because `evaluate` does not handle TERM and
podman kills it after 30 s. No second run can start until then, also
during start-up. Only the target `index` handles TERM.

## Step 2: yearly run

Step 2 needs the units of the install guide. Until rueckschau calls the
new targets, run `index` and `collection book` by hand (see "Index").
Each year, add the new year to `years` and set it in the filter and the
output of the collection `book`. After the print of the book, add
the year to `book_years`. Its favorites came from these suggestions, so
also add it to `assisted_years`. Else the next backtest tests on years
that the tool helped to pick. An assisted year is no test year.

| Task | Command |
|---|---|
| Start | "Suggest photos" in the app, or `run0 systemctl start --no-block rueckschau@<year>.service` |
| Follow the log | `run0 journalctl -u rueckschau@<year> -f` |
| Stop | `run0 systemctl stop rueckschau@<year>.service` |

The run exports the manifest, ranks the year and sets the restricted tag
`rueckschau-<year>`. It also finds the trips of the year: runs of days
away from home, by default more than 50 km. It counts the suggestions
per trip in `select/<year>.trips.txt`, and the app shows the table.
`select/<year>.photos.tsv` lists every photo of the year with its slot
and the reason. `select/<year>.shown.tsv` lists each suggestion with the
date of its first run. A run only adds rows to it.
`select/<year>.copies.tsv` lists the strict copies of the year: one
group of two or more photos per keeper, with the columns `group`,
`fileid`, `keeper`, `cos`, `w` and `h`. A yearly run writes it; the
backtest does not. `copies.cos` in `params.yaml` sets the cosine
limit. The template sets `0.98`. The file lists only members whose `cos` to the keeper reaches the
limit. A member has fewer pixels than the keeper. A favorite can be
a member of a group. The app must not delete a favorite.
`select/<year>.json` in the state directory lists the trips and the
photos without a preview; backfill them with `occ preview:generate-all`, then run
the year again. Review the suggestions in Memories, Tags,
`rueckschau-<year>`, and mark the photos for the book as favorites. A
second run changes the tag only after new photos, a new size or a new
variant. After the book, remove the tag. Find its id with
`ncu podman exec -u www-data nextcloud-app php occ tag:list`. Then run
`ncu podman exec -u www-data nextcloud-app php occ tag:delete <id>`.
