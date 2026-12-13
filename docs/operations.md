# Operations

Host commands for step 1 (the backtest) and step 2 (the yearly run). The
design and its reasons are in `docs/design.md`.

## Before you start

Run the commands on the host as `core`. They assume the service user
`nextcloud` with home `/var/services/nextcloud`. Test each command on the
test VM first.

```sh
root-gate on --timer 1h
IMAGE=ghcr.io/marpogaus/nextcloud-photobook@sha256:<digest>
NC_USER=<your Nextcloud user id>
ncu() { run0 systemd-run --machine=nextcloud@ --user --wait --pipe --collect --quiet "$@"; }
```

The digest is in the step summary of the image workflow run. Always pin
the image by digest.

## One-time setup

Create the state directory as a Btrfs subvolume, so that it stays out of
snapshots and backups. Then copy the host scripts and the parameter
template out of the image. The script copy replaces each file in one
step, so a running script keeps its old copy.

```sh
run0 -u nextcloud btrfs subvolume create /var/services/nextcloud/data/photobook
run0 -u nextcloud chmod 0700 /var/services/nextcloud/data/photobook
ncu sh -c 'mkdir -p ~/bin && for f in photobook-run.sh photobook-apply.sh photobook-bridge.sh; do
  podman run --rm --network=none --cap-drop=all --read-only --entrypoint cat "$1" /opt/photosieve/host/$f > ~/bin/$f.new &&
  chmod 0755 ~/bin/$f.new && mv -f ~/bin/$f.new ~/bin/$f; done' sh "$IMAGE"
ncu sh -c 'podman run --rm --network=none --cap-drop=all --read-only --entrypoint cat "$1" /opt/photosieve/params.yaml \
  > ~/data/photobook/params.yaml' sh "$IMAGE"
```

## Inventory

The inventory query prints photos, favorites and preview coverage per
year. It runs in a read-only database session.

```sh
ncu sh -c 'podman run --rm --network=none --cap-drop=all --read-only --entrypoint cat "$1" /opt/photosieve/sql/inventory.sql |
  podman exec -i -u postgres -e PGOPTIONS="-c default_transaction_read_only=on" nextcloud-db \
  psql -U nextcloud -d nextcloud -v ON_ERROR_STOP=1 -v uid="$2"' sh "$IMAGE" "$NC_USER"
```

- Compare `favorites` with the sizes of the printed books. A year whose
  favorites match a book is a book year.
- `no_exif_date` counts photos without an EXIF capture date, for example
  photos saved from messengers. Memories dates them by the file time,
  which can be years off. `with_gps` counts photos with a position; trip
  detection needs them. `with_place` counts photos with a Memories place
  (see "Places").
- `no_1024` counts photos without a 1024 preview. The engine skips them,
  and a favorite without a preview loses its label. `no_1024_gb` is the
  size of the originals that a backfill reads.
- Backfill the previews of one folder before a run:
  `ncu podman exec -u www-data nextcloud-app php occ preview:generate-all --path="/<user>/files/<folder>"`.

## Parameters

Edit the parameters with
`run0 -u nextcloud vi /var/services/nextcloud/data/photobook/params.yaml`.

| Key | Meaning |
|---|---|
| `years` | Every year that a run may use: the book years and the years to select. A run embeds only the years that it needs. The first run embeds every photo, 40 to 80 min per year on the host. A later run embeds only new or changed photos. |
| `embed` | Optional list of 4-digit years. After its own work, a run also embeds these years and computes their quality features, for years that the run did not use. A listed year needs rows in the manifest, but no favorites. Else the run exits 2 before any work. |
| `books.book_years` | Years with a printed book. Their favorites are the labels. |
| `assisted.assisted_years` | Book years whose favorites came from these suggestions. They are no test years. A yearly run trains on them. In the backtest, they train only test years after them. |
| `variants` | Variants that the backtest compares. A name has only the characters `a-z`, `0-9`, `_` and `-`. |
| `variant` | Variant that the yearly run uses. The name rule of `variants` applies. |
| `k` | Number of suggestions, at most 500. 0 gives 2 x the median book size, clipped to 200 to 500. |
| `window` | Optional. First and last day per year, for example `2026: [2026-11-06, 2026-11-25]`. The year keeps only these photos, for a quick look at one trip. Set `trips.home` with it: a window holds no home photos. A windowed run reports the reused rows of the whole year, also those outside the window. |
| `trips` | Optional. Overrides the trip thresholds of the variants: `away_km` (50), `min_days` (2), `max_gap_days` (1), `cell_deg` (0.1) and `home` (`[lat, lon]`; empty estimates it per year). |

The variant files in the image (`params/<variant>.yaml`) hold the
settings of one variant. Change them only in a new image. The variant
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
night of embedding. Later runs reuse the cache.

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

## Step 1: backtest

The backtest runs for hours and holds a shutdown inhibitor, so the staged
reboot waits.

