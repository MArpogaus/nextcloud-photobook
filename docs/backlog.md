# Backlog and next steps

## Goal

A self-improving "Rückschau" for a Nextcloud photo library. One index
holds the data of each photo. Collections read that index in different
ways. Examples are the best shots of a year or of a trip. Others are a
person or a place over the years, or a topic. The user's favorites teach the ranking.

A favorite is a photo that the user likes, not a book photo. The user
makes each book from an album of their own. Rückschau suggests albums
of a year and of its trips as a start for these albums (2026-12-15).

State 2026-12-14: on `dev` the engine writes the picks, the trips and
the strict copies of a year. The app rueckschau sets the tag, the
albums and the copies review. Both run end to end on the test VM. The
production host still runs the old `photobook` names.

## Concept

| Level | Holds | Built |
|---|---|---|
| L0 index | per photo: embedding, quality, time, position, place, faces, favorite | a nightly timer, only new or changed photos |
| L1 structure | moments, motives, scenes, trips, copies, people, places | each run, from the index |
| L2 taste | a model trained on the favorites | each run |
| L3 collection | a filter, a ranking, a size and a spread | each year run, one per collection |

A collection is a view of the same data. It never embeds again.

| Collection | Filter | Ranking | Output |
|---|---|---|---|
| Year | one year | taste, one per motive | tag and album |
| Trips | each trip of the year | taste, spread over the days | one album per trip |
| Person over time | one Recognize cluster | taste, a few per year | album (later) |
| Place over time | one place | taste, a few per visit | album (later) |
| Topic | a text query to the SigLIP 2 text tower | taste | album (later) |
| Month | each month of the year | taste | album (later) |
| Day out | each day outside the trips with many photos | taste | album (later) |

Only the favorites give a ground truth. The backtest measures how well
the model finds them in a year. The user reviews the albums in Memories.

An album of a collection updates with each run until the user freezes
it. A frozen album never changes.

## Plan (agreed 2026-12-14)

The redesign comes before the host migration. The host then installs
once, through the Ansible role of step 4.

### 1. Index (photosieve)

Done 2026-12-14, in the pull request `cloud/index-collections` to `dev`.
`docs/design.md` 3.2 and the section "Index" of `docs/operations.md`
describe it.

### 2. Collections (photosieve)

Done 2026-12-15, in the same pull request. `docs/design.md` 3.1 and 3.3
and the section "Collections" of `docs/operations.md` describe it.

### 3. Units (rueckschau)

A first part is in the pull request `cloud/collection-targets` of
rueckschau: its run script uses the targets of steps 1 and 2. The units
and the targets of the app stay.

- All units run in the systemd manager of the service user. No root
  units, no `/etc/rueckschau.env`, no `--machine=` hops.
- `rueckschau-index.timer` starts at 03:30, after the nightly reboot,
  with `RuntimeMaxSec=3h`. The first backfill runs as a one-off job.
- The 36 h run limit and the 37 h stale rule go away: a collection run
  takes minutes.

### 4. occ as the one interface (rueckschau)

- `occ rueckschau:export <user>` writes the manifest to stdout through
  the database connection of Nextcloud. The host needs no `psql` and
  no `podman exec` into the database. The export runs in a read-only
  transaction. Step 9 adds a second export for the faces.
- `occ rueckschau:take-request` returns and removes a waiting request.
  A user timer runs it every 5 min and starts the run.
- `occ rueckschau:import <year>` reads the result files on stdin and
  checks them as the bridge does today. `rueckschau-bridge.sh` goes
  away.

### 5. Install (rueckschau)

- An Ansible role in the rueckschau repo, pinned under
  `home-server/services/` like the other services. It creates the state
  subvolume and templates `params.yaml` from the role config. It
  installs the scripts and the user units, and copies the app into
  `custom_apps`.
- The image digest is a role default, so Renovate bumps it.
- `docs/install.md` keeps the role variables, the backtest gate and
  the trash notes only.
- Test on a fresh VM, then migrate the host once through the role.

### Kept on purpose

The engine runs without network and reads previews only. The taste
model has a backtest gate. Each pick has a reason. Deletes go to the
trash only, with protected folders. The app pages are admin only.
AppAPI stays out: HaRP holds the container socket, and manual-install
is for development only.

## Plan: more suggestions (draft 2026-12-15)

Not agreed yet. Each step starts with a design that the user agrees
to, then the code. The measures of step 6 are the exception: they only
add to a report.

The index also gives the best photos of a month, a day out, a scene
and a person, and photos for the trash. Each kind reads the index and
its structure (L1). None embeds again.

Terms: a scene of the user is a motive of the engine: the photos of
one event that show the same thing. Only the variant `motive` makes
motives. The `scene` of `scenes.py` and of `photos.tsv` is a run of
photos in time, which this plan does not use. The photos of a burst lie
in one moment. A day out is a day outside the trips with many photos;
the user calls it a moment.

