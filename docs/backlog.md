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

## Principles

1. Data: the engine photosieve reads each photo once and keeps its
   features in the index. These are the embedding, the quality values,
   the time, the place, the faces and the favorite. The index holds a
   file once, also when several users see it.
2. Unit: the smallest unit is the motive, a group of photos of one
   event that look alike. A burst is a group of near-identical shots
   inside one motive.
3. Scope: a scope groups motives. Examples are a year, a trip (place
   and time), a person over the years, and a month with enough photos.
   More scopes can follow.
4. View: each scope has the same views, from the same score.
   - Picks: the best photos of the scope, by taste and quality, up to a
     size.
   - Best: the top photo of each motive or burst.
   - Delete candidates: the other photos of a motive or burst.
5. Score: the favorites of a user train the score of that user. Each
   view reads it, and no view trains a model of its own.
6. Reuse: a new scope or view is a new grouping or a new selection of this
   data, not a new algorithm. New data comes only for a missing fact,
   for example the person of a face.
7. Suggest only: a view only suggests. The user decides: a favorite, an
   album or the trash. Nothing goes to the trash without a click of the
   user.

## Requirements (draft 2026-12-16)

Rückschau works like the memories of the iOS and Google Photos apps,
with scopes that each user configures. The user answered the questions
of 2026-12-16; the open points follow at the end.

Users and photos:

1. Each Nextcloud user has an own Rückschau: own favorites, own score,
   own scopes and own results. No user sees the results of another user.
2. The Rückschau of a user holds the files of the user and the files
   that others share with the user.
3. A user with too few favorites gets a ranking by quality: sharpness,
   exposure and faces. The own score replaces it when the backtest of
   that user passes.

Scopes and views:

4. A scope is a config entry of the user: a name, a rule and its
   views. A rule combines building blocks: a time range, a trip, a
   place, a topic and a least number of photos.
5. A time range is a year, a month or a range of dates. A topic is a
   text query to the image model.
6. A new scope from existing blocks needs no code and no release. A
   new block, for example people, needs code.
7. Each scope has the same views: the picks (size and spread), the best
   of each motive or burst, and the delete candidates.
8. A new user starts with a default set of scopes. The app checks a
   config when it reads it, and an error names the entry and the key.
9. The first scopes are year, trips, months, place and topic. People
   come later.

Results:

10. Each nightly run refreshes the results from the index. No run
    embeds a photo again.
11. A result keeps its id across runs, so the decisions of the user
    stay.
12. A result is live until the user saves it as an album. The run never
    changes a saved album.
13. The user browses all results in a feed on a page of the app.
    Nothing comes to the user by push.
14. A saved album shows in Memories, also in its phone app.

Actions:

15. On a result, the user can favorite a photo, add it to an album or
    hide it. The user can also hide the result or save it as an album.
16. The decisions stay across runs. Only favorites train the score; a
    hidden photo does not.
17. A photo goes to the trash only on a click of the user, and only
    when the user owns the file. The checks of the copies review apply.
18. All data stays on the server.

Open:

- The form of the config: a file, or a form on the page of the app.
- The time that a nightly run of all users may take.
- A hook in Memories for an own view of results. Memories keeps the
  list of its views in its code (`ClustersBackend/Manager.php`, 11.1.4),
  so this needs a change upstream.

## Concept

| Level | Holds | Built |
|---|---|---|
| L0 index | per photo: embedding, quality, time, position, place, faces, favorite | a nightly timer, only new or changed photos |
| L1 structure | moments, motives, scenes, trips, copies, people, places | each run, from the index; people also from a faces table |
| L2 taste | a model trained on the favorites | each run |
| L3 collection | a scope, a ranking, a size and a spread | each year run, one per collection |

A collection is a view of the same data. It never embeds again. In
`params.yaml`, the key `filter` of a collection names its scope.

| Collection | Scope | Ranking | Output |
|---|---|---|---|
| Year | one year | taste, one per motive | tag and album |
| Trips | each trip of the year | taste, spread over the days | one album per trip |
| Person over time | one named Recognize cluster | taste, a few per year | album (later) |
| Place over time | one place | taste, a few per visit | album (later) |
| Topic | a text query to the SigLIP 2 text tower | taste | album (later) |
| Month | each month of the year | taste | album (later) |
| Day out | each day outside the trips with many photos | taste | album (later) |

