# Backlog and next steps

## Goal

A self-improving "Rückschau": Nextcloud shows the best shots of each
past trip, month and year, and keeps them current as photos arrive.
The user's favorites teach the ranking; each new favorite improves it.
A printed photo book is one use of a year's selection, not the goal.

State: 0.3.0 released. On `dev`: the image from `image-builder-action`
(signed, SLSA provenance), a day window per year, hardened host
scripts and build tools from `uv.lock`. Hooks are frozen to SHAs. A
cache for each photo holds embeddings and quality features. Repo public.

## Fit with the goal

| Need | State |
|---|---|
| Rank by personal taste | yes: classifier on SigLIP 2 embeddings, labels from favorites |
| Trips, moments, events | yes: trip detection, moment and event variants |
| Months | no: feature M2.2 |
| Show it in Nextcloud | partly: one restricted tag per year; no albums (M2.1) |
| Current without a click | no: runs by hand, a year at a time (M1.3, M2.3) |
| Learns from new favorites | partly: favorites of listed years only; no feedback loop (M3) |
| All past years | no: each year embeds on demand (M2.3) |

The engine fits. The frame does not yet: the names (`book_years`,
`rueckschau-<year>`), the yearly batch and the backtest assume printed
books. M3.1 renames once the shape is clear; no aliases before 1.0.

## Milestones

### M0: first results (2026-12-12)

| # | Step | Gives |
|---|---|---|
| 1 | Smoke run Thailand: train 2025, rank 6. to 25.11.2026, k 200 | first suggestions on real data |
| 2 | Tag them (`rueckschau-apply.sh`) on the user's go; the user judges in Memories | a quality signal: share the user would star, good shots missed |
| 3 | Night run: all of 2026 without a window, with the signed CI image by digest | the CI path proven end to end; suggestions for 2026 |

### M1: a maintained baseline

1. Release 0.3.1: review loop (two clean rounds), `main`, tag.
2. Remove the temporary host build: policy exception, local image,
   `~/src/photobook`.
3. A nightly user timer for the current year (full year until M2.3).
4. Ansible: an optional part of the Nextcloud deployment (app, units,
   env file, state subvolume, timer); test VM first.
5. S2 on the test VM: units, path unit, bridge, app, apply.
6. **Fast apply.** `occ` boots Nextcloud for each photo, about 11 s.
   One PHP process changes all tags instead: rueckschau
   ships `php/tag.php`, and its apply script pipes it into
   `podman exec -i -u www-data nextcloud-app php -- <tag> <ids>`, as
   with its export query. The script loads `lib/base.php` and uses
   `ISystemTagManager` and `ISystemTagObjectMapper`. It skips ids that
   `IRootFolder::getFirstNodeById` does not find. The psql member query
   and all checks of the apply script stay. Needs the dev stack for
   its test, so it waits for S2.

### M2: Rückschau collections

1. **Albums.** One album per trip, month and year through the app
   (Memories shows albums). The app owns these albums and never edits an
   album of the user. Design:
   - Source: `select/<year>.photos.tsv` (slot, trip, event, motive).
     A trip album holds the picks of the trip, a month album the best N
     picks of the month, one per motive.
   - Names: `Rückschau <year>`, `Rückschau <year>-<month>`, and
     `Reise <first day> to <last day>` for a trip. No place names,
     because the engine has no geocoder.
   - Write: the same one PHP process as fast apply (M1.6), with the
     album mapper of the Photos app (`oc_photos_albums`,
     `oc_photos_albums_files`). It adds and removes only the
     difference, as with the tag.
   - Ownership: the app keeps the ids of the albums that it created in
     its app data. It changes only these albums. An album of the user
     with the same name stays untouched, and the app takes another name.
2. **Monthly best.** The best N shots of each month, one per moment.
3. **Embed all photos once.** The cache holds each photo, so a nightly
   run embeds only new or changed photos. Embed all 72 800 photos once
   (about 8 h on 3 threads, over nights).
4. **Past years.** Collections for every year with enough photos, not
   only the current one.

### M3: self-improving

1. **All favorites train.** Every year's favorites are labels, book
   years weigh more. Rename `book_years` and the tag after the shape is
   clear.
2. **Feedback.** A shown suggestion that the user stars is a strong
   label; one that stays unstarred for a while is a weak negative.
3. **Quality over time.** Track per run the share of earlier
   suggestions that the user starred; the app shows the trend.
4. **Backtest without books.** Hold out favorites of a year instead of
   whole book years.

### M4: quality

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
  `trips.home`. The selection does not use the trips.