### 6. Measures, then the review view

The measures go into the report of `evaluate`, before its verdict
line. They run for each variant, on the test years of the backtest
(`docs/design.md` 4.3), from its scores:

- The top shot of a group: the share of groups with a favorite and 2
  or more photos whose top score is a favorite. The groups are the
  moments, and the motives of the variant `motive`. Training drops the
  siblings of a favorite (`training_mask`), so this order is not
  trained. Default gate: the top score beats a random shot and the
  sharpest shot.

Then a design note for the review view. Each collection makes albums,
so months, days out and people would fill the album list of the user.
Neither albums that reset nor albums that only grow fit the use (user,
2026-12-15). The year page of the app already shows every photo of a
year in motive groups, best score first. The note sets:

1. Where the user reviews: in Memories (albums, tags) or on a page of
   the app. A page for each user changes "The app pages are admin
   only" (Kept on purpose). A user then sees only the results of a run
   over the files of that user.
2. What a suggestion becomes: an album, a tag, or an entry of the app
   until the user accepts it.
3. What accept and reject do, and what the next run does with a
   rejected photo.
4. How the decisions reach the engine: in the export of step 4, or as
   a second input file.

The decisions stay apart from the favorites. A reject of an album
suggestion means "not in this album", not "a bad photo". `shown.tsv`
already records each suggestion and its first date. Research comes
first: Memories, the Photos app and the Nextcloud app framework.

### 7. Trash suggestions (photosieve, rueckschau)

The copies review (rueckschau `docs/design.md` 2.5) takes the new
kinds. Its page gets unchecked boxes and a button "Keep" next to "Move
to trash" and "Skip". The journal records each click of trash or keep,
with the path of the file.

Nextcloud empties the trash after the retention time (rueckschau
`docs/install.md`). A copy leaves its keeper, but a burst or a failed
photo has no copy. So the new kinds:

- show only when the host keeps trashed files for at least 30 days
  (`trashbin_retention_obligation`). The page names that time.
- list only photos of book years, because their favorites are
  complete.
- list only photos that Recognize has processed, so that a face count
  of 0 is true. The step first checks how the export tells them.

The new file `select/<year>-year.trash.tsv` lists each candidate once,
with its kind, its keeper and its reason. A photo that fits two kinds
takes the first of `copy`, `burst` and `failed`. The keeper is the top
shot or the better photo, and never a candidate itself.

At each click the app checks each photo again, after the move of the
photo before it. The checks of 2.5 stay; the pixel check holds for
`copy` only. New checks: the keeper is still a file of the user. The
photo is in no album of any user. It has no share, also none through a
parent folder or a link. The step first checks how the app finds every
album and share of a file.

The kinds, safest first:

1. `copy`: strict copies. Done.
2. `burst`: the other photos of a moment under a stricter rule than
   the moment rule: a shorter gap, a smaller dHash distance and a
   higher cosine. Never a motive: the favorites of a year hold several
   shots per motive (`docs/design.md` 4.2). Never a photo with another
   face count than the top shot. Only when the top shot of step 6
   passes its gate. Else the pairwise favorite-over-sibling ranker
   (Later, "Candidate variants") comes first.
3. `failed`: blur (low `sharpness`), or an almost black or white frame
   (`dark`, `bright`). The keeper is a better photo of the same
   moment. Never a photo with a face. The sharpness runs at 512 px, so
   it sees gross blur only. `dark` and `bright` also match night,
   fireworks and snow.

The thresholds of each kind are keys of `params.yaml`. The design of
the step sets their start values from the data.

Measure: each new kind starts as a trial of its first 100 suggestions.
The app counts the clicks of trash and keep; a skip counts as neither.
The kind stays on only when the share of trash clicks reaches a gate:
an admin setting, by default 90 %.

### 8. Months and days out (photosieve)

- A filter `months` takes each month of the year on its own, like
  `trips` takes each trip. The size holds per month.
- A filter `days_out` takes each day out on its own. It uses the events
  of `trips.py`. The least number of photos of a day out is a new key
  of the collection entry. `FIELDS` of `collection.py`,
  `docs/operations.md` and the template change with it.
- The review view of step 6 decides if month albums add value next to
  the album of the year.

### 9. People (rueckschau, photosieve)

- A second export, next to the manifest of step 4, writes a faces
  table. It has one row per face of a named cluster: the fileid and the
  Recognize cluster id. It reads neither the face vector nor the name.
  It runs read-only, like the manifest export.
- First check two facts: Recognize keeps the cluster ids when it
  clusters again, and it leaves the title of an unnamed cluster empty.
  If the ids change, the step stops. The research did not read the
  clustering code (rueckschau `docs/research/recognize_fork.md`).
- A filter `people` takes each cluster of the faces table on its own
  within a year, like `trips`. "Person over time" is the set of these
  picks over the years; the review view of step 6 shows it. The
  ranking is the taste score.