Only the favorites give a ground truth. The backtest measures how well
the model finds them in a year. The user reviews the albums in Memories.

The albums reset to the picks in each run (rueckschau `docs/design.md`
2.3). The review view of step 6 changes this.

## Plan (agreed 2026-12-14)

The redesign comes before the host migration. The host then installs
once, through the Ansible role of step 5.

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
to, then the code. The measures of step 6 and the name `motive` in
`variants` are the exception: they only add to the report.

The index also gives the best photos of a month, a day out, a scene
and a person, and photos for the trash. Each kind reads the index and
its structure (L1); people also read the faces table of step 9. None
embeds again.

Terms: a scene of the user is a motive of the engine: a group of
photos that look alike. Only the variant `motive` makes motives. The
`scene` of `scenes.py` and of `photos.tsv` is a run of photos in time,
which this plan does not use. Below, a moment is the engine term: a
burst or a series of near-duplicates. The plan takes a day out as what
the user calls a moment; the design of step 8 confirms this with the
user.

### 6. Measures, then the review view

The measures go into the report of `evaluate`, before its verdict
line. They run for each variant, on the test years of the backtest
(`docs/design.md` 4.3), from its scores:

- The top shot of a group: the share of groups with a favorite and 2
  or more photos whose top score is a favorite. The groups are the
  moments, and the motives of the variant `motive`. Training drops the
  siblings of a favorite (`training_mask`), so this order is not
  trained. Default gate: the top score beats a random shot and the
  sharpest shot by `PASS_MARGIN`, the margin of the backtest verdict.

The default variant is `moment`, so `motive` joins `variants` for the
measure of motives.

Then a design note for the review view, in rueckschau
`docs/design.md`. Each collection makes albums, so months, days out and
people would fill the album list of the user. Neither albums that
reset nor albums that only grow fit the use (user, 2026-12-15). With
the variant `motive`, the year page of the app shows every photo of a
year in motive groups, best score first. The view shows the best shot
of each scene while the measure of motives passes its gate. The note
sets:

1. Where the user reviews: in Memories (albums, tags) or on a page of
   the app. A page for each user changes "The app pages are admin
   only" (Kept on purpose). The import then takes the user, and the
   app stores the results per user.
2. What a suggestion becomes: an album, a tag, or an entry of the app
   until the user accepts it.
3. What accept and reject do, and what the next run does with a
   rejected photo.
4. How the decisions reach the engine: in the export of step 4, or as
   a second input file.
5. Which variant the host runs.

The decisions stay apart from the favorites. Only a click of trash or
keep on a trash suggestion is a quality label. A reject of an album
suggestion means "not in this album". `shown.tsv` already records each
suggestion and its first date. Research comes first: Memories, the
Photos app and the Nextcloud app framework.

### 7. Trash suggestions (photosieve, rueckschau)

The copies review (rueckschau `docs/design.md` 2.5) takes the new
kinds `burst` and `failed`. Their photos start unchecked. A button
"Keep" joins "Move to trash" and "Skip group". The page shows each
candidate with its keeper and its reason, with the measured values.
The app cannot check a reason, so the user decides. Each of the three
buttons closes the group, so a photo gets at most one label. The
journal holds one line per label: the kind, the path, and trash or
keep.

Trashing a copy loses no picture. Trashing a burst or a failed photo
does, once Nextcloud empties the trash. So the new kinds:

- show and move a photo only when `trashbin_retention_obligation` is
  `disabled`, or two numbers whose first is at least 30 (for example
  `30, 365`). `auto`, no value and `30, auto` can empty the trash at
  any age (`Expiration` of the trash app). The click checks this again,
  and the page names how long a trashed photo stays.
- list only photos of book years that are not assisted years
  (`docs/design.md` 4.1). Only there are the favorites complete and
  free of the suggestions.
- list only photos that Recognize has processed, so that a face count
  of 0 is true.

A hidden kind shows its reason on the page. An admin setting turns
each new kind off. The step first checks how the export tells
processed photos, and how the app finds every album and share of a
file. If a check fails, `burst` and `failed` stay off.

