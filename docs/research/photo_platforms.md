# Self-hosted photo platforms and OSS culling tools as components for an annual Nextcloud photo-book selection (research status: 12 Dec 2026)

Context for the report writer: The setup is Nextcloud 35 in a rootless Podman pod, CPU only, with Memories as the UI and Recognize for tags and faces. Each year the job should propose 200–500 candidates from 6–12k photos. Favorites from previous photo books serve as training labels, and favorites stay the user's final pick. A sidecar container can mount the NC data directory read-only.
Note: Some GitHub pages show dates without a year (releases list). The year was inferred from context (e.g. Immich 3.0 = 1 Jul 2026, so "Nov/Dec" releases are 2026). That is marked where it applies.

## Facet (github.com/ncoevoet/facet): capabilities, headless use, labels, deployment, activity

### Takeaway
Facet comes closest of all the candidates to the use case. It is a local scoring and culling engine with 9 quality dimensions, burst/similar/scene grouping, auto-cull with a keeper budget, and a personal "My Taste" ranker. Favorites, stars and rejects can be turned into training pairs. It has a CLI, an HTTP API and CSV/JSON export, ships as a Docker image with a CPU profile, and is MIT-licensed. It is extremely active (release 1.33.0 on 9 Dec 2026, weekly releases), but depends mainly on one maintainer. No CPU throughput figures are published. Immich sync only runs Facet → Immich, so it does not import Immich favorites.

