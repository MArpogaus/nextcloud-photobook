# Backlog and next steps

State: 0.3.0 released. On `dev` after it: the image comes from
`image-builder-action` (signed with the shared key, SLSA provenance), a
day window per year, and the host script follows no symlink from the
engine's state.

## Next steps

| # | Step | Who, where | Gives |
|---|---|---|---|
| 1 | Smoke run: `years` 2025 and 2026, `book_years` [2025], `window` 2026: 2026-11-06 to 2026-11-25, `photobook-run.sh 2026` | agent, host | Thailand suggestions; embed and memory figures of the host (S4) |
| 2 | Look at the suggestions in Memories; tag them only on the user's go (`photobook-apply.sh`) | user | a first judgement of the quality |
| 3 | Release 0.3.1: the fixes of the smoke run, `main`, tag, repo public | agent | the image that the host runs |
| 4 | Year run 2026 without a window, over a night; 2025 embeddings are reused | user, host | suggestions for the whole year |
| 5 | Backtest: the 4 latest book years, `photobook-run.sh evaluate` | user, host | the verdict per variant (S6) |
| 6 | S2 on the test VM: units, path unit, bridge, app, apply | agent on the VM | the write path checked |
| 7 | Ansible: an optional part of the Nextcloud deployment (app, units, env file, state subvolume) | agent, VM first | no hand-made host state |
| 8 | Periodic run (feature 1) | agent | new photos get suggestions without a click |

## Learnings

- The time goes into embedding the training years: 40 to 80 min per year
  on 3 threads. One book year trains a smoke run; the backtest showed
  that 4 book years rank better.
- The host's `/etc/containers/policy.json` rejects every image it does
  not list. `ghcr.io/marpogaus` needs a signature for
  `marpogaus-cosign.pub`, the key of `cosign.pub`. A host build fails on
  the unlisted uv and python bases, so the CI image is the only path.
- `image-builder-action` resolves each `FROM` tag itself and refuses a
  `tag@digest` reference.
- A window holds no home photos, so the trips table of a window needs
  `trips.home`. The selection does not use the trips.

## Features, by priority

1. **Periodic run ("Rückschau").** A user timer runs the current year
   every night after the preview job, only when new photos arrived since
   the last export. Embeddings per photo (feature 5) make a nightly run
   take minutes. The suggestions replace the tag `photobook-<year>`, so
   the apply step must remove its own stale tags and never a tag that
   the user set by hand. Open: an album per trip or month instead of
   one tag (features 3 and 4).
2. **Undated photos.** Priority after S1: build it when `no_exif_date`
   is a relevant share of a book year. Photos without an EXIF capture
   date (WhatsApp and other messengers strip it) get the file time from
   Memories, which can be years off.
   - Export a flag `dated`: the EXIF JSON of `oc_memories` has one of
     the keys Memories reads (`SubSecDateTimeOriginal`,
     `DateTimeOriginal`, `SubSecCreateDate`, `CreateDate`) with a date
     that does not start with `0000`. A regular expression on the text,
     so a broken JSON row cannot fail the export.
   - Undated photos never place by their date: no trip, no day event,
     no label in the year of their file time.
   - A stage `place` after `embed` searches the dated photos of all
     years in `years` (no time window) for each undated photo:
     - copy: dHash distance at most 6 and cosine at least 0.9, mostly a
       messenger copy of a photo of the library;
     - similar: cosine at least a threshold calibrated on dated photos:
       the smallest threshold at which the nearest dated photo outside
       ±10 min lies in the same event (trip or day) for at least 90 % of
       sampled dated photos. No threshold reaches 90 %: no such
       placements.
   - A placed photo takes the date of its match, so it joins that
     moment and its event; a copy and its original are never both
     suggested. Its favorite counts in that year.
   - Unplaced photos stay out of the suggestions; the year report
     counts them. Years outside `years` hold no matches.
   - Cost: nothing embeds again; the split by file time stays. The
     search over about 50 000 dated photos takes seconds per 1000
     undated photos.
   - Tests: the generator scrambles the dates of a share of photos
     (own random stream, unchanged output by default); copies land in
     their true moment; wrong placements stay under the calibrated
     share.
3. **Monthly best.** The best N photos of each month, one per moment,
   as tags `photobook-<year>-<mm>` or albums.
4. **Albums.** The suggestions as an album per year and per trip,
   through the app (Memories shows albums), next to the tag.
5. **Q4: per-photo reuse of embeddings.** Needed by the periodic run:
   a new photo embeds alone, not its whole year.
6. **Candidate variants from design 4.2:** pairwise favorite-over-sibling
   ranker, MMR, Recognize faces, MediaPipe eyes and smile, object tags.

## Open review findings

1. `photobook-apply.sh` stops at a suggested photo deleted after the
   export, and a rerun stops again; only a new run fixes it.
2. `sql/inventory.sql` counts favorited folders and documents in
   `favorites_not_indexed`.
3. The SQL runs with the database role of the Nextcloud service; only
   the session is read-only. A role with `SELECT` only on the read tables
   is safer.
4. The build installs the build system from the network without pins.
5. Unchecked until the first host run: `oc_memories.exif` as text, the
   cgroup delegation of `MemoryMax` and `CPUQuota`, the memory peak.
