# Backlog and next steps

State: 0.2.0 released (app and bridge). On `dev` after it: trip detection,
the trips table in the app and the variant `event` (design 4.4).

## Next steps

| # | Step | Who, where | Gives |
|---|---|---|---|
| 1 | Push `dev`, `main` and the tags to the private repo; CI builds the image | agent | code off the ephemeral container, image `ghcr.io/marpogaus/nextcloud-photobook:dev` |
| 2 | S1: `sql/inventory.sql` (read-only) | user, host | photos, favorites, previews, `no_exif_date` per year; `book_years` |
| 3 | Image on the host: pull the signed CI image (needs the environment `release` with `SIGNING_SECRET`, Q2, Q3) or `podman build` from a checkout | user, host | the engine on the host |
| 4 | S6 on a subset: `years` and `book_years` = the 4 latest book years, then `photobook-run.sh evaluate` | user, host | backtest tables, S4 times; embeddings that later runs reuse |
| 5 | Release 0.3.0: docs, code review (at most 3 rounds), tag, merge | agent | trips and `event` in a release |
| 6 | S2 on the test VM: units, path unit, bridge, app, apply | agent on the VM | the write path checked |
| 7 | Production: app and units, a year run with apply | user, host | suggestions under the tag `photobook-<year>` |

Step 4 needs at least 4 book years: 2 test years, each with 2 earlier book
years. Embedding takes 40 to 80 min per year on 3 threads, so 4 years run
over a night. Only the aggregate tables leave the host.

## Features, by priority

1. **Undated photos.** Priority after S1: build it when `no_exif_date`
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
2. **Monthly best.** The best N photos of each month, one per moment,
   as tags `photobook-<year>-<mm>` or albums.
3. **Albums.** The suggestions as an album per year and per trip,
   through the app (Memories shows albums), next to the tag.
4. **Q4: per-photo reuse of embeddings.** Matters once the app re-runs
   years with late uploads.
5. **Candidate variants from design 4.2:** pairwise favorite-over-sibling
   ranker, MMR, Recognize faces, MediaPipe eyes and smile, object tags.
