# Photobook suggestions for Nextcloud: design

Status: final after 3 review rounds, 2026-12-12. The review loop stopped
at the cap of 3 rounds. The code and its tests (S5) settle the
command-level details, not this file. Background research with sources:
`docs/research/` (notes of the research phase). Host commands:
`docs/operations.md`.

## 1. Problem

Once a year the user makes a photo book from 6,000 to 12,000 photos of
that year. The user wants 200 to 500 suggestions, reviews them in
Memories and marks the final choice as Nextcloud favorites. The photos
of all earlier books are favorites already. They are the training
labels.

### Requirements

| ID | Requirement |
|---|---|
| R1 | For year Y and Nextcloud user U, rank the photos of Y and suggest K (200 to 500). The time range is the calendar year of `datetaken`. |
| R2 | Learn the user's taste from the favorites of earlier book years. |
| R3 | Never change favorites. Favorites stay the user's final choice. |
| R4 | Run on the existing host: Nextcloud 35 pod, rootless Podman, Ansible, Fedora CoreOS with SELinux, CPU only, memory ceilings. |
| R5 | Memories stays the UI. The user reviews the suggestions there. |
| R6 | Low maintenance; the user's conventions (Python, Ansible, signed images). |
| R7 | The user leans to a real Nextcloud app. A cheaper first build that grows into the app is welcome. |
| R8 | Near-duplicates and bursts: suggest at most the best one. |

Non-goals: book layout or export, app store release, videos, a face
management UI, several Nextcloud users per deployment, live use.

### Constraints from the host

- C1: Every `.container` file of the deployment joins the pod and gets
  the role drop-ins. A changed quadlet file restarts
  the pod at the next deploy.
- C2: The role runs one-shot jobs outside the quadlets:
  `pg-dumpall.service.j2` is a root unit with `systemd-inhibit …
  systemd-run --machine=<svc>@ --user --wait --pipe --collect <script>`.
  This design reuses that pattern.
- C3: The host policy rejects images by default and admits
  `ghcr.io/marpogaus/*` only with a signature from the one cosign key.
  A local `podman build` on the host cannot pull its base image.
- C4: The pod is a trust boundary. Services in it connect to each other
  without extra authentication. The database role that the export uses
  can have more rights than it needs; the session is read-only.
- C5: The data directory is `0770 33:33` in the user namespace. Preview
  files are world-readable. A container that runs as root without
  capabilities can read a bind-mounted preview directory. Writable
  volumes carry an SELinux label (`:z` or `:Z`).
- C6: previewgenerator makes square 64 and 256 and fill and cover 256,
  1024 and 4096 every 10 minutes. `preview:pre-generate` covers new or
  changed files only.
- C7: Staged reboot at 03:00 (`--check-inhibitors=yes`), snapshots with
  `pg_dumpall` at 00:00, nightly backup. Recognize has a 300 % CPU
  quota, the preview container 100 %; the memory ceilings already add
  up to more than the RAM.

### Facts (dev stack, NC 35.0.4)

- F1: Previews live at
  `<datadir>/appdata_<instanceid>/preview/<c1>/…/<c7>/<fileid>/<W>-<H>[-crop][-max].<ext>`,
  `c1…c7` = first 7 hex characters of `md5(fileid)`. JPEG sources give
  JPEG, PNG and GIF sources give PNG. "The 1024 preview" is the
  `oc_previews` row with `cropped = false`, `max = false`,
  `greatest(width, height) = 1024`, `version_id = -1` (one row per file).
  Photos with a long side under 1024 have only a `max` preview.
- F2: `occ tag:files:add|delete <fileid> <tag> <access>`: 0.47 s per
  call; `add` creates the tag on first use.
- F3: Memories lists tags with `visibility = 1` (restricted tags
  included) and sorts a tag's photos by date.
- F4: One SELECT over `oc_memories`, `oc_filecache`, `oc_storages`
  (`home::<uid>`), `oc_previews` and the favorites in
  `oc_vcategory_to_object` gives the manifest. `datetaken` is local
  time, `epoch` is UTC. Memories filters `orphan = 0`.
- F5: Recognize keeps face boxes in `oc_recognize_face_detections`.