The collection `year` writes `select/<year>-year.trash.tsv` next to
`copies.tsv`. It lists `burst` and `failed` only, each candidate once,
with its kind, its keeper and the measured values. The app builds the
reason text from them. The import checks that each fileid is in the
manifest of the year. A member or keeper of a `copies.tsv` group is
never a candidate, and `burst` goes before `failed`. A keeper is never
a candidate in any row. A photo without a keeper is not listed. A
group is the rows of one kind with one keeper; its id names both.

At each click the app checks each photo again, after the move of the
photo before it. The checks of 2.5 stay; the pixel check holds for
`copy` only. New checks, for all kinds: the keeper is still a file of
the user. The photo is in no album of any user. It has no share, also
none through a parent folder or a link.

1. `burst`: the other photos of a moment under a stricter rule. The
   gap is shorter, the dHash distance smaller and the cosine higher.
   The keeper is the top shot. Never a motive: the favorites of a year
   hold several shots per motive (`docs/design.md` 4.2). Never a photo
   with another face count than the top shot. The design repeats the
   measure of step 6 on these groups, and `burst` ships only when it
   passes. Else the pairwise favorite-over-sibling ranker (Later,
   "Candidate variants") comes first.
2. `failed`: blur (low `sharpness`), or an almost black or white frame
   (`dark`, `bright`). The keeper is a photo of the same moment with a
   higher score and no failed mark. Never a photo with a face. The
   sharpness runs at 512 px, so it sees gross blur only. `dark` and
   `bright` also match night, fireworks and snow.

The thresholds of each kind are keys of `params.yaml`. The design of
the step sets their start values from the data.

Gate: a moved photo is a trash label. Each unchecked photo of a trash
click is a keep label, and so is each photo of a keep click. A skip
gives no label. A new kind stays on only while the trash share of its
last 100 journal lines reaches a gate. The gate is an admin setting,
with a default of 90 percent. Below 100 labels the kind stays on, and
the page shows the count. A kind below the gate stays off until the
admin turns it on again; its count then starts again.

### 8. Months and days out (photosieve)

- A filter `months` takes each month of the year on its own, like
  `trips` takes each trip. The size holds per month.
- A filter `days_out` takes each day out on its own. It uses the events
  of `trips.py`. The least number of photos of a day out is a new key
  of the `trips` block of `params.yaml`.
- The review view of step 6 decides if month albums add value next to
  the album of the year.

### 9. People (rueckschau, photosieve)

- A second export, next to the manifest of step 4, writes a faces
  table. It has one row per face of a cluster that has a title and
  belongs to the user: the fileid and the Recognize cluster id. It
  writes neither the face vector nor the name. It runs read-only, like
  the manifest export.
- The faces table is a required input of the filter `people`. A
  required input raises the contract number; this step adds that rule
  to `docs/design.md` 3.1.
- First check two facts: Recognize keeps the cluster ids when it
  clusters again, and it leaves the title of an unnamed cluster empty.
  If a check fails, the step stops. The research did not read the
  clustering code (rueckschau `docs/research/recognize_fork.md`).
- A filter `people` takes each cluster of the faces table on its own
  within a year. Unlike trips, the clusters overlap: a photo can show
  two people. "Person over time" is the set of these picks over the
  years; the review view of step 6 shows it. The ranking is the taste
  score.

### For all steps

- Contract (`docs/design.md` 3.1): a new target or output file raises
  the number. A new export column, input file or output file gets its
  column list in `test/golden/`. The engine checks a new input file
  when it reads it. A new measure changes
  `test/golden/report-moment.txt`. `photos.tsv` names no month and no
  cluster, so the designs of steps 8 and 9 set how a pick names them.
- A new output file joins the import of step 4 and its checks.
  Rueckschau changes in the same release.
- Guards: each rule and each check gets a test that fails without
  it. The engine checks run on synthetic data, the click checks on the
  dev stack like the copies review. The generator of `simulations.py`
  writes the new input files, with its own random stream and no new
  file by default.
  Each measure gets a test on the synthetic year, the measure of
  motives with the variant `motive`. The report prints each measure
  with its gate. The design of each album kind names its measure and
  gate.
- Order: the measures and the note of step 6 first. Steps 3 to 5
  above follow, because the view and each new file need the import of
  step 4. Then the review view, then 7 with `burst`, then `failed`,
  then 8 and 9.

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