```sh
run0 systemd-run --unit=photobook-backtest --collect \
  systemd-inhibit --what=shutdown --who=photobook --why=backtest \
  systemd-run --machine=nextcloud@ --user --unit=photobook-run --wait --pipe --collect \
  -p KillMode=mixed -p RuntimeMaxSec=36h -p MemoryMax=2G -p CPUQuota=300% -p CPUWeight=20 \
  --setenv=PHOTOBOOK_IMAGE="$IMAGE" --setenv=PHOTOBOOK_USER="$NC_USER" \
  /var/services/nextcloud/bin/photobook-run.sh evaluate
```

| Task | Command |
|---|---|
| Follow the log | `run0 journalctl -u photobook-backtest -f` |
| Stop | `run0 systemctl --machine=nextcloud@ --user stop photobook-run`; started in the app: `run0 systemctl stop nextcloud-photobook@evaluate.service` |
| Read the result | `ncu sh -c 'cat ~/data/photobook/evaluate/*.txt'` |

Once the units exist (see "The app"), start the backtest with
"Run the backtest" in the app or with
`run0 systemctl start --no-block nextcloud-photobook@evaluate.service`
instead. The command above reports to the app as well, if the bridge
script is in `~/bin`.

The embed step prints the photos that it reuses and embeds. Then it
prints a line every 30 s with the photos done, the rate and the minutes
left. The last log line starts with `photobook: done evaluate`. Each
variant has a table with the preview coverage per test year, the recall
of the model and of 3 baselines, and the verdict. The variant `motive`
also has the measures `near@0.80`, `near@0.85`, `near@0.90` and `events`
for its picks, for the picks of `moment` and for the favorites. The
recall of the table uses no surprise. Only the variants with one photo
per moment or motive (`moment`, `event`, `motive`) can pass. A stop
sends TERM to the script only (`KillMode=mixed`). With the default
`KillMode`, TERM also ends the podman client, and the container keeps
running. The script stops the container and exits only when it is gone.
The stop takes up to 30 s, because the engine does not handle TERM and
podman kills it after 30 s. No second run can start until then, also
during start-up. A stopped run keeps the embedded photos up to the last
checkpoint, at most 10 minutes before the stop. The next run resumes
there. The quality step has no checkpoint.

## Step 2: yearly run

Step 2 adds an Ansible role, which is not built yet. The role will
install `nextcloud-photobook@.service` and `/etc/nextcloud-photobook.env`
(example: `host/nextcloud-photobook.env.example`). Until then, install
the units by hand as in "The app".
Each year, add the new year to `years`. After the print of the book, add
the year to `book_years`. Its favorites came from these suggestions, so
also add it to `assisted_years`. Else the next backtest tests on years
that the tool helped to pick. An assisted year is no test year.

| Task | Command |
|---|---|
| Start | "Suggest photos" in the app, or `run0 systemctl start --no-block nextcloud-photobook@<year>.service` |
| Follow the log | `run0 journalctl -u nextcloud-photobook@<year> -f` |
| Stop | `run0 systemctl stop nextcloud-photobook@<year>.service` |

The run exports the manifest, ranks the year and sets the restricted tag
`photobook-<year>`. It also finds the trips of the year: runs of days
away from home, by default more than 50 km. It counts the suggestions
per trip in `select/<year>.trips.txt`, and the app shows the table.
`select/<year>.photos.tsv` lists every photo of the year with its slot
and the reason. `select/<year>.shown.tsv` lists each suggestion with the
date of its first run. A run only adds rows to it.
`select/<year>.json` in the state directory lists the trips and the
photos without a preview; backfill them as in the inventory, then run
the year again. Review the suggestions in Memories, Tags,
`photobook-<year>`, and mark the photos for the book as favorites. A
second run changes the tag only after new photos, a new K or a new
variant. After the book, remove the tag: find its id with
`ncu podman exec -u www-data nextcloud-app php occ tag:list`, then run
`ncu podman exec -u www-data nextcloud-app php occ tag:delete <id>`.

## The app

The Nextcloud app `photobook` adds the section Photobook to the
administration settings. It shows the last run and the backtest
reports, and it requests a run: "Suggest photos" for a year, or "Run
the backtest". The host starts the requested run with the units of step
2. Until the role exists, install the app and the units on the test VM
by hand, with the 4 blocks below in order.

### App

Copy the app from the image into `custom_apps`, upgrade, and enable it.
The upgrade does nothing when the app version stays the same.

```sh
ncu sh -c 'podman run --rm --network=none --cap-drop=all --read-only --entrypoint tar "$1" -C /opt/photosieve/app -c photobook |
  podman exec -i -u www-data nextcloud-app sh -c "rm -rf /var/www/html/custom_apps/photobook && tar -x -C /var/www/html/custom_apps"' sh "$IMAGE"
ncu podman exec -u www-data nextcloud-app php occ upgrade
ncu podman exec -u www-data nextcloud-app php occ app:enable photobook
```

### Units

Write the 3 units with the instance id, reload systemd and read them.