## 2. Options

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| A. Fork Recognize | Queues files, reads previews, writes tags. | Node/TF.js only, tags without scores, model list in 4 places, rebase per NC major, per-file classifier without year-level selection. 7 to 15 days for the fork alone. (notes: recognize_fork.md in rueckschau, docs/research) | rejected |
| B. ExApp (AppAPI, HaRP) | Official path for Python in Nextcloud. | HaRP on rootless Podman only "permitted with a warning", open failure report; about 8 GB RAM. (nextcloud_integration.md in rueckschau, docs/research) | rejected |
| C. Facet plus glue | Culling with a keeper budget, taste ranker from favorites. | One maintainer; 8 GB of images and models; 0.8 to 2 s per photo, so 11 to 28 h of CPU for the history; no Nextcloud write-back. (photo_platforms.md) | fallback if the backtest fails |
| D. Immich | Large community. | No quality score, no learning from favorites, favorites stay in Immich; no migrator exists. (photo_platforms.md) | rejected |
| E. Engine, SQL export, occ script | Cheapest; no PHP and no NC-major upkeep; reuses C2; engine without secrets or network. | SQL couples to NC tables; write-back is a shell script; no UI. | **first build** |
| F. Thin PHP app on top of E | Settings page and status inside Nextcloud. | Second language; app install task; `max-version` bump per NC major or the playbook fails; same tag events as E; a root path unit reads a file of the web user (below). | **built second** (0.2.0) |
| G. App with the engine inside | One install through `custom_apps`. | 2 GB runtime and models in `custom_apps`, runs with the DB and a writable data directory. | rejected |
| H. Other tools | `selects` has SigLIP 2, burst pick, taste learning. | `selects`: v0.1.x, writes into the photo folder, learns from XMP keep/reject. `photo-sorter`: 1 star. PhotoPrism, LibrePhotos: no aesthetic score. digiKam: no headless mode. czkawka and imagededup find duplicates without time context. (photo_platforms.md, digikam.md, ml_models.md) | rejected |

### The app and its bridge

A Nextcloud app is feasible, but it is not the more maintainable route
for this job. F is E plus a PHP app. It buys a settings page and a
status view. It costs a second language and a `max-version` bump
per NC major. E came first; F builds on it as 0.2.0.

- The app (`app/photobook`) is an admin settings section with plain
  HTML forms and no JavaScript build. It reads `status.json` and
  `report-<variant>.txt` from `<datadirectory>/appdata_<instanceid>/photobook`
  and writes `request`. A request holds the target only: a year or
  `evaluate`; no K and no uid. The route needs an admin and the CSRF
  token (AppFramework defaults). "Withdraw the request" removes a
  waiting request.
- The app refuses a request while one waits or a run is `running` or
  `ranked`. Such a status older than 37 h (the 36 h run limit plus 1 h)
  is stale, for example after a power loss. The page says so. The app
  publishes a request with `link()` from a unique temporary file, so of
  2 concurrent requests exactly one wins.
- A root `.path` unit (`PathExists`) starts the fixed
  `nextcloud-photobook-request.service`. Its inline shell leaves the
  request unread while a `nextcloud-photobook@` unit or a `photobook-*`
  unit of the service user is active, activating or deactivating. It
  checks again after 30 s, so the request starts when that run ends. Else it
  reads the request through `photobook-bridge.sh request` in the service
  user's manager. The bridge reads and deletes the file inside
  `nextcloud-app` as `www-data`, so no host process opens a file of the
  web user. Root checks the target again by regex and starts
  `nextcloud-photobook@<target>` with `--no-block`. Root runs no file
  that the service user or the web user can write. A failed read waits
  30 s, so a request that cannot be read (container down) does not spin
  the path unit.
- The run and apply scripts report `running`, `ranked`, `done` or
  `failed` and the backtest tables through `photobook-bridge.sh status`
  and `report`, again as `www-data` inside the container (umask 027).
  The status detail passes a character allowlist; the page escapes all
  output. `ExecStopPost` of the run unit reports `failed`, also after a
  SIGKILL. The inner units carry the instance (`photobook-run-<target>`,
  `photobook-apply-<target>`), so `ExecStopPost` stops only its own.
  A manual stop of the run unit ends with result `success`, so
  `ExecStopPost` stops the inner units for every result except a skip.
  `ExecCondition` skips the run unit while any `photobook-*` unit of the
  service user is active (a backtest started by hand is
  `photobook-run`), and `ExecStopPost` leaves a skipped run alone.
- Proven on the dev stack (NC 35, nginx, PHP-FPM): endpoint codes (303,
  400, 409, 412) and the form with its token in a browser. Also proven:
  the stale rule, the page, the bridge, and a backtest and a yearly run
  that report through it. Not proven: the path unit on the host with
  SELinux and the rootless user namespace (S2).

### Answers to the user's questions

- No Nextcloud app culls or ranks photos (Recognize, Memories, Photos
  checked).