### Cited Findings
**Scoring and models**
- Each photo gets 9 dimensions: aesthetic quality, composition, face quality, eye sharpness, technical sharpness, color, exposure, subject saliency, dynamic range. There are 30+ content categories (portrait, landscape, macro, street …), each with its own weights. — [Facet README](https://github.com/ncoevoet/facet)
- Models named: TOPIQ and LIQE (via pyiqa), SigLIP 2, InsightFace weights, optionally MediaPipe blendshapes (eyes/smile). VLM tagging/captions/critique only on GPU profiles. A "Top Picks" filter ranks by a combined score. — [Facet README](https://github.com/ncoevoet/facet)
- Per profile: 24gb/16gb/12gb use TOPIQ (0.93 SRCC) plus SigLIP 2 NaFlex SO400M embeddings plus a Qwen3.5 tagger. 8gb uses CLIP+MLP (0.76 SRCC) and CLIP ViT-L-14. **legacy (CPU)** uses "CLIP+MLP on CPU, CLIP ViT-L-14, CLIP similarity tagging". The supplementary PyIQA models (TOPIQ IAA, TOPIQ NR-Face, LIQE) run "as part of the default scoring pipeline on every profile, including the CPU `legacy` profile (slower there)". "Default weights are optimized for TOPIQ (0.93 SRCC)". — [docs/SCORING.md](https://github.com/ncoevoet/facet/blob/master/docs/SCORING.md)
- The aggregate score is a weighted sum per category (normalized `_percent` weights), clamped to 0–10. Missing inputs have their weight redistributed. Top Picks weights: aggregate 30, aesthetic 28, composition 18, face quality 24. — [docs/SCORING.md](https://github.com/ncoevoet/facet/blob/master/docs/SCORING.md)

**Grouping and culling**
- Burst detection picks the best frame by sharpness, quality and blink. Similarity groups match regardless of date. Duplicates use pHash. Scenes are chronological blocks split at capture-time gaps. Brackets and panoramas/HDR are kept whole. No-face groups are compared on an auto-cropped subject strip. — [Facet README](https://github.com/ncoevoet/facet)
- `python facet.py --auto-cull [PATH]` is a dry run by default. `--apply` writes rejections, reviewed marks and `source='culling'` comparison pairs. `--copy-keepers DIR` copies survivors ("Originals are never moved or deleted"). `--cull-strictness N` sets the keeper budget (0–100, higher keeps fewer). Further flags: `--cull-min-keep N`, `--cull-group-by {all,burst,similar,scene}`, `--cull-min-score X`, `--cull-trim-brackets`, `--cull-reconsider-existing`, `--user NAME`. — [docs/COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md)
- Genre profiles (sports, wedding, concert, wildlife) bundle strictness, keeper budget, similarity threshold and face gates. There is an optional "Highlights" album. — [Facet README](https://github.com/ncoevoet/facet)

**Taste model and labels from existing favorites/ratings**
- "Culling decisions, star ratings, favorites, and rejections feed the weight optimizer (`--sync-label-comparisons`, `--mine-insights`)". The "My Taste" sort shows a confidence badge with held-out accuracy. — [Facet README](https://github.com/ncoevoet/facet)
- `--sync-label-comparisons` builds synthetic pairs (`source=rating`) from stars, favorites and rejections. Re-running it re-syncs, so withdrawn ratings disappear. `--train-ranker` trains the personal ranker and writes `learned_scores` only if it beats the aggregate (`--train-ranker-force` overrides). `--train-keeper` trains a keeper head from culling decisions. `--optimize-weights` fits weights and applies them only if a held-out test passes. — [docs/COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md)
- The weight fit is Bradley-Terry with 5-fold CV and photo-grouped folds. It is applied only if McNemar p < 0.05 and the gain is ≥ 2 percentage points. It needs ≥30 decisive comparisons per category in the CLI (50 in the viewer). Source weights: vote 1.0, rating 0.7, culling 0.5. The model type and features of the personal ranker are **not** documented. — [docs/SCORING.md](https://github.com/ncoevoet/facet/blob/master/docs/SCORING.md)
- XMP import: `--import-sidecars [PATH]` imports "ratings, labels, Keep/Reject, manual GPS and keywords" (with `--dry-run` it outputs a JSON plan). Export: `--export-sidecars` (`--embed-originals` writes into JPEG/HEIC/TIFF/PNG/DNG; `--score-to-stars` sets xmp:Rating from the score). — [docs/COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md)
- Immich sync is **one-way Facet → Immich**: `--immich-sync` pushes stars 1–5 and favorites, optionally rejects (-1) and a "top picks album". Matching uses `originalPath` plus `path_map`. The inbound webhook "never starts a scan" and only triggers pushes back to Immich. The docs say nothing about Facet reading Immich favorites as labels. **Requires Immich ≥ 3.0.** The recommended setup is an Immich external library on the same folder (`/mnt/photos:/usr/src/app/external:ro`). — [docs/IMMICH.md](https://github.com/ncoevoet/facet/blob/master/docs/IMMICH.md)

**Headless interfaces / export**
- CLI: `--export-csv [FILE]` (all scores), `--export-json [FILE]` (all stored metrics), `--export-manifest`, `--mine-insights [report.json]`. Watch mode is `--watch` (needs watchdog). `--resume`, `--retry-failed`, `--pass NAME` (quality, tags, faces, embeddings, saliency), `--dry-run-count N`. — [docs/COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md)
- HTTP API: `GET /api/photos` (filters including `date_from`/`date_to`), `GET /api/photos/count`, `GET /api/ranker/status`. Setters: `POST /api/photo/toggle_favorite`, `/set_rating`, `/toggle_rejected`. Batch: `POST /api/photos/batch_favorite|batch_reject|batch_rating|batch_review` with `photo_paths` (max 1000) **or** `filters`. Culling: `GET /api/culling-groups?group_by=all|burst|similar|lookalike|scene`, `POST /api/culling/auto` (dry_run=true by default), `POST /api/culling/plan`. Comparisons: `GET /api/comparison/next_pair`, `POST /api/comparison/submit`. Auth: `POST /api/auth/login` returns a token, plus an "edition" mode. — [docs/API.md](https://github.com/ncoevoet/facet/blob/master/docs/API.md)
- An MCP endpoint is on by default (revocable tokens). There is a WebDAV `/dav` inbox for phone uploads. — [Facet README](https://github.com/ncoevoet/facet)
- Storage is SQLite (`DB_PATH` defaults to `/app/data/photo_scores_pro.db`). `python database.py --backup` makes a WAL-safe snapshot. — [docs/INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md), [docs/COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md)

**Deployment / CPU / resources**
- Images: `ghcr.io/ncoevoet/facet:latest` (slim CPU, 3.34 GB unpacked), `:latest-cuda` (13.1 GB), `:latest-cuda-legacy`. All are linux/amd64 only. The CPU profile is selected via `docker-compose.legacy.yml` ("No graphics card | `legacy` | Everything works, just slower"). — [docs/INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md)
- Model downloads: `legacy` 4.69 GB, `8gb` 6.93 GB, `12gb`/`16gb` 14.55 GB, `24gb` 19.32 GB. Model caches live in named volumes. Python 3.12 (3.10+ works). — [docs/INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md)
- **The photo mount is read-write by default**: "Host folder mounted read-write at `/data/photos` (so XMP sidecars can be written)". Rootless Podman is mentioned (`chown "$USER":100999`, `podman unshare chown`, `--userns=keep-id`). — [docs/INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md)
- No speed figures (photos/s on CPU). The only statement is "A first scan of a large library takes a while, longer on a processor than on a graphics card." — [docs/INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md). Release 1.33.0 mentions a 126k-photo library (index build 51–77 s), which shows the scale it is used at. — [Releases](https://github.com/ncoevoet/facet/releases)

**License / maintenance**
- Facet's own code is MIT. Some default models are non-commercial (pyiqa TOPIQ/LIQE, InsightFace weights). `licensing.mode: commercial` switches to permissive replacements. — [Facet README](https://github.com/ncoevoet/facet)
- 443 stars, 43 forks, 3,619 commits, 6 open issues, 7 PRs (as captured Dec 2026). — [Facet README](https://github.com/ncoevoet/facet)
- Releases: v1.25.0 (27 Oct) … v1.30.0 (18 Nov), v1.31.0 (25 Nov), v1.32.0 (1 Dec), **v1.33.0 "Clair-obscur" (9 Dec 2026, Latest)**. The year is inferred from the commit page. Release notes name the contributors ch1y0q, veyxov, raysalem, dipta007, goettl79, wsolomon, knmgr, gregsport678. — [Releases](https://github.com/ncoevoet/facet/releases), [Commits](https://github.com/ncoevoet/facet/commits/master)
- Commits 6–9 Dec 2026 (e.g. merge of PR #581 from veyxov "trash-lifecycle"). Almost all merges are by ncoevoet. — [Commits](https://github.com/ncoevoet/facet/commits/master)
- Third-party coverage: a blog article from 11 Jun 2026 presents Facet as a "local AI photo analysis engine". — [BrightCoding](https://www.blog.brightcoding.dev/2026/06/11/facet-the-revolutionary-local-ai-photo-analysis-engine-developers-are-building)

### Inferences
- Importing NC favorites as labels is most robust via the **HTTP API** (`batch_favorite` or `batch_rating` with `photo_paths`), then `--sync-label-comparisons` and `--train-ranker`. The XMP route (`--import-sidecars`) would need `.xmp` files next to the originals, i.e. writes into the NC data directory. That breaks the read-only mount and would surface in NC as extra files.
- On CPU, the aesthetic backbone is the weaker CLIP+MLP (0.76 SRCC), while TOPIQ/LIQE also run via pyiqa on CPU, just "slower". In practice that is probably acceptable for 6–12k photos per year (a batch job). The real cost is the one-time scan of earlier years, which are needed to train on old favorites.
- A read-only mount (`:ro`) should be enough for scoring, grouping, auto-cull (DB only) and API reads. Sidecar export, `--copy-keepers` into the photo folder, and `POST /api/cull/apply` (move/trash) would fail or must not be used. This is not tested or documented.
- The very fast release pace (about weekly, with notes like "retrain after upgrade") argues for pinning the image version and updating once a year before the batch run.
- Bus factor: 9 contributors appear, but ncoevoet does almost all merges, so maintenance depends on one person.

### Gaps
- No published CPU throughput (photos/min) for the legacy profile. Needs a test run (`--dry-run --dry-run-count N`).
- It is unclear whether `batch_favorite` sets or toggles (the name suggests a toggle, like `toggle_favorite`). The request body is not documented.
- The personal ranker's model type and features, and the minimum amount of labels, are undocumented. How well about 200–500 favorites per year plus non-favorites work as "rating" pairs is unknown.
- The exact number of contributors could not be read (contributors graph not loaded).

## Immich: ML microservice, duplicate detection, external libraries, API, resources, release status

### Takeaway
Immich (stable since 2.0.0 on 1 Oct 2025, latest stable line 3.4.x as of Nov 2026, 4.0.0 RCs in Dec 2026) delivers CLIP/SigLIP embeddings, InsightFace faces, OCR and CLIP-based near-duplicate detection. It can index the Nextcloud data folder read-only as an external library. It has **no** aesthetic or quality features. Embeddings are not exposed through the REST API (only via Postgres/VectorChord). The ML container has a simple, separately usable HTTP interface (`/predict`).

### Cited Findings
**Release status**
- v2.0.0 was the first stable release on 1 Oct 2025, with semantic versioning from then on. — [Immich blog v2.0.0](https://immich.app/blog/v2.0.0-release). October 2025: v2.1.0, v2.2.0 (OCR, duplicate-management improvements). — [October 2025 recap](https://immich.app/blog/2025-october-recap)
- v2.7.0 (7 Apr 2026): server-side "resolve duplicates" (PR #25316). The server suggests the keeper "based on image size and EXIF data" and syncs albums, favorite, rating, description, visibility, location and tags. — [Immich blog v2.7.0](https://immich.app/blog/v2.7.0-release), [Linuxiac](https://linuxiac.com/immich-2-7-brings-better-duplicate-handling/)
- v3.0.0 (1 Jul 2026): Workflows (preview, triggers/filters/actions, webhook action), non-destructive editing on mobile, many breaking API changes (zod validation, PUT deprecated in favor of PATCH, asset faces removed from AssetResponseDto, pgvecto.rs dropped, durations in ms). — [Immich blog v3.0.0](https://immich.app/blog/v3.0.0-release)
- Current state: v3.4.0 (10 Nov), v3.4.1 (11 Nov), **v3.4.2 (18 Nov, "Latest")**, v4.0.0-rc.0 (4 Dec), v4.0.0-rc.1 (7 Dec). The year is not shown on the page and is inferred as 2026. In 4.0.0-rc.0 the default for new instances is `ViT-B-16-SigLIP2__webli` plus "memory-efficient vector indexing", with further breaking API changes. — [GitHub Releases](https://github.com/immich-app/immich/releases)

**ML service (standalone use possible)**
- Endpoints: `GET /`, `GET /ping`, `POST /predict` (multipart: form field `entries` = JSON with tasks, `image` file or `text`). Tasks: `clip` (textual/visual), `facial_recognition` (detection/recognition), `ocr` (detection/recognition). The response is JSON plus `imageHeight`/`imageWidth`. — [machine-learning/immich_ml/main.py](https://github.com/immich-app/immich/blob/main/machine-learning/immich_ml/main.py)
- Face models: InsightFace antelopev2, buffalo_l, buffalo_m, buffalo_s. Permission to use the InsightFace models "doesn't extend to redistribution or commercial use by third parties". Install with `uv sync --extra cpu|cuda|rocm|openvino`. — [machine-learning/README.md](https://github.com/immich-app/immich/blob/main/machine-learning/README.md)
- Hardware acceleration: CUDA, ROCm, OpenVINO, ARM NN, RKNN. CPU is the default. Environment variables include `MACHINE_LEARNING_WORKERS` and `MACHINE_LEARNING_MODEL_TTL`. — [Immich docs: ML hardware acceleration](https://docs.immich.app/features/ml-hardware-acceleration)
- v3.0: "Allows subpaths in the machine learning URL" (remote ML). — [Immich blog v3.0.0](https://immich.app/blog/v3.0.0-release). Since v3 the ML container needs x86-64-v2. v2.7.5 is the last version supporting x86-64-v1. — [Immich requirements](https://docs.immich.app/install/requirements)
- Community: "Immich Machine Learning Load Balancer" distributes ML requests across several machines. — [awesome-immich](https://github.com/tlwhittaker/awesome-immich)

**Duplicate detection**
- "The duplicate detection feature relies on machine learning and is enabled by default." Keeper preselection: larger file size and more EXIF fields ("count of EXIF data"). Metadata is synced only if exactly one asset is kept (albums, favorite, highest rating, combined descriptions, tags; most restrictive visibility). Kept duplicates can optionally be stacked. — [Immich docs: Duplicates Utility](https://docs.immich.app/features/duplicates-utility)
- Basis is CLIP embeddings with a configurable "maximum detection distance". A user report: at 0.05 there were "too many that were just similar". — [Answer Overflow / Immich help](https://www.answeroverflow.com/m/1468955248805544120). The default value could not be verified. An early commit names 0.02, and the current default is unclear (see Gaps).

**External libraries (Nextcloud folder read-only)**
- `:ro` "will disallow the images from being deleted in the web UI, or adding metadata to the library". Nightly scan. Automatic watching is experimental. Metadata (albums, descriptions …) is "only stored inside Immich". Moving a file inside the library means the asset is treated as new and its metadata is lost. Each library has exactly one owner. Exclusion patterns are globs. — [Immich docs: External Libraries](https://docs.immich.app/features/libraries)
- XMP: Immich reads `xmp:Rating`, description, date, GPS and tags (digiKam:TagsList > lr:HierarchicalSubject > IPTC:Keywords). It writes description, rating, date, location and tags to sidecars. For external libraries it writes the `.xmp` next to the media, **only with write access**. On read-only mounts "metadata edits will silently fail". — [Immich docs: XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)

**API (search, duplicates, faces, updates)**, per archived docs v1.140.1 (2025). Field names may have changed in 3.x/4.x.
- Metadata search: `takenAfter`/`takenBefore`, `isFavorite`, `rating` (-1…5), `originalPath`, `libraryId`, `personIds`, `albumIds`, `tagIds`, `size` (1–1000), `page`, `withExif`, `withPeople`. — [searchAssets (v1.140.1)](https://v1.140.1.archive.immich.app/docs/api/search-assets)
- Smart search (CLIP): `query` plus the same filters (including takenAfter/takenBefore, isFavorite, rating). The response has **no** distance/score and **no** embedding. — [searchSmart (v1.140.1)](https://v1.140.1.archive.immich.app/docs/api/search-smart)
- Duplicates: `getAssetDuplicates` returns groups `{duplicateId, assets[]}` (assets include checksum SHA-1, originalPath, isFavorite …), permission `duplicate.read`. — [getAssetDuplicates (v1.140.1)](https://v1.140.1.archive.immich.app/docs/api/get-asset-duplicates)
- Faces: `getFaces?id=<assetId>` returns bounding box, image size, person (id, name, birthDate …), sourceType (machine-learning/exif/manual). — [getFaces (v1.140.1)](https://v1.140.1.archive.immich.app/docs/api/get-faces)
- Bulk update: `updateAssets` with `ids[]`, `isFavorite`, `rating` (-1…5), `visibility`, `description`, `dateTimeOriginal`, `duplicateId` …, response 204. — [updateAssets (v1.140.1)](https://v1.140.1.archive.immich.app/docs/api/update-assets)
- Embeddings in the DB: the `smart_search` table with a vector column `embedding` (join via assetId). Search uses the cosine operator `<=>`. — [DeepWiki DB schema (third-party, auto-generated)](https://deepwiki.com/immich-app/immich/7.3-database-schema), [VectorChord Image Search](https://docs.vectorchord.ai/use-case/image-search.html)

**Quality/aesthetics**
- The v3.0.0 release notes mention no quality/aesthetic scoring ("image quality" only means share size). — [Immich blog v3.0.0](https://immich.app/blog/v3.0.0-release). Release notes v3.3.6–4.0.0-rc.1: "No aesthetic or quality scoring appears." — [GitHub Releases](https://github.com/immich-app/immich/releases)
- awesome-immich has no entries for quality/aesthetic scoring or culling. Related tools: Immich MediaKit (similarity/duplicates), Immich Auto Stack (stacks by filename and capture time), Immich Power Tools, Immich Book (photo book PDF). — [awesome-immich](https://github.com/tlwhittaker/awesome-immich)

**Resources**
- Minimum 6 GB RAM (8 GB recommended), 2 cores (4 recommended). 4 GB is possible without ML. Postgres ≥ 2 GB RAM, DB on local SSD. Thumbnails and transcodes add about 10–20% storage. — [Immich requirements](https://docs.immich.app/install/requirements)
- CPU benchmark (Immich 3.3.1, Intel i7-8559U 4C/8T, 16 GB, CPU image): CLIP `ViT-B-32__openai` processed 51,126 previews in 57 min 39 s (14.8 items/s). Faces `buffalo_l` ran at 5.2 photos/s on a 3,000-photo sample, extrapolated to about 2 h 6 min for 39.5k photos. Cold start 11.7 s. — [mustafa.net, 10 Oct 2026](https://mustafa.net/2026/10/10/immich-without-gpu-intel-nuc/)

### Inferences
- For a custom selection script, the Immich ML container on its own is attractive as a "model server": CLIP/SigLIP embeddings and InsightFace over HTTP, with no Immich server or DB needed. The `entries` JSON schema is not formally documented (only in code), so the interface is internal and may change between versions.
- `/predict` shows no authentication dependency in `main.py`, so it should only be reachable inside the pod. This is inferred from the code; no explicit documentation was found.
- Embeddings for clustering/diversity have to be read directly from Postgres (read-only SQL). The schema is internal and changed with 3.0 (pgvecto.rs removed) and 4.0 (new vector indexing).

### Gaps
- Default value of the duplicate "max detection distance" in 3.x/4.x (Immich preview docs host not reachable in this session: docs.pr-30460.preview.immich.app would need to be allowed in the network settings).
- Exact REST paths and DTOs in 3.4/4.0 (only v1.140.1 archived docs were read; 3.0 changed PUT→PATCH and removed fields).
- An official, documented `entries` schema for `/predict`.

## Immich as a complete solution (scope addition): requirement check, coexistence with Nextcloud, extension points, verdict

### Takeaway
Out of the box, Immich covers indexing, date filters, CLIP search, faces, near-duplicate detection (keeper heuristic by file size/EXIF), and favorites/ratings/albums with an API. It does **not** cover quality/aesthetic scoring, best-shot-by-quality, learning from favorites, a ranked 200–500 selection with event coverage, or photo-book export. Those need Facet or a custom script on top of Immich.

### Cited Findings
**1. Requirement check**
- (a) Restrict to a date range: **yes**. `takenAfter`/`takenBefore` in metadata and smart search. — [searchAssets](https://v1.140.1.archive.immich.app/docs/api/search-assets), [searchSmart](https://v1.140.1.archive.immich.app/docs/api/search-smart)
- (b) Technical/aesthetic score or "best shot": **no**. Not in the release notes for 3.0 through 4.0-rc, and no community tool in awesome-immich. — [v3.0.0](https://immich.app/blog/v3.0.0-release), [Releases](https://github.com/immich-app/immich/releases), [awesome-immich](https://github.com/tlwhittaker/awesome-immich)
- (c) Near-duplicates/bursts: **partly**. CLIP-based duplicate groups. The keeper suggestion (since 2.7.0, 7 Apr 2026) is based only on file size and number of EXIF fields, not sharpness or eyes. There is no dedicated burst grouping (community "Immich Auto Stack" stacks by filename and time). — [Duplicates Utility](https://docs.immich.app/features/duplicates-utility), [v2.7.0](https://immich.app/blog/v2.7.0-release), [awesome-immich](https://github.com/tlwhittaker/awesome-immich)
- (d) Learning from favorites/personal taste: **no**. No such feature in any of the release notes read. — [v3.0.0](https://immich.app/blog/v3.0.0-release), [Releases](https://github.com/immich-app/immich/releases)
- (e) Ranked selection of 200–500 with diversity: **no**. Smart search returns no scores. — [searchSmart](https://v1.140.1.archive.immich.app/docs/api/search-smart)
- (f) Marking via album/favorite/rating: **yes**, through UI and API (`updateAssets` with `isFavorite` and `rating` -1…5; ratings below 1 except -1 changed in 3.0). — [updateAssets](https://v1.140.1.archive.immich.app/docs/api/update-assets), [v3.0.0](https://immich.app/blog/v3.0.0-release)
- (g) Photo-book export: **no** built-in. Community "Immich Book" (React, PDF via @react-pdf/renderer, justified layout, A4/Letter/A3, AGPL-3.0, 35 stars, 64 commits) builds books from Immich albums. — [immich-book](https://github.com/ch1bo/immich-book)
- (h) Memories/highlights: **no curation**. `OnThisDay` memories take the assets of a calendar day per year (`getByDayOfYear`) and are generated in a 7-day window. `Birthday` memories take at most 5 assets/year and at most 25 in total (random selection when there are more than 25 years). The service file shows no quality filter. — [memory.service.ts](https://github.com/immich-app/immich/blob/main/server/src/services/memory.service.ts), [PixelUnion, 17 May 2026](https://pixelunion.eu/blog/2026/05/immich-memories/)

**2. Immich next to Nextcloud**
- External library `:ro`: no deletion and no metadata write. Sidecar writes "silently fail". Albums, favorites etc. live only in the Immich DB. — [External Libraries](https://docs.immich.app/features/libraries), [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)
- Favorites are not part of XMP write-back (only description, rating, date, location, tags). So they are **DB-only**. — [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)
- Importing NC favorites: via the API (`updateAssets` ids + `isFavorite`). Assets can be found with `originalPath` in metadata search. Alternatively `xmp:Rating` is read from sidecars (DISCOVER/SYNC jobs), but only if `.xmp` files sit next to the files. — [updateAssets](https://v1.140.1.archive.immich.app/docs/api/update-assets), [searchAssets](https://v1.140.1.archive.immich.app/docs/api/search-assets), [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)
- Syncing back to Nextcloud: nothing built-in. Nextcloud favorites can be read via WebDAV `REPORT` with `oc:filter-files`/`<oc:favorite>1</oc:favorite>` and set via `PROPPATCH oc:favorite=1`. — [Nextcloud WebDAV basics](https://docs.nextcloud.com/server/latest/developer_manual/client_apis/WebDAV/basic.html)
- ML resources on CPU for about 50k: about 1 h CLIP plus about 2–3 h faces on a 2018 4-core (i7-8559U). — [mustafa.net](https://mustafa.net/2026/10/10/immich-without-gpu-intel-nuc/)

**3. Extension points**
- API: search (metadata/smart), duplicates, faces, update, see the previous section. Embeddings are **not** available via API, only from the `smart_search.embedding` table. Immich accepts VectorChord `>= 0.3, < 0.6` and refuses to start on incompatible versions (as summarized from Immich docs in search results). — [DeepWiki DB schema](https://deepwiki.com/immich-app/immich/7.3-database-schema), [TrueCharts VectorChord migration](https://truecharts.org/charts/stable/immich/migrate-to-vectorchord/)
- Workflows (preview since 3.0.0): triggers/filters/actions, edited visually or as JSON, webhook action. 3.4.0 adds the "Asset OCR Extraction" trigger. — [v3.0.0](https://immich.app/blog/v3.0.0-release), [Releases](https://github.com/immich-app/immich/releases)
- Plugin system: WebAssembly via Extism, `@immich/plugin-sdk`, plugins provide workflow methods (manifest + module). Only third-party/auto-generated sources, not verified in official docs. — [DeepWiki](https://deepwiki.com/immich-app/immich/3.7-workflow-and-plugin-system), [Greptile](https://www.greptile.com/grepository/immich-app/immich/docs/developer-contracts-and-extension-ecosystem), [TechBloat](https://www.techbloat.com/immich-workflows-vs-scripts-what-you-can-retire-after-v3.html)
- Community quality layer: Facet with `--immich-sync` (ratings/favorites/top-picks album, requires Immich ≥ 3.0). — [Facet docs/IMMICH.md](https://github.com/ncoevoet/facet/blob/master/docs/IMMICH.md)

### Inferences
- **Verdict:** Immich alone does not solve the core task ("pick the 200–500 best/most representative from 10k, learned from past favorites"). It is a good **index and data base** (embeddings, faces, duplicates, date filters, album/favorite writing). Still to build or add: a quality score (e.g. Facet or a custom IQA/aesthetic model), a taste model from favorites, a budgeted selection with scene/event coverage, and writing the results back to Nextcloud.
- Immich's mobile backup competes with the Nextcloud auto-upload. With coexistence (external library), the Immich mobile backup would have to stay off, or photos land in two storage locations.

### Gaps
- Whether the 3.x UI offers a date-range filter in the search dialog (the API is documented; the UI was not checked).
- Repository filters for memories (e.g. archive/hidden exclusion) are not visible in the service file.

## Migration vs. coexistence (Nextcloud Memories → Immich) (second scope addition)

### Takeaway
Coexistence (A: Immich as a read-only external library on the NC data folder) keeps Nextcloud as the source of truth and loses nothing, but leaves favorites/albums split across two DBs and brings known permission and rescan friction. Full migration (B) gives a single system, but NC-specific state (albums, shares, Recognize faces, NC favorites) has **no** generic migration path and has to be carried over with scripts or redone by hand. For the photo-book script, Immich is the richer **data base** (embeddings, duplicates, faces via API/DB). Nextcloud remains the simpler place for the "favorite = final pick" workflow.

### Cited Findings
**(1) The two models**
- (A) The Glimpse pattern: "Mount each user's Nextcloud files into the Immich server container, read-only". Immich indexes under a service account, and Nextcloud checks permissions per hit. — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search). A user on the NC forum (13 Aug 2026) runs Immich with Nextcloud as storage (WebDAV mount in the Immich container): "It feels like the best of both worlds". The gap he names is no bidirectional album sync. — [NC forum "Should I migrate to Immich?"](https://help.nextcloud.com/t/should-i-migrate-to-immich/247973)
- (A) Under `:ro`, Immich metadata stays DB-only, moves mean a new asset with metadata lost, there is a nightly scan, and each library has one owner. — [External Libraries](https://docs.immich.app/features/libraries)
- (B) Against running in parallel: "using two different applications in parallel is always a pain", because tags and faces stay locked in each system (wwe, 14 Aug 2026). Consensus in the thread: test on a subset first. — [NC forum](https://help.nextcloud.com/t/should-i-migrate-to-immich/247973)
- (B) With full migration Immich has write access, so ratings, descriptions and tags can be written to XMP sidecars (the sidecar write job). — [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)

**(2) What can be migrated, and how**
- Files and EXIF are portable. "there isn't a generic way to migrate the Memories/Nextcloud-specific state" (users, shares, albums, face assignments) (bb77, 13 Aug 2026). — [NC forum](https://help.nextcloud.com/t/should-i-migrate-to-immich/247973)
- No ready-made Nextcloud→Immich favorites/albums migrator was found. A template is `ppim-migrator` (PhotoPrism→Immich albums and favorites, matching by filename plus path). — [ppim-migrator](https://github.com/v411e/ppim-migrator). A folder→album gist exists for Immich (with a reported bug creating empty single-file albums). — [Gist REDVM](https://gist.github.com/REDVM/d8b3830b2802db881f5b59033cf35702)
- immich-go: `upload from-folder` with `--folder-as-album=FOLDER|PATH`, `--folder-as-tags`, sidecars are uploaded by default (`--ignore-sidecar-files`). Favorites only via `--from-favorite` for Immich→Immich. — [immich-go manpage (Debian)](https://dyn.manpages.debian.org/unstable/immich-go/immich-go-upload-from-folder.1.en.html), [immich-go](https://github.com/simulot/immich-go)
- Favorites route: NC WebDAV `REPORT` (favorites) → path mapping → Immich `updateAssets{ids,isFavorite:true}`. Immich assets carry `checksum` (SHA-1, base64) and `originalPath` for matching. — [Nextcloud WebDAV](https://docs.nextcloud.com/server/latest/developer_manual/client_apis/WebDAV/basic.html), [getAssetDuplicates asset fields](https://v1.140.1.archive.immich.app/docs/api/get-asset-duplicates), [updateAssets](https://v1.140.1.archive.immich.app/docs/api/update-assets)
- XMP helps only for rating/description/date/GPS/tags (Immich reads `xmp:Rating`, `digiKam:TagsList`, `lr:HierarchicalSubject`, `IPTC:Keywords`). Favorites are not mapped. — [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)

**(3) Write-back to files**
- Immich writes description, rating, date, location and tags (`digiKam:TagsList`), merged into existing sidecars, queued automatically after edits. For external libraries this works only with write access, and on `:ro` it fails silently. Favorites and albums are not written. — [XMP Sidecars](https://docs.immich.app/features/xmp-sidecars)

**(4) Pain points reported with Immich on Nextcloud data**
- Permissions: Immich runs as a different user than Nextcloud. A shared group on the NC data directory fixed it (Cloudron forum). On TrueNAS, recursive ACL permissions were missing. — [Cloudron forum](https://forum.cloudron.io/topic/13587/mount-nextcloud-data-as-immich-external-library/1), [TrueNAS forum](https://forums.truenas.com/t/immich-permissions-to-access-external-library/46073)
- A rescan bug report: the library is crawled, then immediately marked empty. — [Immich issue #25938](https://github.com/immich-app/immich/issues/25938)
- Moves/renames in NC look like delete plus new to Immich, so Immich metadata is lost. — [External Libraries](https://docs.immich.app/features/libraries). Glimpse: "Moves are carried over only when they happen through Nextcloud"; at most 128 exclusion patterns per library. — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search)
- v3.4.0 stops following symlinks; 4.0-rc scans libraries with "walkrs". — [GitHub Releases](https://github.com/immich-app/immich/releases)

**(5) Which base is better for the selection script**
- Immich provides precomputed data: CLIP embeddings (DB `smart_search`), duplicate groups (`getAssetDuplicates`), faces with person and bbox (`getFaces`), date and favorite filters (`searchAssets`/`searchSmart`), and writes via `updateAssets` (favorites/rating). Embeddings are **not** in the REST API. — sources as above ([searchAssets](https://v1.140.1.archive.immich.app/docs/api/search-assets), [getAssetDuplicates](https://v1.140.1.archive.immich.app/docs/api/get-asset-duplicates), [getFaces](https://v1.140.1.archive.immich.app/docs/api/get-faces), [updateAssets](https://v1.140.1.archive.immich.app/docs/api/update-assets), [DeepWiki schema](https://deepwiki.com/immich-app/immich/7.3-database-schema))
- REST paths (from knowledge of the OpenAPI spec, **not verified in this session**): `POST /api/search/metadata`, `POST /api/search/smart`, `GET /api/duplicates`, `GET /api/faces?id=`, `GET /api/people`, `PUT|PATCH /api/assets` (bulk), `POST /api/albums`, `PUT /api/albums/{id}/assets`. 3.0 deprecates PUT in favor of PATCH. — context: [v3.0.0](https://immich.app/blog/v3.0.0-release)

### Inferences
- For the stated requirement (NC favorites = training labels and final pick), **A (coexistence) plus a custom/Facet layer** fits better than B. Nextcloud stays the single truth for favorites, and Immich only supplies embeddings, duplicates and faces. B makes sense only if the user wants to move the whole photo UI (Memories) to Immich anyway. Then favorites move to Immich and the label source becomes Immich `isFavorite`.
- Recognize face clusters/names live in the NC DB and are not portable to Immich. Immich re-detects faces, so naming has to be redone, with effort proportional to the number of people.
- Whether Recognize writes tags/faces to XMP was not checked here. Probably not, which means tags would not migrate via XMP either.
- Nextcloud as a base: Recognize provides tags and faces, but (as far as known) no queryable image embeddings. For similarity/diversity in the script, embeddings would have to be computed separately (e.g. via the Immich ML container `/predict` or Facet's SigLIP/CLIP embeddings).

### Gaps
- No first-hand report of a completed Memories→Immich migration (the NC forum thread has none). — [NC forum](https://help.nextcloud.com/t/should-i-migrate-to-immich/247973)
- No Recognize→Immich face-name transfer tool found.
- The date of the Cloudron thread was not determined.
- Current (3.4/4.0) REST paths and DTO names not verified (only v1.140.1 archive).

## Glimpse Nextcloud app (github.com/Infraviored/nextcloud-immich-search): coupling of Immich and Nextcloud, maturity

### Takeaway
Glimpse is a Nextcloud app (App Store, NC 30–35, AGPL-3.0-or-later) that uses Immich as a search and ML backend. Immich indexes each user's NC files read-only as a separate external library under one service account. Glimpse provides the gallery UI and has Nextcloud check permissions per hit. Development is very active (Oct–Dec 2026), but it has one developer and almost no community (1 star). It shows a workable Immich↔NC coupling pattern but provides no scoring or selection.

### Cited Findings
- Search is "ranked by Immich's CLIP model". It also has video search (ffmpeg stills), people, timeline, map, folders, duplicates ("Groups of identical or nearly identical pictures"), a private area ("not encryption"), optional sensitive-picture recognition, and an Android app. — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search)
- Coupling: "Immich indexes them read-only under one service account". "Mount each user's Nextcloud files into the Immich server container, read-only". Path template e.g. `/mnt/nextcloud/{user}/`, one library per user. Permission check: the searcher must be able to open the file in NC (own file or share), "Nextcloud still decides". — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search)
- Requirements: NC 30–35, PHP ≥ 8.1, ffmpeg. "Tested with Immich 3.2". Limits: moves are carried over only when done through NC, at most 128 exclusion patterns, merging people cannot be undone. — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search)
- 1 star, 0 forks, 191 commits. All commits shown are by Infraviored, from 15 Oct to 9 Dec 2026 (e.g. 21 Nov 2026 "fix: allow the local Immich address on Nextcloud 35.0.3"; 19 Nov 2026 signed releases to the App Store). — [Glimpse commits](https://github.com/Infraviored/nextcloud-immich-search/commits/main)
- App Store: version 4.13.3, NC 30–35, author Florian Schneider, rating "Neutral", "Last updated 2 weeks, 6 days ago". — [Nextcloud App Store: Glimpse](https://apps.nextcloud.com/apps/glimpse)

### Inferences
- For the photo-book use case Glimpse is optional. It would only provide UI access to Immich search and duplicates inside Nextcloud. Its useful part is the proven mount and path-mapping pattern (per user, read-only, service account), which a custom pipeline can copy.
- The README does not mention any favorites/rating sync between Immich and NC, so Glimpse would not solve the write-back.
- Maturity risk: single developer, partly AI-assisted (commit "Remove the agent's walkthrough notes"), very young community.

### Gaps
- Release date of 4.13.3 and download counts were not visible.

## PhotoPrism: quality score, labels, duplicates/stacks, API, license, maintenance

### Takeaway
PhotoPrism is actively maintained (builds Mar–Oct 2026 plus a dev preview in Dec 2026, 40.5k stars, AGPL plus membership perks). Its "quality score" is **not** an image-quality or aesthetic score but a metadata heuristic for the review queue. It detects only identical duplicates and groups stacks by origin (name/time/ID), not by visual similarity. As a scoring component for photo-book selection it is hardly useful.

### Cited Findings
- Quality score factors: "Known date and/or GPS coordinates", "At least 2 MP resolution if taken after 2012", "Photo not classified as info or screenshot", "Photo is favorite, was edited or approved". Score < 3 means the photo is hidden in search until approved. — [PhotoPrism docs: Review](https://docs.photoprism.app/user-guide/organize/review/)
- Release history 2025–2026: 30 Nov 2025 (Batch Edit, new CNN face engine, Ollama/OpenAI for captions/labels); 5 Mar 2026; 23 May 2026 (ONNX face detection, read-only MCP); 1 Jun 2026; 28 Jul 2026 (face regions/GPS from XMP); 19 Sep 2026 (new face models); 7 Oct 2026 (classification/NSFW on ONNX); 29 Oct 2026 (experimental PostgreSQL, MCP tools); dev preview build 261211. — [PhotoPrism release notes](https://docs.photoprism.app/release-notes/)
- Duplicates are skipped on import, and a UI for browsing them is "planned". Stacks are "groups of files that have the same origin but may differ in quality, format, size, or color". `PHOTOPRISM_READONLY` disables write access to originals, and sidecars go to the storage folder by default. — [PhotoPrism config options](https://www.photoprism.app/kb/config-options/), [Duplicates docs](https://docs.photoprism.app/user-guide/library/duplicates), [Stacks docs](https://docs.photoprism.app/user-guide/organize/stacks), [Discussion #3126](https://github.com/photoprism/photoprism/discussions/3126)
- License: AGPL badge, commercial license available, "Our members enjoy additional features". 40.5k stars, 16,199 commits. — [GitHub photoprism](https://github.com/photoprism/photoprism)

### Inferences
- PhotoPrism would be a third full gallery next to Memories. The only reusable pieces are labels/captions (also LLM-based) and faces. That offers no advantage over Recognize or Immich for the use case.

### Gaps
- REST API details (endpoints for labels/faces/favorites) were not examined. The exact split of Plus/Pro features was not checked.

## LibrePhotos: maintenance 2025–2026, ML, Nextcloud integration

### Takeaway
After a quieter period, LibrePhotos has been very active in 2026 (monorepo in 2026w25, 1.2.0 in Sep 2026, up to 1.8.0 on 8 Dec 2026, MIT). It moved ML to ONNX (InsightFace, OpenCLIP/MobileCLIP, a small VLM for captions, OCR) and offers duplicate detection, memories and a yearly "Rewind". It has **no** aesthetic score. Its Nextcloud integration **copies** files from NC to local disk via app password, which doubles storage. Low reuse value as a backend for this setup.

### Cited Findings
- ML: InsightFace (faces), hdbscan plus MLP (classification), LFM2.5-VL-450M-ONNX (captions), OpenCLIP ViT-B/32 (tags/semantic search/similar photos, exact numpy index), PP-OCRv6. Duplicate detection is mentioned. MIT. 8.2k stars, 8,367 commits. Maintainer "Niaz" (sponsor note). REST API with Swagger/ReDoc. — [GitHub LibrePhotos](https://github.com/LibrePhotos/librephotos)
- 1.2.0 (Sep 2026): ML entirely on ONNX Runtime with PyTorch removed, default tagging MobileCLIP-S2, Windows build without Docker, memories page, security fixes. — [newreleases.io 1.2.0](https://newreleases.io/project/github/LibrePhotos/librephotos/release/1.2.0). (Conflicts with the README, which names OpenCLIP ViT-B/32. Either the README or the default may differ by version.)
- Blog: 1.4.0 (17 Oct 2026) writes edits into files; 1.5.0 (28 Oct) GPU support and Nextcloud download retries; 1.6.0 (9 Nov) "your year in photos"/Rewind (20 Dec–6 Jan); 1.7.0 (29 Nov) semantic search on by default and XMP sidecar write-back of ratings/captions/keywords in the desktop viewer; 1.8.0 (8 Dec 2026). — [LibrePhotos blog](https://docs.librephotos.com/blog)
- Nextcloud: enabled by the admin, with server, user and app password per user. Contents "are copied to local disk and then indexed", including images, videos, RAW files and XMP, so the disk needs space for the whole folder. — [LibrePhotos docs: First steps](https://docs.librephotos.com/docs/user-guide/first-steps)

### Inferences
- The copy model contradicts the goal of a read-only sidecar without duplicate storage. A direct folder mount (scan directory = NC data) would be possible but makes LibrePhotos a third full gallery.
- How "Rewind" picks photos is unknown. If it is quality-based, it might be interesting as a reference, but it was not verified.

### Gaps
- Selection logic for "Rewind"/year in photos. Whether near-duplicate detection is embedding-based.

## Other OSS culling/selection tools (2025–2026) and "best shot" features of other galleries

### Takeaway
Apart from Facet, there is only a handful of mostly very young one-person projects (0–4 stars). Technically the most interesting is **selects** (bihanikeshav/selects, leeinn fork): SigLIP 2, HyperIQA, burst best pick, and taste learning from keep/reject. **photo-sorter** is a compact template (CLIP ViT-L/14 plus LAION aesthetic predictor plus cosine clusters, CSV report). Selecta, culld and phaicull are either cloud-LLM-oriented or immature. Ente (E2EE, ML only on the client), PhotoStructure (proprietary) and Damselfly (dormant) are not usable as a server-side backend.

### Cited Findings
- **selects** (leeinn/selects, fork of bihanikeshav/selects): "Local, private AI photo culling for travel photographers". Models: SigLIP 2 SO400M, HyperIQA (KonIQ-10k), RAM++ (ONNX), ArcFace/InsightFace buffalo_l, faster-whisper. HDBSCAN clusters, bursts/near-duplicates reduced to one best pick ("moment" stage), GPS/time stories, blur/exposure/eyes-open/head-pose scoring, aesthetic percentile gate (75 per scope / 50 library-wide), "taste-learning model … from your keep/reject history". FastAPI plus React UI, CLI (`selects index|serve|doctor|creative`), XMP stars, SQLite at `<folder>/.selects/index.db`. MIT. Linux is CPU-only unless onnxruntime-gpu is installed. SigLIP 2 weights are about 2.3 GB. — [leeinn/selects](https://github.com/leeinn/selects)
- selects activity: commits 4 Sep–7 Oct 2026. Upstream v0.1.15 (15 Sep 2026, PyPI) is by bihanikeshav, and the fork owner added one commit on 7 Oct 2026. — [selects commits](https://github.com/leeinn/selects/commits/main)
- **Selecta** (LeoFrizzy28/selecta-photo): local metrics (sharpness, motion blur, clipping, near-duplicates), scenes by time/similarity with a recommendation per scene, optional vision LLM (Anthropic/OpenAI/Gemini via own key, or Ollama locally). Output is a `Selecta_selection` folder (copy/hardlink), `Selecta_favorites.txt/.csv`, optional XMP. Web UI plus CLI plus Docker, MIT, v1.0.0, 4 stars, 27 commits. — [selecta-photo](https://github.com/LeoFrizzy28/selecta-photo)
- **photo-sorter** (rickkeller): CLIP ViT-L/14 plus LAION aesthetic predictor (1–10), duplicate clusters at cosine ≥ 0.92 via Union-Find, optional Ollama llava:13b (final = 0.6 × aesthetic + 0.4 × composition). CLI only, `report.csv` (rank, aesthetic_score, cluster_id, selected), copies with rank prefix. CPU PyTorch by default, about 1.7 GB models. MIT, 1 star, 8 commits. — [photo-sorter](https://github.com/rickkeller/photo-sorter)
- **culld** (codykhadev): MediaPipe Face Mesh (EAR eyes), Laplacian blur, imagehash bursts. FastAPI/React, decisions are "local UI state only and reset on refresh". 0 stars, 21 commits, no license shown. — [culld](https://github.com/codykhadev/culld)
- **phaicull** (omelkes): OpenCV technical checks, CLIP (ONNX) for coarse labels, faces/eyes/smile (ONNX), pHash near-duplicates, "Deterministic heuristic keeper selection" (learned pairwise ranking planned). CLI `phaicull scan`, GUIs planned, MIT, 0 stars, 72 commits. — [phaicull](https://github.com/omelkes/phaicull)
- **Ente**: ML runs only on the device (mobile/desktop), not on photos.ente.com, and indexes sync E2E-encrypted. Third-party source: MobileCLIP plus MobileFaceNet on ONNX Runtime. The self-hosted server "Museum" only stores encrypted data. — [Ente help: Machine learning](https://help.ente.io/photos/features/machine-learning), [Contabo comparison](https://contabo.com/blog/immich-vs-photoprism-vs-ente/). September 2026 report: ML now on the GPU (not verified). — [AlternativeTo, Sep 2026](https://alternativeto.net/news/2026/9/ente-photos-introduces-encrypted-library-sharing-and-faster-on-device-machine-learning/)
- **PhotoStructure**: proprietary (EULA, "PhotoStructure, Inc. retains … all intellectual property rights"), free "lite" plus paid "plus" (listed at about $5/month). No releases in 2025. v2026.8 (26 Aug 2026), v2026.9 (Sep 2026), v2026.10.0 (23 Oct 2026, per Softpedia, a third-party source). — [PhotoStructure EULA](https://photostructure.com/legal/eula/), [Pricing](https://photostructure.com/about/pricing/), [AlternativeTo](https://alternativeto.net/software/photostructure/about), [2025 release notes](https://photostructure.com/about/2025-release-notes/), [v2026.9](https://photostructure.com/about/v2026.9/), [Softpedia changelog](https://www.softpedia.com/progChangelog/PhotoStructure-Changelog-264952.html)
- **Damselfly** (Webreaper, C#): v4.1.3 (LibRaw/CR3). A third-party tracker reports the last release as 14 Jan 2026 and rates the project "dormant". Another index shows the last push on 17 Feb 2026. — [Damselfly releases](https://www.github.com/Webreaper/Damselfly/releases), [ideaproof.io](https://ideaproof.io/open-source/project/damselfly)
- In the Immich ecosystem there is no quality/best-shot tool. LibrePhotos has "Rewind" (yearly recap, 1.6.0). — [awesome-immich](https://github.com/tlwhittaker/awesome-immich), [LibrePhotos blog](https://docs.librephotos.com/blog)

### Inferences
- selects is architecturally closest to Facet (IQA plus embeddings plus taste learning), but it is fresh (v0.1.x, about 1 month of history) and writes its index into the photo folder (`<folder>/.selects/`), which conflicts with a read-only mount unless a writable copy or overlay is used.
- photo-sorter is a good **code template** for a custom pipeline (CLIP embedding, LAION aesthetic MLP, cosine clustering, CSV), but not a maintained component.
- None of these projects shows a maintenance track record that would justify relying on it as a component for years.

### Gaps
- Exact last commit dates for Selecta, photo-sorter, culld and phaicull (not shown on the pages).
- Whether Damselfly or PhotoStructure have any "best shot" logic (not examined; low relevance).

## Top candidates: integration sketch for Podman/Nextcloud and main risks

### Takeaway
Recommended order: (1) **Facet as a sidecar container** on the NC data directory as the scoring/culling/taste engine, with a small orchestration script that imports NC favorites as labels and writes candidates back to NC as a tag or album. (2) **Immich (external library :ro) as an index layer** when Immich is being run anyway, with a custom script on top of its embeddings, duplicates and faces, optionally plus Facet's Immich sync. (3) **Immich ML container standalone** as a lightweight model server for a fully custom pipeline (photo-sorter-style).

### Cited Findings
- Facet: CPU image `ghcr.io/ncoevoet/facet:latest`, legacy profile, SQLite at `/app/data`, model volumes, rootless Podman hints (`podman unshare chown`, `--userns=keep-id`). The photo mount is rw by default (for XMP). — [Facet INSTALLATION.md](https://github.com/ncoevoet/facet/blob/master/docs/INSTALLATION.md)
- Facet steps: `--import-sidecars` or API batch favorites/ratings; `--sync-label-comparisons`; `--train-ranker`; `--auto-cull PATH --cull-strictness N` (dry run) then `--apply`; `--export-json`/`--export-csv`; `GET /api/photos?date_from&date_to`; `GET /api/culling-groups?group_by=scene`. — [COMMANDS.md](https://github.com/ncoevoet/facet/blob/master/docs/COMMANDS.md), [API.md](https://github.com/ncoevoet/facet/blob/master/docs/API.md)
- Reading NC favorites: WebDAV `REPORT` with `<oc:favorite>1</oc:favorite>` on `remote.php/dav/files/<user>`. Setting favorites: `PROPPATCH oc:favorite`. Files carry `oc:fileid`. — [Nextcloud WebDAV](https://docs.nextcloud.com/server/latest/developer_manual/client_apis/WebDAV/basic.html)
- Immich external library read-only via a Glimpse-style per-user mount; metadata only in the Immich DB. — [Glimpse README](https://github.com/Infraviored/nextcloud-immich-search), [External Libraries](https://docs.immich.app/features/libraries)
- Immich ML `/predict` (multipart `entries` plus `image`/`text`). — [main.py](https://github.com/immich-app/immich/blob/main/machine-learning/immich_ml/main.py)
- Typical permission problem: Immich/sidecar runs as a different UID than Nextcloud; fixed with a shared group / ACL. — [Cloudron forum](https://forum.cloudron.io/topic/13587/mount-nextcloud-data-as-immich-external-library/1), [TrueNAS forum](https://forums.truenas.com/t/immich-permissions-to-access-external-library/46073)

### Inferences
**Sketch A: Facet sidecar (preferred)**
1. Quadlet `facet.container` in the NC pod (or its own pod), image pinned (e.g. `ghcr.io/ncoevoet/facet:<1.33.x>`). Mounts: `<ncdata>/<user>/files/Photos:/data/photos:ro,Z`, `facet-data:/app/data`, model volumes. The UID/GID mapping must allow reading the www-data-owned NC data (same UserNS as the NC container or group read). Port 5000 only pod-internal or via a reverse proxy with auth.
2. One-time: scan earlier years (`python facet.py /data/photos/2019 … --resume`), CPU-bound and possibly running for days.
3. Annually, orchestrated by a systemd timer or Ansible playbook:
   (a) the script reads NC favorites (WebDAV REPORT or `occ`/DB query) and maps `files/<path>` → `/data/photos/<path>`;
   (b) Facet API `batch_favorite`/`batch_rating` in chunks of 1000;
   (c) `--sync-label-comparisons`, then `--train-ranker` (accept only if the accuracy gate passes);
   (d) scan the new year and run `--auto-cull /data/photos/<year> --cull-group-by all --cull-strictness N --apply` (writes to the DB only);
   (e) `GET /api/photos?date_from=<year>-01-01&date_to=<year>-12-31` (sort by My Taste/Top Picks, without rejects) or `--export-json`, and the script picks 200–500 with a quota per scene/month;
   (f) write-back: Nextcloud collaborative tag "Fotobuch-Kandidat-<year>" (systemtags WebDAV) or a Photos album (WebDAV `remote.php/dav/photos/<user>/albums/…`) — **not** favorites, since those stay the user's final pick.
- Main risks: one main maintainer and a weekly release pace with breaking re-trains; unknown CPU speed; weaker CPU aesthetic model (CLIP+MLP 0.76 SRCC); undocumented ranker; the read-only mount deviates from the documented default; non-commercial model licenses (fine for private use); about 8 GB of image plus models.

**Sketch B: Immich as index (when Immich is running anyway)**
- Immich external library per user `:ro` on the NC data (exclusion patterns for e.g. `.trashbin`/versions as needed). The script reads `searchAssets(takenAfter/Before)`, `getAssetDuplicates`, `getFaces`, and embeddings via read-only SQL from `smart_search`. It needs its own quality model (e.g. LAION aesthetic on the CLIP embeddings, as in photo-sorter, or Facet with `--immich-sync`). Results go back to NC via WebDAV and optionally into an Immich album.
- Main risks: heavy stack (server plus ML plus Postgres/VectorChord plus Redis, ≥ 6–8 GB RAM); a second photo UI and possible confusion over favorites; API breaking changes at major versions (3.0 Jul 2026, 4.0 RC Dec 2026); embeddings only via the internal DB schema; moves in NC mean metadata loss; permission/rescan friction.

**Sketch C: Immich ML standalone plus custom script**
- Only the `immich-machine-learning` container in the pod. The script (Python) sends images to `/predict` (CLIP visual plus face detection/recognition), adds its own aesthetic/IQA model, and does clustering (time plus embedding), budget selection and NC write-back.
- Main risks: the `entries` format is internal and undocumented; the whole selection logic has to be built in-house; the InsightFace license is non-commercial (fine for private use).

### Gaps
- No end-to-end example of Facet on a Nextcloud data folder was found. Read-only operation, UID mapping in rootless Podman and the semantics of `batch_favorite` must be tested.
- No measured values for the selection quality (e.g. how well Facet's My Taste reproduces previous favorites) are publicly available.