- Measure: the favorites that show the person, pooled over the years.
  A person has few favorites in a year, so the measure is weak.

### For all steps

- Contract (`docs/design.md` 3.1): a new target, output file or
  required input raises the number. A new export column or file gets
  its column list in `test/golden/`. A new measure changes
  `test/golden/report-moment.txt`. A new filter alone changes neither.
- A new file reaches the app only through the import of step 4, with
  a header check and a size cap. Rueckschau changes in the same
  release.
- Guards: each check gets a test that fails without it. The engine
  checks run on synthetic data, the click checks on the dev stack like
  the copies review. Each gate has a default that the user can change.
- Order: steps 3 to 5 above, then 6, 7 with `burst`, 8 and 9. The kind
  `failed` follows `burst`.

## Later

- **Undated photos.** Build it when `no_exif_date` is a relevant share
  of a year (2018: 4 237 of 7 130). Photos without an EXIF capture
  date (WhatsApp and other messengers strip it) get the file time from
  Memories, which can be years off.
  - Export a flag `dated`: the EXIF JSON of `oc_memories` has one of
    the keys Memories reads (`SubSecDateTimeOriginal`,
    `DateTimeOriginal`, `SubSecCreateDate`, `CreateDate`) with a date
    that does not start with `0000`. A regular expression on the text,
    so a broken JSON row cannot fail the export.
  - Undated photos never place by their date: no trip, no day event,
    no label in the year of their file time.
  - A step `place` after `embed` searches the dated photos of all
    years in `years` (no time window) for each undated photo:
    - copy: dHash distance at most 6 and cosine at least 0.9, mostly a
      messenger copy of a photo of the library;
    - similar: cosine at least a threshold. The threshold is the
      smallest calibrated value at which the nearest dated photo outside
      ±10 min lies in the same event (trip or day). This holds for at
      least 90 % of sampled dated photos. No threshold reaches 90 %: no such
      placements.
  - A placed photo takes the date of its match, so it joins that
    moment and its event. The engine never suggests a copy and its
    original together. Its favorite counts in that year.
  - Unplaced photos stay out of the suggestions; the year report
    counts them. Years outside `years` hold no matches.
  - Cost: nothing embeds again; the split by file time stays. The
    search over about 50 000 dated photos takes seconds per 1000
    undated photos.
  - Tests: the generator scrambles the dates of a share of photos, with
    its own random stream and unchanged output by default. Copies land in
    their true moment. Wrong placements stay under the calibrated share.
- **Trips over New Year.** Trip detection runs per year, so such a trip
  splits into two trips. Detect over the neighbouring year when a
  trip touches the year edge.
- **Prune the index.** Delete the rows of photos that left the manifest.
  They cost disk space only.
- **Junk in the trash review.** Screenshots, receipts and pocket shots
  as a kind of step 7. It needs the SigLIP 2 text tower or labels of
  the user.
- **Eyes check.** Face Landmarker blink scores on Recognize face boxes.
  It needs 3 to 5 more examples from the user and a read-only measure
  on the host before it changes picks.
- **More copies.** Exact duplicates with equal pixels, and messenger
  copies without a capture time.
- **Candidate variants from design 4.2:** pairwise favorite-over-sibling
  ranker, MMR, Recognize faces, MediaPipe eyes and smile, object tags.

## Security decisions (discuss with the user)

Research of Recognize, Memories, Face Recognition, Preview Generator,
AppAPI and Talk. Where no app gives a pattern, the defensive default:

1. DB: a role with `SELECT` on the read tables only, read-only by
   default (no reference).
2. Worker scope: export and previews of the configured user only.
3. Results into app data: name allowlist, size cap, format check; the
   app reads through `IAppData` and never renders them as HTML.
4. Web request to the host: root reads the request file without
   following links, at most 16 bytes, regular files only.
5. Tags and albums: restricted tag, add only, never remove what the
   user set (reference: Recognize).

## Open review findings

1. Unchecked until the first host run: the cgroup delegation of
   `MemoryMax` and `CPUQuota`, the memory peak.

## Learnings

- The time goes into embedding: about 0.4 s per photo on 3 threads.
  A year of the user holds 2 000 to 17 000 photos.
- The inventory of 2026-12-12: favorites per year are 0 to 44 up to
  2022, then 204 (2023), 560 (2024), 630 (2025). `oc_memories.exif`
  compares as text on the host.
- The host's `/etc/containers/policy.json` rejects every image it does
  not list. `ghcr.io/marpogaus` needs a signature for
  `marpogaus-cosign.pub`, the key of `cosign.pub`. A host build fails on
  the unlisted uv and python bases, so the CI image is the only path.
- `image-builder-action` resolves each `FROM` tag itself and refuses a
  `tag@digest` reference.
- A window holds no home photos, so the trips table of a window needs
  `trips.home`. The collection `trips` and the variant `event` use the
  trips.