- Setting tags like Recognize is easy (F2). The ML core is the hard part.
- A Recognize fork is not the cheapest way (row A).
- Classifiers: SigLIP 2, imagehash, numpy sharpness and exposure; the
  engine reuses Recognize's face boxes and object tags. MediaPipe,
  pyiqa, DINO and VLMs only when an ablation shows a gap.
- digiKam as a tool: no (row H).
- Better face clusters: no evidence that they help the ranking. Face
  count and size enter as a candidate variant. A modern face pipeline
  waits: it costs a second model stack and a UI problem for an unproven
  gain.

## 3. Architecture

```
Step 1: backtest (the user starts it once on the host)
Step 2: yearly run, after the backtest passes
  run0 systemctl start --no-block nextcloud-photobook@2026.service   (root unit, C2)
   └─ systemd-run --machine=nextcloud@ --user (limits) photobook-run.sh <year>
       1 export : export.sql from the image | podman exec nextcloud-db psql (read-only) > export/manifest.tsv
       2 engine : podman run --network=none … python -m photosieve.run <year>  -> select/<year>.txt
   └─ photobook-apply.sh <year>: diff, occ tag:files:add/delete         -> tag photobook-<year>
  user: Memories -> Tags -> photobook-2026 -> favorite the picks
```

Step 1 runs the same chain with the target `evaluate` and no apply.

```
App (0.2.0): Administration settings -> Photobook -> Suggest photos
  app writes appdata_<id>/photobook/request (target only)
   └─ nextcloud-photobook-request.path (root) -> .service:
       photobook-bridge.sh request (www-data in nextcloud-app), regex, no active run
       -> systemctl start --no-block nextcloud-photobook@<target>.service
  run and apply scripts -> photobook-bridge.sh status|report -> status.json, report-<variant>.txt
```

### 3.1 Export

`sql/export.sql` ships in the image. The host script reads it with
`podman run --rm --network=none --entrypoint cat` and pipes it into
`psql` in `nextcloud-db` with `PGOPTIONS='-c
default_transaction_read_only=on'`, `-v ON_ERROR_STOP=1` and `-v uid=`
(quoted by psql as `:'uid'`). The read-only session guards against
mistakes, not against hostile SQL; the image signature is the anchor.
Output: TSV `fileid, etag, year, datetaken, epoch, w, h, lat, lon,
favorite, preview, faces, face_max_area`, `ORDER BY fileid`. `preview`
is the F1 path relative to the preview root (extension from the
mimetype), empty when missing. Filters: `home::<uid>`, `files/%`,
`isvideo = 0`, `orphan = 0`. The script writes to a `.tmp` file and
moves it; `set -euo pipefail`.

The contract between the engine and its Nextcloud adapter is the
fixture in `test/golden/`. It holds the manifest rows of the selected
photos, the files of one small run and the evaluate report.
`read_manifest` checks the field count and the value of each field. It
cannot see two swapped columns of one type. The column list is the
version: the alias test and the golden files pin the names and the order
of the columns. The aliases of `sql/export.sql` must equal
`MANIFEST_COLUMNS`. A change of a column changes the golden files in the
same commit. The value formats of the SQL output have no offline test:
the host tests on the dev stack (`test/test_host.py`) check them.

### 3.2 Engine

Python package `photosieve` with a small driver. Layout:

- `src/photosieve/`: `data.py` (manifest, split, preview loading),
  `features.py` (embedding, quality), `models.py` (moments, training,
  scoring, selection), `metrics.py` (recall, baselines, report table),
  `run.py` (the driver), `simulations.py` (synthetic data with known
  truth).
- `params.yaml` (template of the host values), `params/features.yaml`
  (image values), `params/<variant>.yaml`.

The image entry point checks `params.yaml` and the manifest in `/state`
and runs `python -m photosieve.run <year>|evaluate` there. The driver
reads `params/` from the image directory and writes into `/state`.
`/state/params.yaml` holds the host values (template: `params.yaml`):
`years` (every year that a run may use), `books.book_years`,
`assisted.assisted_years`, `variants`, `variant` and `k` (0: rule in
4.2). The optional `embed` lists years that a run embeds after its own work. `params/features.yaml` comes from the image: embedder,
`features_version`, `model_sha256`, the weights path and the preview
mount. A new image therefore brings new weights and their hash
together. The year to select comes only from the unit instance.

A run first checks the config. The driver exits with code 2 and one
message before any heavy work in these cases. A year that the run uses
is not in `years`. The run uses the target year and its training years.
For `evaluate`, it uses the test years and their training years.
Fewer than 2 training years exist. A yearly run trains on earlier book
years. `evaluate` trains on the nearest other book years, without
assisted years after the test year. Fewer than 2 of them have
favorites with a preview in the manifest, inside the `window`. The
value `k` is out of range. The target year has more than 500 favorites
with a preview. The backtest has fewer than 2 test years. Then the
driver runs these steps for each year that the run uses:

| Step | Reads | Writes |
|---|---|---|
| split | `export/manifest.tsv`; param `window` | `split/<year>.list.tsv` (fileid, etag, preview; sorted), `split/<year>.meta.feather`, `split/<year>.labels.tsv` |
| embed | `split/<year>.list.tsv`, `export/manifest.tsv` | `embed/<year>.npz` (fileid, etag, preview, float32 SigLIP 2 embeddings, `model_sha256`, `features_version`) |
| quality | `split/<year>.list.tsv`, `export/manifest.tsv` | `quality/<year>.feather` (fileid, etag, preview, dHash, Laplacian, exposure, `features_version`) |

For `evaluate`, the driver then runs the backtest of each variant in
`variants`. It writes `evaluate/<variant>.json` and
`evaluate/<variant>.txt` (the printed table). For a year, it ranks that
year with the chosen `variant` and writes `select/<year>.txt`,
`select/<year>.json` and `select/<year>.trips.txt`.

`split` always runs, so the code of a new image applies at once. It
writes identical files when nothing changed. `embed` and `quality` keep
a cache for each photo. The driver reuses a row when its fileid, etag
and preview path match. The file must also hold the same `model_sha256`
and `features_version`. It computes only the other photos of the list and
drops the rows of photos that left the year in the manifest. A `window`
does not drop rows. The file keeps the photos of the year outside the
window. `select` and `evaluate` read only the windowed rows. The
driver writes the file through a temporary file and a rename. It recomputes a
file in full when the file has other versions. It does the same, with a
warning, when it cannot read the file or the file lacks a column.
`embed` also writes its file at most every 10 minutes, so a killed run
keeps its progress. `features_version` is the manual switch for a change
of the feature code.

A late upload or a preview backfill costs only the new photos. A full
embed takes 40 to 80 min per year on the host.