```sh
ID=$(ncu podman exec -u www-data nextcloud-app php occ config:system:get instanceid) && test -n "$ID" &&
for f in nextcloud-photobook@.service nextcloud-photobook-request.service nextcloud-photobook-request.path; do
  run0 sh -c 'systemd-run --machine=nextcloud@ --user --wait --pipe --collect --quiet \
    podman run --rm --network=none --cap-drop=all --read-only --entrypoint cat "$1" "/opt/photosieve/host/$2" |
    sed "s/INSTANCEID/$3/" > "/etc/systemd/system/$2"' sh "$IMAGE" "$f" "$ID"
done
run0 systemctl daemon-reload
run0 systemctl cat nextcloud-photobook@.service nextcloud-photobook-request.service nextcloud-photobook-request.path
```

### Environment file

Create the file from the template once; a second run keeps it. Set
`PHOTOBOOK_IMAGE` to the image digest and `PHOTOBOOK_USER` to your user
id.

```sh
run0 sh -c 'test -e /etc/nextcloud-photobook.env || systemd-run --machine=nextcloud@ --user --wait --pipe --collect --quiet \
  podman run --rm --network=none --cap-drop=all --read-only --entrypoint cat "$1" /opt/photosieve/host/nextcloud-photobook.env.example \
  > /etc/nextcloud-photobook.env' sh "$IMAGE"
run0 vi /etc/nextcloud-photobook.env
```

### Enable

After you have read the units, enable the path unit:

```sh
run0 systemctl enable --now nextcloud-photobook-request.path
```

### Update to a new image

Update only while no run is active: both commands list nothing.

```sh
run0 systemctl list-units --state=active,activating,deactivating 'nextcloud-photobook@*'
run0 systemctl --machine=nextcloud@ --user list-units --state=active,activating,deactivating 'photobook-*'
```

1. Set `IMAGE` in your shell to the new digest.
2. Copy the host scripts with the `~/bin` command of the one-time
   setup. Skip its `params.yaml` copy, which would overwrite your
   parameters. A new variant of the image joins the backtest only once
   you add it to `variants` (0.3.0: `event`).
3. Run the blocks "App" and "Units".
4. Set `PHOTOBOOK_IMAGE` in `/etc/nextcloud-photobook.env` to the new
   digest: `run0 vi /etc/nextcloud-photobook.env`.
5. Restart the path unit:
   `run0 systemctl restart nextcloud-photobook-request.path`.

### States

The page shows one of 4 states. `running`: the engine works. `ranked`:
the run picked the suggestions, and the apply script sets the tag.
`done`: the tag holds the suggestions, or the backtest finished. `failed`:
the journal of `nextcloud-photobook@<target>` holds the error. While a
request waits or a run is `running` or `ranked`, the page offers no new
run. A `running` or `ranked` state older than 37 hours counts as stale,
and the page offers runs again. A request waits while a run is active,
also a backtest started by hand, and starts when that run ends. "Withdraw
the request" removes it. A request that stays while no run is active
means the path unit does not watch:
`run0 systemctl status nextcloud-photobook-request.path`. The run unit
skips while any `photobook-*` unit of the service user runs.

## Host scripts

`photobook-run.sh <year>|evaluate` exports the manifest and runs the
engine. `photobook-apply.sh <year>` makes the tag hold exactly the
suggestions and touches no other tag and no favorite.
`photobook-bridge.sh` reads a request of the app and writes its status,
the backtest reports and the trips tables. All 3 run as the service
user. The bridge reads and writes the app's files inside
`nextcloud-app` as `www-data`. Without the bridge, the run and apply
scripts work as before and log that they cannot report the status.

| Variable | Default | Read by | Meaning |
|---|---|---|---|
| `PHOTOBOOK_IMAGE` | required | run | Engine image, pinned by digest |
| `PHOTOBOOK_USER` | required | run | Nextcloud user id |
| `PHOTOBOOK_STATE` | `~/data/photobook` | run, apply | State directory, a 0700 subvolume |
| `PHOTOBOOK_DATA` | `~/data/data` | run | Nextcloud data directory on the host |
| `PHOTOBOOK_THREADS` | 3 | run | CPU threads of the engine |
| `PHOTOBOOK_PODMAN` | `podman` | run, apply, bridge | Container command |
| `PHOTOBOOK_APP_CONTAINER` | `nextcloud-app` | run, apply, bridge | Nextcloud container |
| `PHOTOBOOK_DB_CONTAINER` | `nextcloud-db` | run, apply | Database container |
| `PHOTOBOOK_DB_USER` | `nextcloud` | run, apply | Database user |
| `PHOTOBOOK_DB_NAME` | `nextcloud` | run, apply | Database name |

The unit reads `PHOTOBOOK_SERVICE_USER`, `PHOTOBOOK_SERVICE_HOME`,
`PHOTOBOOK_IMAGE`, `PHOTOBOOK_USER`, `PHOTOBOOK_MEMORY` and
`PHOTOBOOK_CPU` from `/etc/nextcloud-photobook.env`. It passes only the
image and the user to the scripts; the other variables keep their
defaults. A lower `PHOTOBOOK_CPU` slows the 3 engine threads down. For the memory
limit, see the peak memory in `docs/design.md`, section 6.