Dependencies: torch and torchvision (CPU index, `explicit = true`),
timm, safetensors, pillow, numpy, pandas, pyarrow, scikit-learn and
pyyaml. timm loads the SigLIP 2 vision tower
(`timm/vit_base_patch16_siglip_224.v2_webli`, the same pooled output as
open_clip's image tower) without the text tower. dHash is a few lines of
numpy instead of imagehash. The image builds with `uv sync --frozen` and
bakes in the weights (pinned revision and sha256, safetensors). All
packages are wheels from `uv.lock`.

Tooling decision: no DVC. The unit of work is one photo, and a DVC
stage is one year, so a changed photo re-embedded the whole year. DVC
also pulled in about 85 packages, among them a source build of
antlr4-python3-runtime. A driver in one module with a cache for each
photo replaces it.

### 3.3 Write-back (`photobook-apply.sh <year>`)

1. Year matches `^[0-9]{4}$`.
2. `select/<year>.txt`: every line matches `^[0-9]+$`, at most 500
   lines, every id in `export/manifest.tsv`; else stop.
3. Current members of the restricted tag `photobook-<year>`
   (`visibility = 1 AND editable = 0`) through a read-only psql query.
4. `occ tag:files:delete <id> photobook-<year> restricted` for dropped
   ids, `tag:files:add` for new ids, in a `for` loop (occ's `exec -i`
   would eat a `while read` stdin). The tag id stays; re-runs touch only
   changed files. Favorites are never touched (R3).

### 3.4 Host script and run unit

`photobook-run.sh <year>` (`set -euo pipefail`): export (3.1), then
`podman run --rm --cgroups=split --network=none --cap-drop=all
--security-opt=no-new-privileges --read-only --tmpfs /tmp:size=256m
--pids-limit=512` with `OMP_NUM_THREADS=3`, `HOME=/tmp`, the preview
root `:ro`, `data/photobook` as `/state:Z` and `data/photobook/export`
again as `/state/export:ro`. The engine therefore cannot change the
manifest that the apply script checks the suggestions against. The
preview root comes from `occ config:system:get
instanceid`. `data/photobook` is one nested Btrfs subvolume (like
`custom_apps`), owned by the service user, mode 0700, so manifest,
features and results stay out of snapshots and backups.

The host files (`photobook-run.sh`, `photobook-apply.sh`,
`photobook-bridge.sh`, the units) and the app live in the image under
`/opt/photosieve/host/` and `/opt/photosieve/app/`; one source. Step 1: the user
copies them out once. Step 2: the role copies them out at deploy and
writes an environment file (image, uid, limits). Root unit
`nextcloud-photobook@.service` as in C2, `TimeoutStartSec=36h`, nested
`systemd-run -p KillMode=mixed -p RuntimeMaxSec=36h -p MemoryMax=…
-p CPUQuota=… -p CPUWeight=20`, `ExecStartPost` the apply script.
`ExecStopPost` stops the inner units, also after a manual stop (result
`success`), and reports `failed` to the app on failure. The run
script holds a `flock` on the state directory, so a manual step 1 run
and a unit run cannot overlap. The script gives each container a name
(`photobook-export-<pid>`, `photobook-<target>-<pid>`) and starts it in the
background. When the unit stops, the script gets TERM and runs
`podman stop -t 30` on the container. While the stop fails, for example
before the container exists, it tries again every second. It exits with 143
only when the container is gone. The stop takes up to 30 s, because the
engine does not handle TERM and podman kills it after 30 s. The next run
continues from the last checkpoint, at most 10 minutes old. The lock stays
held until the container is gone, also during start-up.

Role changes in the deployment (step 2): the subvolume, the extraction
and environment file, and an image pull at deploy. The README table
lists the new variables: `nextcloud_service_photobook_image`, `_user`
(`^[A-Za-z0-9_.@-]*$`, empty allowed), `_memory` (2G) and `_cpu` (300%).
The limits are not in the role's memory and CPU dicts, because the role
asserts that their keys equal the containers. A log alert rule reports a
failed `nextcloud-photobook@` unit.

## 4. ML design

### 4.1 Data and labels

- The user writes `book_years` by hand after S1. A yearly run for Y
  trains on the N latest book years before Y (N is `train.n_years` in
  the variant, default 4). Y is never a training year. `evaluate` uses
  the rule of section 4.3.
- `assisted_years`: years in which the user picked the favorites from
  this tool's suggestions. They are no test years. A yearly run trains
  on them. In the backtest, they train only the test years after them
  (section 4.3).
- Positive = favorite. Negative = other photos of a book year, except
  moment siblings of a favorite (selection_methods.md).
- The engine stops with an error when fewer than 2 training years have
  favorites with a preview. A yearly run needs 2 book years before
  Y; a test year needs 2 training years by the rule of 4.3. Favorites
  without a preview drop out of training and recall; `evaluate` prints
  their count per test year.

### 4.2 Model and selection

- `LogisticRegressionCV` on the embedding, quality and meta features and
  context (moment size, rank inside the moment), folds grouped by year.
- Moments: sort by `epoch`; join neighbours when the gap is at most T_m
  and (dHash distance at most D or cosine at least c). Thresholds: the
  loosest values for which at most 5 % of the favorites of the training
  years share a moment with another favorite.
- Variant (i): top K by score. Variant (ii): (i) with at most one photo
  per moment, the best score inside the moment. The pass decision uses
  (ii).
- Candidate variants, each a new `params/` file that stays: a pairwise
  favorite-over-sibling ranker for the pick inside a moment, and events
  with quotas. More candidates: MMR, Recognize faces, MediaPipe eyes and
  smile, Recognize object tags. Ablation results go into
  `docs/ablation.md`.
- `select` keeps favorites already in Y in the result, and K counts
  them. The default K is 2 × the median book size of the training
  years, clipped to 200 and 500.
- Variant `motive` (`params/motive.yaml`): it is `event` plus a
  `motives` block. A motive is a group of photos that look alike.
  Within one event, complete-linkage clustering on the cosine distance
  makes the groups. Every pair in a motive has cos >= tau, and a pair
  at exactly tau merges. The id of a motive is its smallest fileid, so it stays when
  other photos join. The selection takes one photo per motive, where
  `event` takes one per moment. `motives.tau` sets tau (0.9, a number
  in (0, 1], checked at the start of a run). Reason: the goal is one
  shot per motive. The favorites of a book hold several shots per
  motive. A tau fitted on them gives no merging. Measured on 2026,
  among 500 picks: near pairs with cos >= 0.95 fell from 181 (moments)
  to 10 (tau 0.9). The events with a pick rose from 59 to 81. A
  variant without a `motives` block works as before.
- Copies across events (`motives.copy`, 0.95, a number in (0, 1]).
  After the clustering, the run links two photos of different events
  when cos >= copy, also at exactly copy. The motives that such links
  connect become one motive. The id stays the smallest fileid. Reason: a photo that people send by messenger or edit
  appears later in another event, at a lower resolution. The dHash
  does not find an edited copy. Measured on 2026: 6 of the 10 near pairs
  among the picks were such copies. The check covers one year, and one
  block of 1000 photos at a time, so memory stays small.
- Surprise (`select.surprise`, default 0, 0.2 in the `motive` variant):
  the share s of the places that kept favorites leave. The budget is
  `round(s * (K - kept))`, and never
  below 0. The model fills the other places as before. With s = 0 the
  picks are the same, photo for photo. A candidate is a group without a
  pick. It is a motive, or a moment in other variants. The best shot of
  a group is its photo with the top score; equal scores go to the
  smallest fileid. The best shot must be at least as sharp as the median
  photo of the year. Sharpness is the log variance of the Laplacian, the
  quality column that the quality baseline uses too. Each candidate has a
  fixed key from the seed, the year and the smallest fileid of its group.
  The draw takes the smallest key of each event in turn. Another photo in
  the library does not change the other keys. When too few groups
  qualify, the selection has fewer than K photos.
- Scene cap (`select.scene_gap_s` 600, `select.per_scene` 2, both in the
  `motive` variant, both positive, checked at the start of a run). A
  scene is a run of the photos of the year, sorted by capture time. Its
  gaps are at most `scene_gap_s` seconds, and a gap of exactly that size
  joins. The id of a scene is its smallest fileid. A scene holds at most
  `per_scene` picks. Kept favorites count toward the cap, and they are
  never dropped: a scene with more kept favorites gets no other pick.
  The model picks and the surprise picks both obey the cap. A place that
  the cap frees goes to the next best candidate in another scene. So the
  selection keeps K photos when enough candidates exist. A variant
  without the keys has no cap, and its picks are the same, photo for
  photo. Reason: one portrait shooting that tau splits into many motives
  gave 12 picks in 34 minutes. Measured on 2026, 215 of 500 picks sat in
  scenes with 3 or more picks. The `select` json reports both keys.
- Transparency: `select/<year>.photos.tsv` holds every photo of the
  year, also the photos without a preview. The columns are `fileid`,
  `event`, `trip` (-1 outside trips), `moment`, `motive` (empty without
  motives), `scene` (empty without the scene keys), `score`, `slot` and
  `reason`. The slot is `kept`, `exploit`,
  `surprise` or `empty`. The reason gives the numbers behind it: the
  score, the shots of the group and, for a surprise pick, the sharpness
  and the median. The reason of a photo that the scene cap kept out says
  "scene N already has M picks". `select/<year>.shown.tsv` has the
  columns `fileid`,
  `first_date` and `slot`. A run adds a row for each pick that the file
  does not list. It never changes or removes a row.

### 4.3 Backtest

- Leave one year out. Every book year that is not assisted is a test
  year. Its training years are the `train.n_years` other book years
  nearest to it, before or after; at equal distance the earlier year
  comes first. The test year never trains its own model. Assisted
  years train, except those later than the test year: their favorites
  echo a model that saw the labels of the test year. The backtest
  needs 2 test years. `evaluate` calls the selection without the labels
  of the test year.
- Why: with 2 or 3 book years, a forward-only scheme never gets 2 test
  years. The yearly selection (`plan`) still trains on book years before
  the target.
- K = |favorites of Y| and 2 × |favorites of Y|, favorites without a
  preview included. Metrics: recall@K and moment recall@K.
- Baselines: random; uniform in time with at most 1 per moment; quality
  only with moment dedupe.
- Pass: variant (ii) beats the best baseline at recall@2×|fav| by at
  least 0.10 in the mean over test years. The user confirms this
  proposal before S6. `evaluate` prints one table per variant and
  baseline with the mean, the margin and "pass" or "fail".
- Every variant reports the recall with surprise 0. Variants with a
  `motives` block also report measures that do not depend on tau. K is
  2 times the book size, the favorites without a preview included. The
  measures cover three sets: the picks, the picks of the same model with
  moments and no surprise, and the favorites of the test year. For each
  set, `near@t` is the share of its photos with another photo of the set
  at a cosine of at least t. The levels t are 0.80, 0.85 and 0.90.
  `events` is the share of events with a photo of the set. They go into
  `evaluate/<variant>.json` and `.txt`.
- Only aggregates leave the host, and only when the user shares them.

### 4.4 Trips and events (0.3.0)

- Export: a column `place`, the name of the smallest Memories place of
  the photo with OSM admin level 2 to 8 (country to town). It stays
  empty until the admin runs `occ memories:places-setup`. The list file
  of a year does not change, so the new column embeds nothing again.
- Home: the 0.1° cell with GPS photos in the most distinct months of the
  year (then days, then photos). Its position is the median position of
  its photos.
  Months first, so that a holiday of a few weeks does not beat a home
  with sparse GPS photos. The variant config holds
  the thresholds; a `trips` block in `params.yaml` overrides them and
  can fix the home (`trips.home: [lat, lon]`), since the variant files
  come from the image.
- A day is away when the median distance of its GPS photos from home
  exceeds `away_km` (50). A trip is a run of away days. Days without
  GPS photos inside the run join it while the gap between away days is
  at most `max_gap_days` (1); a home day ends the run. A trip lasts at
  least `min_days` (2). All photos of its local dates belong to it,
  GPS or not. Its place is the most frequent `place` of its photos; its
  distance is the median distance of its away photos from home.
- Limits: a trip over New Year splits at the year boundary. A move
  during the year makes the new home a long trip. A home with GPS in
  fewer months than a long holiday, or without GPS, loses to that
  holiday. A commute or weekend flat beyond `away_km` gives many short
  trips. A trip with GPS only every few days falls apart. The runbook
  maps each to a `params.yaml` setting; the rule stays simple.
- Output: `select/<year>.json` lists the thresholds used and the trips
  (dates, photos, suggestions, place, km from home) and `select/<year>.trips.txt` holds
  the same as a table. The run script sends the table through the
  bridge (`trips <year> <file>`), and the app shows it.
- Variant `event` (candidate from 4.2): an event is a trip or one day
  outside trips. Event e may take at most ceil(K · n_e^b / Σ n^b) of the
  K slots, with n_e its ranked photos. It may also take no more than its
  number of moments. The exponent b comes from the training years: the
  multinomial likelihood of their favorites per event, on a grid from 0
  to 1.5. Selection takes the best photo of a moment, in score order,
  while its event is below its limit; kept favorites count toward it.
  Slots the limits leave go to the best remaining moments. The limits
  only stop one event from crowding out the others. Forced quotas
  (largest remainder) came first and lost 0.45 recall on a taste that
  ignores events. There, the remainders, not the scores, chose which
  small events got a slot. The backtest decides between `event` and
  `moment`; `moment` stays the default.

## 5. Tests

- `simulations.py` writes a seeded manifest, tiny previews and
  `truth.json` with a planted taste rule. Tests: recall on the planted
  truth beats the baselines. Permuted labels of the test year do not
  change the selection. No positives stop the engine. The `select`
  output holds only manifest ids and at most K lines. Reordered manifest
  rows recompute no features (S5).
- Apply script on the dev stack: favorites unchanged; only
  `photobook-<year>` changes; a second run changes nothing.
- `export.sql` against the dev stack, per NC major.
- Each test turns red when a change removes its guard.

## 6. Efficiency

Sandbox (4-core Xeon 2.3 GHz, 3 threads); the host is 1.5 to 3 times
slower (estimate):

| Step | ms per photo |
|---|---|
| decode 1024 preview (twice: embed, quality) | 20 (estimate) |
| SigLIP 2 B/16 vision tower at 224 | 106 |
| dHash, Laplacian, exposure | 6 |
| total | 132 |

- Step 1: photos in the years that the target uses × 132 ms. `select`
  uses the target year and its training years. These are the N latest
  book years before it. `evaluate` uses the test years and their training
  years.
  Other years are not embedded. 8 book years of 10k take 3 h in the
  sandbox and 4.5 to 9 h on an idle host. If S4 projects more than a day
  under load, cap `book_years` to the newest 5 or 6.
- A yearly run: 40 to 80 min for the new year on the host.
- `evaluate`: about a minute per test year on synthetic data. Peak RSS
  on synthetic years of 12k photos: 1.3 GB to fit 4 years, 1.5 GB for a
  backtest over 8 years. S4 measures the host.
- Start when the Recognize queue is empty and in the day.
- Missing previews: S1 counts them per year with hours and GB; backfill
  per year (`occ preview:generate-all --path`), not for the whole
  library.

## 7. Usability

- Step 1: the agent hands over exact commands: `root-gate on --timer
  1h`, one-time setup, start, stop
  (`run0 systemctl --machine=nextcloud@ --user stop photobook-run`),
  status, log and result commands. The last log line says "done" and
  the counts. Step 1 has no alert; the user checks the log.
- Step 2: set the variables and run the playbook once. Each year, add
  the new year to `years`. After the book, add it to `book_years` and
  `assisted_years`, because its favorites came from the suggestions. Start
  with "Suggest photos" in the app, or with
  `run0 systemctl start --no-block nextcloud-photobook@2026.service`.
  The app shows the state and the backtest tables.
  A failure alerts through ntfy. Review in Memories → Tags →
  `photobook-2026`; favorites stay in the tag. A re-run changes the tag
  only after new photos, a new K or a new variant. Remove the tag after
  the book with `occ tag:delete <id>`.

## 8. Failure modes

| Failure | Handling |
|---|---|
| Preview missing | listed in `select/<Y>.json`; backfill (6), re-run |
| No EXIF date | wrong year; S1 counts |
| Fewer than 2 test years | no backtest; reported |
| No positives | engine stops |
| Engine fails, reboot | no tag change; the next run reuses the cached photos |
| Apply fails halfway | re-run; the diff finishes it |
| NC upgrade changes a table | `export.sql` test per NC major |
| Request while a run is active | waits unread; starts when the run ends; the page can withdraw it |
| Host does not read a request | the page shows it and names the path unit |
| Run killed without its traps (power loss) | `running` until 37 h old, then the page calls it stale and accepts requests |
| Unit run while a backtest started by hand runs | `ExecCondition` skips the unit; the backtest goes on |

## 9. Security

- Engine: no network, no capabilities, read-only root, no secrets;
  previews read-only, own state `:Z`.
- DB: read-only session, uid quoted by psql.
- Apply: validated ids; only `photobook-<year>` changes.
- App bridge: the app writes only the target. The host reads it as
  `www-data` in the container, root checks it by regex and starts only
  `nextcloud-photobook@<year|evaluate>`. Status details pass a
  character allowlist. The route needs an admin and the CSRF token.
- Tags: visible to everyone who can see the file; one activity stream
  entry per assignment and user with access, no mail by default.
- Supply chain: packages from `uv.lock` (one source archive, see 3.2),
  pinned models, `.containerignore` keeps photos and fixtures out. CI:
  `MArpogaus/image-builder-action` builds, verifies and pins every base
  image and attaches SLSA provenance. It signs in the environment
  `release` with its secret `SIGNING_SECRET`, the key of `cosign.pub`,
  which other images of the author share. The environment admits only
  `main`, `dev` and `v*` tags. The step 1 commands pin the image by digest. Only the provenance
  job gets an OIDC token, because the build job signs with the key. The
  SLSA attester keeps its tag, because verifiers match that tag in its
  certificate identity. Its `watch-jobs` value matches no job of the run,
  so the attester waits for no other job. A tag on the provenance
  referrer keeps the registry from removing it.
- Host data stays in the 0700 subvolume, out of backups.

## 10. Build order and spikes

0. The user's go (given 2026-12-12: "when converged and no open
   blockers start implementing the MVP").
1. Step 1: repo `nextcloud-photobook`, `export.sql` and the S1 queries
   first, engine and tests on synthetic data, image and CI.
   User-owned actions: create the GitHub repo and allow pushes, add
   the secret `SIGNING_SECRET` of the environment `release`, set the package visibility
   (Q2). The user runs S1, then the backtest on the host; the agent runs
   S2 on the test VM.
2. After a pass in S6: step 2, with the selfhosted cycle. The cycle is
   a fresh VM, a deploy, a second deploy with `changed=0` and
   `functional_test.sh`. The test checks that the unit exists and is
   inactive, that `data/photobook` is a 0700 subvolume, and the logind
   session count. A tagged release and a submodule pin follow.
3. The bridge and the app (F), 0.2.0. The path unit joins S2.
4. Trips and the variant `event`, 0.3.0. The next steps and the
   feature backlog are in `docs/backlog.md`.

| ID | Question | Who, where |
|---|---|---|
| S1 | Favorites per year against book sizes (gives `book_years`); photos outside the home storage; 1024 preview coverage incl. pre-NC-33 previews; no EXIF date; production `dbuser` | user, host, read-only SQL from the agent |
| S2 | `--cgroups=split` limits, SELinux `:Z` with the nested `export:ro` mount, preview permissions, nested `systemd-run`, a stop of the root unit stops the inner unit, journal commands, activity entries; the request path unit on the data directory with SELinux, the bridge as `www-data`, the app install from the image | agent on the test VM (user starts it) |
| S3 | CI build and sign by digest; host pulls; image size | agent (CI), agent on the VM |
| S4 | Time and peak RSS per photo and of `evaluate` under load | user, host |
| S5 | The driver with the production run flags: read-only root, cache reuse, unchanged lists compute nothing | agent, sandbox |
| S6 | Backtest pass or fail | user, host |

## 11. Open questions

- Q1: Development data. Default: synthetic data for the ML tests, an
  open photo collection only for plumbing and timing; the user's photos
  only on the host. The user's instruction was cut off.
- Q2: Package visibility. Default: public (code and Apache-2.0 models,
  no pull secret). Alternative: private with a pull secret.
- Q3: Signing key. Default: the existing key, used by
  `image-builder-action` in the environment `release`. Alternative: a separate key (host policy code and
  Ignition change).
