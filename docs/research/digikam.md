# digiKam as a component of an automated photo-book selection pipeline (quality/aesthetics, duplicates, faces, data extraction)

Research date: 2026-12-12. The latest digiKam at the time of writing is 9.2.0 (2026-11-29). Primary sources were docs.digikam.org, digikam.org release announcements, digiKam source on invent.kde.org (master branch, read via raw file URLs), bugs.kde.org, GSoC 2022 reports and the linuxserver.io docs.

---

## 1. Current version, release cadence, license, maintenance health

### Takeaway
digiKam is actively maintained. Through 2024–2026 it shipped about three releases a year (8.4 → 8.8, then 9.0 in March 2026, 9.1 in June 2026, 9.2 in November 2026), each with hundreds of bug fixes and GSoC-driven AI features. It is GPL-2.0-or-later and runs on Qt6/KF6. MySQL was dropped in 9.2 in favour of MariaDB, and PostgreSQL support is in 9.3 pre-releases, targeted for spring 2027.

### Cited Findings
- Release dates from the official news page: 8.4.0 on 2024-07-14, 8.5.0 on 2024-11-16, 8.6.0 on 2025-03-15, 8.7.0 on 2025-06-30, 8.8.0 on 2025-10-19, 9.0.0 on 2026-03-08, 9.1.0 on 2026-06-07 and 9.2.0 on 2026-11-29 — [digikam.org/news](https://www.digikam.org/news/)
- 9.0.0 ported the core code to Qt 6.10.1 for the AppImage and macOS bundles (Qt 6.9.1 on Windows). The Linux AppImage needs glibc ≥ 2.31, and the release also ships a Flatpak. LibRaw was updated to 20260215 — [9.0.0 announcement](https://www.digikam.org/news/2026-03-08-9.0.0_release_announcement/); [Phoronix](https://phoronix.com/news/digikam-9.0-released)
- 9.1.0 improved MariaDB migration and updated the DB schema to store time zones for item timestamps (core schema step v16→v17). It fixed a missing index on Images.status that caused full table scans (bug 519389) and added an index to speed up face tag queries (519125) — [9.1.0 announcement](https://www.digikam.org/news/2026-06-07-9.1.0_release_announcement/)
- 9.2.0 has "over 1,000 commits since 9.1.0". New in 9.2.0:
  - Natural Language Search: a "small language model that runs on your own computer through llama.cpp backend", built by Srirupa Datta in GSoC 2026 and optional at build time.
  - A new Immich webservice plugin.
  - MySQL dropped in favour of MariaDB.
  - Fixes for an O(N²) fingerprint-maintenance slowdown (bug 524383) and for crashes "when finding duplicates or building fingerprints" (524000).
  - Bundled libraries: Qt 6.11.2, KF 6.28.0, OpenCV 4.14 (Linux/macOS), ExifTool 13.64 and Exiv2 0.28.9.

  PostgreSQL ("a fully supported alternative to SQLite and MariaDB for large collections") is in the 9.3.0 pre-releases and targeted for spring 2027 — [9.2.0 announcement](https://www.digikam.org/news/2026-11-29-9.2.0_release_announcement/)
- The model manifest names the NL-search model: `qwen2.5-1.5b-instruct-q4_k_m.gguf` (1.12 GB, "Qwen2.5-1.5B-Instruct") — [dnnmodels.conf (master)](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/dnnmodels/dnnmodels.conf)
- The 9.1 announcement says the next release would bring "the introduction of new AI-powered tools for image enhancement, management, and workflow automation" and OpenCV 5 migration — [9.1.0 announcement](https://www.digikam.org/news/2026-06-07-9.1.0_release_announcement/)
- License: source headers state GPL-2.0-or-later (e.g. `core/libs/database/haar/haar.h`) — [haar.h](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/haar/haar.h)
- Database docs: MySQL is "no longer supported" from 9.2.0. PostgreSQL (9.3.0+) is external-server only and needs version 13 or newer — [Database settings docs](https://docs.digikam.org/en/setup_application/database_settings.html)

### Inferences
- Maintenance health is good: a steady cadence, a large commit volume, yearly GSoC projects, and a maintainer (Gilles Caulier) who is visible in the bug tracker. For a once-a-year batch job, version churn is not a problem. Schema changes do happen, though (v17 in 9.1), so direct-SQL readers must be checked against the installed version.

### Gaps
- I did not verify how many people commit regularly; the activity looks concentrated on a few long-term maintainers.

---

## 2. Image Quality Sorter / "Image Quality Scanner": aesthetic model, basic factors, output, speed, quality

### Takeaway
The deep-learning mode is a 3-class classifier (Rejected / Pending / Accepted). It came from GSoC 2022 (student Phuoc Khanh Le) and is built on a NIMA-style InceptionV3 network, trained on AVA, EVA, KonIQ-10k and SPAQ. It ships as a frozen TensorFlow graph `weights_inceptionv3_299.pb` (about 84–88 MB, 299×299 input) and runs through OpenCV DNN on CPU. digiKam keeps only the argmax class and writes it as a Pick Label; no continuous score is stored. When aesthetic mode is on, the classic blur/noise/exposure/compression detectors are skipped. I found no closed-eye or face-based quality check in the IQS.

### Cited Findings
**Feature and output**
- The docs describe two ways to score each item, both of which set its Pick Label:
  - "Basic factors" (Blur, Noise, Exposure, Compression). These need user fine-tuning, and the docs say this method "does not include any assessment of the aesthetic value of the image".
  - A "deep learning neural network engine" that predicts an aesthetic score and needs no hyper-parameters.

  Red flag = Rejected, Yellow = Pending, Green = Accepted. The model is downloaded at first run. Scan modes are "All" (resets and rescans) or "Non-assigned only". The docs recommend "Work on all processor cores" and restricting the run to some albums or tags because it is "time consuming" — [Image Quality Scanner docs](https://docs.digikam.org/en/maintenance_tools/maintenance_quality.html)
- 8.6.0 (March 2025) renamed the tool to "Image Quality Scanner" and moved it to the Labels tab in the left sidebar. The global Image Quality settings were removed from the setup dialog — [8.6.0 announcement](https://www.digikam.org/news/2025-03-15-8.6.0_release_announcement/). The old setup page `setup_application/imgqsort_settings.html` now returns 404.

**Origin and architecture (GSoC 2022)**
- Project: GSoC 2022, "digiKam Image Quality Sorter Algorithms Improvement", by Phuoc Khanh Le. Milestones: first aesthetic IQA model on 2022-07-25, "Aesthetic Detection" feature added on 2022-08-07, model improvement on 2022-08-30. Main MR: invent.kde.org/graphics/digikam/-/merge_requests/181 — [KDE GSoC status report](https://community.kde.org/GSoc/2022/StatusReports/PhuocKhanhLe)
- Architecture history from the GSoC blog:
  - The base is NIMA. Backbones tried: MobileNet, InceptionV2, InceptionV3, VGG16, InceptionResNetV2.
  - In week 8 the author switched to InceptionV3 (23.9M parameters instead of 55.9M) plus a dense FC layer.
  - A ViT was tried and did worse (0.547).
  - Training: InceptionResNetV2 configuration with batch size 16, LR 0.0005, 8 epochs.

  — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)
- Training data from the same post:
  - AVA and EVA for aesthetics; KonIQ-10k and SPAQ for distortions/smartphone photos.
  - Class definitions: Rejected = "normal image with distortion"; Pending = "normal image without distortion or artistic image but badly captured"; Accepted = "a good artistic image".
  - Early AVA thresholds on a 10-point scale: ≤5 Rejected, 5–6 Pending, >6 Accepted. EVA: Pending ≤7, Accepted >7. KonIQ images with score <40 and SPAQ images with score ≤60 were labelled Rejected.
  - The AVA evaluation set has 14,702 images: 3,626 accepted, 6,862 pending, 4,214 rejected.

  — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)
- Reported accuracy of the final model (3-class): 0.783 on the combined test set, 0.812 on AVA, 0.751 on EVA, 0.743 on KonIQ-10k, 0.974 on SPAQ. The earlier pure-AVA 3-class model reached 0.721 — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)
- The research and training repo (Keras NIMA scripts, combined-dataset config, `NIMA/train.sh`) is github.com/phuockhanhle/iqs-digikam. Its README gives no license and does not describe the .pb export — [iqs-digikam README](https://github.com/phuockhanhle/iqs-digikam)

**Implementation details (current master source)**
- Model entry "AestheticsDetector": file `weights_inceptionv3_299.pb`, 88,007,527 bytes, SHA256 `8923e3da…138538`, download path `aestheticdetector/` — [dnnmodels.conf](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/dnnmodels/dnnmodels.conf). It is hosted at files.kde.org/digikam/aestheticdetector/ (file dated 2022-08-31, 84M) — [files.kde.org listing](https://origin.files.kde.org/digikam/aestheticdetector); [digikam-users 2024-07](https://mail.kde.org/pipermail/digikam-users/2024-July/036381.html)
- `aesthetic_detector.cpp`:
  - Loads the model with `cv::dnn::readNetFromTensorflow(...)` and sets CPU target; Winograd is disabled.
  - Preprocessing: BGR→RGB, resize to 299×299 (INTER_NEAREST_EXACT), float, `x/127.5 − 1`, then `blobFromImage` with scale 1, mean 0 and swapRB=false.
  - `postProcess()` returns the argmax column index (`minMaxLoc` → `maxLoc.x`), not probabilities.
  - The model is a static `cv::dnn::Net` guarded by a static `QMutex` that `detect()` locks.

  — [aesthetic_detector.cpp (master)](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/detectors/aesthetic_detector.cpp)
- `imagequalityparser.cpp`:
  - If `detectAesthetic` is set, only the aesthetic detector runs and the basic detectors are skipped.
  - Class mapping: 0 → RejectedLabel, 1 → PendingLabel, anything else → AcceptedLabel. Each mapping applies only if the matching flag (`lowQRejected` / `mediumQPending` / `highQAccepted`) is enabled.
  - In basic mode, `finalQuality` (0–100) is compared with `rejectedThreshold` and `acceptedThreshold`.

  — [imagequalityparser.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/imagequalityparser.cpp)
- Basic mode combines detector "damage" scores as a weighted sum: `quality = (1 − Σ score·weight) × 100`. A detector's weight is multiplied by 20 if its score is > 0.9, then weights are normalised — [imagequalitycalculator.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/imagequalitycalculator.cpp)
- Bug 468049 (crash in `AestheticDetector::detect`) was fixed for 8.0.0 by adding an exception handler and a mutex for multicore runs — [search summary of bug 468049](https://bugs.kde.org/show_bug.cgi?id=468049) (read only via search snippet)

**Speed**
- From GSoC week 11: 5,000 images took 527 s with aesthetic detection and 863 s with the classic distortion detectors. The hardware was not stated. Loading the model per image was slow, so the model is cached once per run — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)

**Quality of results**
- No independent user accuracy reports were found. A 2018 bug ("Quality sorter rejecting images sharp, in focus and low ISO") concerns the old classic sorter; the maintainer closed it noting the sorter is now deep-learning based — [Bug 399841](https://bugs.kde.org/show_bug.cgi?id=399841) (via search snippet)

### Inferences
- About 0.1 s per image (527 s / 5,000) means 6,000–12,000 photos would take roughly 10–25 minutes on comparable hardware. The hardware is unknown, and full-size JPEG/HEIC/RAW decoding may dominate. Because `detect()` holds a global mutex, inference itself is serialised; "all cores" mainly parallelises decoding.
- The output is only three buckets, so it cannot rank 10k photos down to the top 200–500. In the AVA evaluation set about 25% of images were "Accepted". A similar share of a family photo collection would be 1,500–3,000 "Accepted" photos, far more than the target. The IQS is at best a coarse pre-filter (drop "Rejected").
- The training labels are generic aesthetics (AVA/EVA: photo-contest crowd ratings) plus technical distortion. That is a mismatch for family photo-book relevance (people, events, memories), which the user's favourites capture better.
- I found no closed-eye or blink detection in the IQS or the face engine (see Gaps).

### Gaps
- Exact softmax class order in the .pb file: the parser's 0/1/2 → Rejected/Pending/Accepted mapping implies index 0 = rejected and 2 = accepted, but I found no explicit statement in the model metadata.
- No published CPU timing for current versions or specific hardware. No independent evaluation on personal or family photos.
- Licensing of the .pb weights is unclear. They were trained on AVA/EVA/KonIQ/SPAQ, whose own licenses are research-oriented, and the iqs-digikam repo shows no license.
- No source found for closed-eye or face-aware quality scoring in digiKam (8.x/9.x).

---

## 3. Duplicate and similarity search

### Takeaway
Duplicates and similarity use the classic imgSeek/Jacobs-Finkelstein-Salesin Haar-wavelet fingerprint: images are downscaled to 128×128 in YIQ, and the 40 most significant coefficients per channel plus the DC average are kept. Fingerprints live in `similarity.db` (`ImageHaarMatrix`). The "Find Duplicates" tool groups images within a similarity range (in %) around a reference image. Groups are stored as saved searches (`Searches` table, type DuplicatesSearch) and pairwise scores in `ImageSimilarity`. As of 9.2 there is no deep-learning (CLIP/embedding) similarity in a release.

### Cited Findings
- `haar.h`:
  - Constants: `NumberOfPixels = 128` (one side, power of 2) and `NumberOfCoefficients = 40` ("Number of Haar coefficients we retain as signature for an image").
  - Colour space: YIQ, with separate weight tables for photos and hand-drawn sketches.
  - Signature: `sig[3][40]` + `avg[3]`.
  - Credits the paper "Fast Multiresolution Image Querying" (Jacobs, Finkelstein, Salesin).

  — [haar.h](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/haar/haar.h)
- The code was ported from imgSeek in 2008 — [digiKam 2008 news](https://digikam.org/news/2008-06-10_digikam_fuzzy_search_tools_under_construction) (via search snippet)
- `haariface.cpp`, fingerprint generation and storage:
  - Fingerprints are computed from the file. JPEGs are loaded pre-scaled to 128 px via `loadJPEGScaled`; other formats fall back to QImage/DImg.
  - They are stored with `REPLACE INTO ImageHaarMatrix (imageid, modificationDate, uniqueHash, matrix)`.
- `haariface.cpp`, scoring:
  - Weighted difference of averages, minus weights for coefficients shared with the same sign.
  - Normalised as `percentage = 1 − (score − lowest)/scoreRange`, filtered by `requiredPercentage` (min) and `maximumPercentage` (max).
- `haariface.cpp`, result storage:
  - Duplicate groups are written with `addSearch(DatabaseSearch::DuplicatesSearch, <reference imageid>, <XML>)`. The XML holds an `imageid` OneOf list and `noeffect_avgsim` (average similarity × 100). A full rebuild first deletes all DuplicatesSearch rows.
  - Pairwise values are stored via `setImageSimilarity(id, imageid, percentage)`.

  — [haariface.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/haar/haariface.cpp)
- Similarity DB schema: `ImageHaarMatrix(imageid PK, modificationDate, uniqueHash, matrix BLOB)` and `ImageSimilarity(imageid1, imageid2, algorithm, value, UNIQUE(imageid1, imageid2, algorithm))` — [dbconfig.xml.cmake.in](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/database/dbconfig.xml.cmake.in)
- UI (Similarity view):
  - "A similarity of 100 % provides exact matches". Setting the upper bound slightly below 100% excludes exact copies.
  - Five reference-selection methods: Older or Larger (the pre-8.1 behaviour), prefer selected folder, prefer other folder, prefer newer creation date, prefer newer modification date.
  - Restrictions by album and tag. Results list shows reference, item count and average similarity. "Remove Duplicates" deletes the non-reference items.
  - "Update Fingerprints" "may take hours" on large collections and slow storage.

  — [Similarity view docs](https://docs.digikam.org/en/left_sidebar/similarity_view.html)
- The "Find Duplicates" maintenance tool works the same way: a similarity range in %, can be chained with other maintenance tools, and uses all cores — [maintenance_duplicates docs](https://docs.digikam.org/en/maintenance_tools/maintenance_duplicates.html)
- Duplicate-related bugs:
  - 9.0 fixed "Duplicate search (100% similarity) does not list results when choosing a sub tree" — [9.0.0 announcement](https://www.digikam.org/news/2026-03-08-9.0.0_release_announcement/)
  - 9.2 fixed an O(N²) fingerprint slowdown, crashes when finding duplicates or building fingerprints, and similarity-view files being silently overwritten (528918) — [9.2.0 announcement](https://www.digikam.org/news/2026-11-29-9.2.0_release_announcement/)
- Deep-learning similarity: bug 515936 ("Semantic Image Search using CLIP-ViT-H-14") was closed as FIXED in 9.2.0. The closing comment (Srirupa Datta, 2026-08-21) says the GSoC'26 work is natural-language search over existing metadata, not CLIP visual search, and a commenter disputes the closure. A draft MR adding semantic embedding storage to the Similarity DB was mentioned in May 2026, with unknown outcome. The bug description says current "more images like this" relies on colour histograms — [Bug 515936](https://bugs.kde.org/show_bug.cgi?id=515936)

### Inferences
- A 128-px Haar signature with 40 coefficients works well for exact and near-exact duplicates: re-saves, resizes, recompressions, and burst shots with almost no movement. It is weak for "same scene, different framing or pose" and has no semantic understanding. For photo-book de-duplication (one of N similar shots), it will catch bursts but miss looser near-duplicates. Modern CNN/CLIP embeddings cluster those better.
- Reading results is straightforward: either read the `Searches` rows (type DuplicatesSearch, XML list of image IDs) or recompute groups from `ImageSimilarity` in `similarity.db`. The `matrix` BLOB format is digiKam-internal (DatabaseBlob serialisation), so reusing the fingerprints outside digiKam would need a reimplementation.

### Gaps
- The numeric enum value of `DatabaseSearch::DuplicatesSearch` in the `Searches.type` column was not verified. Check it empirically (`SELECT DISTINCT type, name FROM Searches;`).
- The `ImageSimilarity.algorithm` id value for Haar was not verified.
- No default value for the duplicate threshold range in the current UI was found in the docs.

---

## 4. Face detection/recognition and other AI models in recent versions

### Takeaway
Since 8.6.0 (March 2025) the face pipeline uses YuNet (ONNX) for detection and SFace (ONNX) for 128-d embeddings, with KNN+SVM classifiers via OpenCV. Embeddings are stored in `recognition.db` and face rectangles in the core DB (`ImageTagProperties`, property `tagRegion`). Other bundled models: YOLOv11-nano and -XL plus EfficientNet-B7 for auto-tags, a deep orientation model for auto-rotate, and Qwen2.5-1.5B for natural-language search (9.2).

### Cited Findings
- 8.6.0 announcement:
  - "All processing is now handled by YuNet for face detection and SFace for feature extraction"; the old SSD/YOLO/OpenFace face models were removed.
  - Pipelines are "25%–50% faster when using the full CPU".
  - KNN + SVM classifiers with a custom distance check.
  - A Face Image Quality Assessment step filters small, pixelated, noisy and blurry faces out of the recognition training set.
  - Auto-tags were rewritten with YOLOv11 Nano/XLarge and EfficientNet B7; YOLOv5 and ResNet-50 were removed.

  — [8.6.0 announcement](https://www.digikam.org/news/2025-03-15-8.6.0_release_announcement/)
- Model manifest — [dnnmodels.conf](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/dnnmodels/dnnmodels.conf):

  | Model | File | Size |
  |---|---|---|
  | YuNet | `face_detection_yunet_2023mar.onnx` | 232,589 B |
  | SFace | `face_recognition_sface_2021dec.onnx` | 38.7 MB |
  | YOLOv11 nano | `yolo11n.onnx` | 10.7 MB |
  | YOLOv11 XL | `yolo11x.onnx` | 228 MB |
  | EfficientNet-B7 | `efficientnetb7.onnx` | 265 MB |
  | AutoRotate | `deep-image-orientation-angle-detection.onnx` | 346 MB |
  | Qwen2.5-1.5B (NL search) | `qwen2.5-1.5b-instruct-q4_k_m.gguf` | 1.1 GB |

  Models are fetched from files.kde.org/digikam/<path> — [digikam-users 2024-07](https://mail.kde.org/pipermail/digikam-users/2024-July/036381.html)
- 8.7.0 (June 2025):
  - A new setting (Settings → Miscellaneous → Behavior → Background) automatically starts a new face recognition scan "when new faces are confirmed or tagged".
  - Rejected face suggestions are remembered.
  - GPU/OpenCL check and an OpenCL disable switch.
  - CUDA/cuDNN via OpenCV for NVIDIA.
  - AI Auto-Rotation in the Batch Queue Manager.

  — [8.7.0 announcement](https://www.digikam.org/news/2025-06-30-8.7.0_release_announcement/)
- 9.0 listed "Optimized database operations and face recognition performance" and 18 face/AI bug entries — [9.0.0 announcement](https://www.digikam.org/news/2026-03-08-9.0.0_release_announcement/)
- 9.1 fixed "Face detection fails on low-resolution (300x300px) images" (518662) — [9.1.0 announcement](https://www.digikam.org/news/2026-06-07-9.1.0_release_announcement/)
- 9.2 fixed OpenCV 5 breakage of face recognition (522887). Intel NPU and NVIDIA acceleration remain open requests — [9.2.0 announcement](https://www.digikam.org/news/2026-11-29-9.2.0_release_announcement/)
- Face storage:
  - Faces DB tables: `Identities(id, type)`, `IdentityAttributes(id, attribute, value)`, `FaceMatrices(id, identity, removeHash, embedding BLOB)` — [dbconfig.xml.cmake.in](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/database/dbconfig.xml.cmake.in)
  - Core-DB constants: `ImageTagPropertyName::tagRegion = "tagRegion"`, `autodetectedFace`, `autodetectedPerson`, `ignoredFace`, `faceToTrain`, `faceTagExtendedData`.
  - Person tags carry `TagProperties` `person`, `unknownPerson`, `unconfirmedPerson`, `ignoredPerson`, `faceEngineUuid`.
  - Internal tag "Scanned for Faces".

  — [coredbconstants.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/coredb/coredbconstants.cpp)

### Inferences
- Faces are useful photo-book signals: count of faces, recognised family members, face size. They can be read from the core DB (`ImageTagProperties` with `tagRegion` joined to person tags) once digiKam has scanned and the user has confirmed identities. Confirmation is interactive work in the GUI.
- YuNet and SFace are standard OpenCV Zoo models. A Python pipeline can use them directly (`cv2.FaceDetectorYN`, `cv2.FaceRecognizerSF`) without digiKam. digiKam adds value mainly through its GUI for naming people.

### Gaps
- The exact serialisation format of the `tagRegion` value was not verified in current source. A 2010 design doc proposed SVG-like XML (`<rect x=… y=… width=… height=…/>`) — [GSoC2010 DatabaseChanges](https://community.kde.org/Digikam/GSoC2010/DatabaseChanges).
- No CPU timing figures for face scans at 10k images.
- No closed-eye, smile or expression detection found.

---

## 5. Automation: CLI, headless mode, D-Bus, containers

### Takeaway
digiKam has no command-line or headless way to run maintenance tasks (fingerprints, duplicates, quality scan, face scan, metadata sync). These tasks are started only from the GUI (Tools → Maintenance, or the Labels/Similarity/People views). The open wishlist bug 513884 (December 2025) asks for exactly this and has no developer response. The CLI options cover only the camera dialog, database directory and config file. No documented D-Bus API for maintenance exists. The linuxserver/digikam image is an interactive GUI in the browser (Selkies), not a batch runner.

### Cited Findings
- `core/app/main/main.cpp` (master) defines only `--download-from <path>`, `--download-from-udi <udi>`, `--detect-camera`, `--database-directory <dir>` (SQLite) and `--config <config>`, plus the standard KAboutData options. It has no D-Bus registration and no offscreen or headless switch — [main.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/app/main/main.cpp)
- The Debian man page (package 8.6.0) lists the same options (minus `--config`) — [Debian manpage](https://dyn.manpages.debian.org/trixie/digikam/digikam.1.en.html)
- Bug 513884 "Wishlist: Perform Maintenance Tasks at the Command Line" (component Setup-CLI, reported 2025-12-27 against 8.7.0, status REPORTED, last modified 2026-07-30):
  - The reporter wants to move maintenance (e.g. fingerprint rebuild, which ran out of RAM on a laptop) to a "headless server" and run it as cron jobs.
  - A 2026-07-30 comment (digiKam 9.1.0) proposes `digikam --maintenance=newitems,autotags,faces [--album=<path>] [--no-gui]` and notes that Album Monitoring only works while the app is open.
  - No developer replies.

  — [Bug 513884](https://bugs.kde.org/show_bug.cgi?id=513884)
- Older related requests:
  - Bug 441353 "database rescan command-line option?" was closed as a duplicate of the long-running request to scan new images from the command line (bug 254099).
  - Bug 278344 "more scripting from command-line".
  - A 2016 developer comment says D-Bus is "not portable well under other non Linux desktop".

  — [Bug 441353](https://bugs.kde.org/show_bug.cgi?id=441353), [Bug 278344](https://bugs.kde.org/show_bug.cgi?id=278344) (via search snippets)
- Maintenance tool order (fixed; you can only select which ones run):
  1. Scan For New Items
  2. Database Cleaning
  3. Rebuild Thumbnails
  4. Rebuild Finger-prints
  5. Find Duplicate Items
  6. Detect and Recognize Faces
  7. Auto-tags Assignment
  8. Image Quality Scanner
  9. Sync Metadata and Database

  They run "in the background" in one go, with no scheduling option documented — [Maintenance overview docs](https://docs.digikam.org/en/maintenance_tools/maintenance_overview.html)
- linuxserver/digikam:
  - Built on the Selkies base image (desktop or app streamed to a browser), rebased to Debian Trixie in September 2025; latest changelog entry 2026-12-04 (Selkies 2.3.0).
  - Ports 3000 (HTTP) and 3001 (HTTPS); `/config` volume holds home and DB; PUID/PGID/TZ variables; optional `/dev/dri` GPU passthrough; x86-64 only.
  - No authentication by default (optional basic auth). The web terminal has passwordless sudo. The docs warn against exposing it without a strong auth reverse proxy.
  - It inherits Selkies "Pelorus", a computer-use API for AI agents; the docs do not describe digiKam-specific automation.

  — [linuxserver docs](https://docs.linuxserver.io/images/docker-digikam/)
- Other community images (rpufky/digikam, mikenye/digikam) are also VNC/GUI-style containers — [rpufky on Docker Hub](https://hub.docker.com/r/rpufky/digikam) (via search snippet)
- No community script that drives digiKam maintenance headlessly (Xvfb + xdotool or similar) turned up in searches.

### Inferences
- Server-side automation is only possible by scripting the GUI: Xvfb/Selkies plus xdotool or an AI computer-use agent clicking "Tools → Maintenance → Start". That is fragile, breaks on version or UI changes, and has no exit status. Running a full KDE/Qt GUI app in the Nextcloud pod would also widen the attack surface (the linuxserver image has no auth by default and a sudo terminal).
- A realistic "semi-automatic" server variant: run the linuxserver/digikam container on demand once a year, open it in the browser, start Maintenance manually, and let the batch job read the SQLite DBs afterwards. That is a manual step, just moved to the server.
- Automatic triggers in digiKam itself are limited:
  - Optionally scanning collections at startup.
  - Album monitoring while the app runs.
  - The 8.7 background face recognition after confirmations.

  Nothing auto-runs the quality scan or duplicates.

### Gaps
- Whether D-Bus objects exposed by KDE frameworks (e.g. KDBusService, ScanController) could be abused to trigger maintenance was not verified. No documentation or examples exist.
- Untested: whether digiKam runs fully under `QT_QPA_PLATFORM=offscreen` (the maintenance UI would still need clicks).

---

## 6. Data access: database schema, SQL, XMP fields, importing external labels

### Takeaway
All results live in SQLite files (default `digikam4.db`, `similarity.db`, `recognition.db`, `thumbnails-digikam.db`) or in MariaDB, and can be read with plain SQL.
- **Rating:** `ImageInformation.rating` (−1..5).
- **Pick and Color Labels:** not columns. They are internal tags ("Pick Label Rejected/Pending/Accepted/None") under `_Digikam_Internal_Tags_`, linked via `ImageTags`.
- **Duplicate groups:** in `Searches` (type DuplicatesSearch).
- **Faces:** in `ImageTagProperties` (`tagRegion`).

In XMP, the pick label is written to `Xmp.digiKam.PickLabel` (and also read from `Xmp.xmpDM.pick` / `Xmp.xmpDM.good`). Rating and colour fields are configurable (typically `Xmp.xmp.Rating`, `Xmp.xmp.Label`). digiKam can re-import metadata from files or sidecars ("Sync Metadata and Database: from files to the database"), so external labels such as Nextcloud favourites, once written as XMP rating, tag or pick, can be brought in.

### Cited Findings
- File names (SQLite): `digikam4.db` (Core), `thumbnails-digikam.db`, `similarity.db`, `recognition.db` (Faces). By default they sit in the collection folder (e.g. ~/Pictures). Further guidance from the same page:
  - Enable WAL for large DBs; WAL SQLite handles more than 500,000 items.
  - "A remote file system such as NFS cannot be used here" for the SQLite DB.
  - MariaDB internal or remote, suggested above about 500k items.

  — [Database settings docs](https://docs.digikam.org/en/setup_application/database_settings.html)
- Core schema — [dbconfig.xml.cmake.in](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/database/dbconfig.xml.cmake.in):
  - `AlbumRoots(id, label, status, type, identifier, specificPath, caseSensitivity)`
  - `Albums(id, albumRoot, relativePath, date, caption, collection, icon, modificationDate)`
  - `Images(id, album, name, status, category, modificationDate, fileSize, uniqueHash, manualOrder)`
  - `Tags(id, pid, name, icon, iconkde)`
  - `ImageTags(imageid, tagid)`
  - `TagProperties(tagid, property, value)`
  - `ImageTagProperties(imageid, tagid, property, value)`
  - `ImageHistory`, `ImageRelations`
- `ImageInformation` columns: imageid, rating, creationDate, digitizationDate, orientation, width, height, format, colorDepth, colorModel. There is no pick/colour label column — [phabricator schema diff](https://phabricator.kde.org/R482%3A2967dadf3f8a65b5d20059591caef6a50f117a25?diff=1) (via search snippet); consistent with [Digikam-DB API docs](https://digikam-db.readthedocs.io/en/latest/api_images.html), where rating is "-1 to 5".
- Labels as internal tags:
  - `TagsCache` creates pick and colour label tags on demand under `/_Digikam_Internal_Tags_`, with property `internalTag`; `noMetadataTag` marks tags not written to files — [tagscache.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/tags/tagscache.cpp)
  - Tag names: "Pick Label None", "Pick Label Rejected", "Pick Label Pending", "Pick Label Accepted"; "Color Label None/Red/Orange/Yellow/Green/Blue/Magenta/Gray/Black/White"; "Scanned for Faces" — [coredbconstants.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/database/coredb/coredbconstants.cpp)
- XMP mapping (`dmetadata_labels.cpp`):
  - **Pick label:**
    - `Xmp.digiKam.PickLabel` holds the numeric id.
    - `Xmp.xmpDM.pick`: 1 = accepted, −1 = rejected.
    - `Xmp.xmpDM.good`: "True"/"False".
  - **Colour label:** hard-coded `Xmp.xmp.Label` (colour name text, Lightroom-compatible); further keys come from settings.
  - **Rating:** keys and value conversion tables (`convertRatio`) come from settings.

  — [dmetadata_labels.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/metadataengine/dmetadata/dmetadata_labels.cpp)
- Metadata settings:
  - What gets written: rating ("usually Exif and XMP"), pick label (XMP), colour label (XMP), tags (IPTC+XMP), face regions (XMP).
  - Sidecar modes: write to sidecar only / to item and sidecar / to sidecar for read-only items only. Default naming is `file.ext.xmp`; `file.xmp` is optional.
  - "Read from sidecar files" (then embedded metadata is ignored).
  - Lazy synchronisation.
  - "Update file modification timestamp" (can be disabled, with a warning).
  - "Rescan file when files are modified".
  - ExifTool backend as an option.

  — [Metadata settings docs](https://docs.digikam.org/en/setup_application/metadata_settings.html)
- The Sync tool has two directions: "From the database to files" and "From files to the database". It follows the Metadata settings, is slow, and locks the app while running — [maintenance_metadata docs](https://docs.digikam.org/en/maintenance_tools/maintenance_metadata.html)
- Python access: `pip install Digikam-DB` (import `digikamdb`) is a SQLAlchemy-based read/write library for the Core DB, with MySQL as an extra and SQLite implied.
  - Only the Core DB is implemented (no Faces or Similarity), and there is no interface for `ImageTagProperties`, `ImageRelations` or `Searches`.
  - Albums and images cannot be added.
  - "still under development"; docs v0.3.5, copyright 2022–24.

  — [Digikam-DB intro](https://digikam-db.readthedocs.io/en/latest/intro.html)

### Inferences
Example SQL derived from the schema above; not tested against a live DB.

Pick labels and ratings per file (Core DB `digikam4.db`):
```sql
SELECT ar.specificPath || a.relativePath || '/' || i.name AS path,
       ii.rating,
       (SELECT t.name FROM ImageTags it JOIN Tags t ON t.id = it.tagid
         WHERE it.imageid = i.id AND t.name LIKE 'Pick Label %') AS pick_label
FROM Images i
JOIN Albums a       ON a.id = i.album
JOIN AlbumRoots ar  ON ar.id = a.albumRoot
LEFT JOIN ImageInformation ii ON ii.imageid = i.id
WHERE i.status = 1;      -- 1 = visible (assumed ImageStatus enum, verify)
```
Note that `specificPath` is relative to the volume identified by `AlbumRoots.identifier` (e.g. `volumeid:?path=...`).

Duplicate groups (Core DB):
```sql
SELECT name AS reference_imageid, query AS xml_with_duplicate_ids
FROM Searches
WHERE type = (/* DuplicatesSearch enum value, verify */ 7);
```
Pairwise similarity (`similarity.db`):
```sql
SELECT imageid1, imageid2, value FROM ImageSimilarity;
```
Face rectangles (Core DB):
```sql
SELECT itp.imageid, t.name AS person, itp.value AS rect
FROM ImageTagProperties itp
JOIN Tags t ON t.id = itp.tagid
WHERE itp.property IN ('tagRegion');
```
- Bringing Nextcloud favourites into digiKam is possible but indirect. Nextcloud favourites are Nextcloud system tags, not file metadata, so a script would first export them. Then either write XMP sidecars (`Xmp.xmp.Rating` = 5, or a keyword like `Fotobuch/2025`) and run "Sync from files to database", or write directly into the digiKam DB (Digikam-DB library: tags or rating).

### Gaps
- `Searches.type` enum value for DuplicatesSearch, the `Images.status` enum values, and the `AlbumRoots.identifier` format were not verified against current source.
- Default rating keys and `convertRatio` tables (e.g. `Xmp.xmp.Rating`, `Exif.Image.Rating`, `Xmp.MicrosoftPhoto.Rating` percent) were not quoted from source. They are configurable in Settings → Metadata → Advanced.

---

## 7. Working with a Nextcloud library: collections, read-only/network mounts, DB location, performance, risks

### Takeaway
digiKam can index a read-only collection: write access is needed only to change file metadata or contents. The SQLite DB must be on local, writable, non-NFS storage. A 10k–50k image library is small by digiKam standards; WAL SQLite is documented for more than 500k items. The main risk with a Nextcloud data directory is digiKam writing metadata (XMP into files or `.xmp` sidecars, timestamp updates). Writing behind Nextcloud's back desynchronises its file cache; on a synced desktop folder it triggers re-uploads and new versions.

### Cited Findings
- Collection types:
  - Local, Removable, and Network Shares ("Samba or NFS that are mounted as native").
  - Network collections can be mapped to different mount paths per host.
  - "File write access for the collection is required in order to change item contents and metadata".
  - "Monitor the Albums for External Changes" can be slow on network file systems.
  - Virtual placeholder folders (e.g. OneDrive) are not supported.
  - Multiple clients cannot share one common DB on network collections at the same time.

  — [Collections settings docs](https://docs.digikam.org/en/setup_application/collections_settings.html)
- DB placement and performance:
  - SQLite DB not on NFS, USB or FAT32; prefer SSD/NVMe.
  - WAL is "very important" for large DBs and handles more than 500,000 items; users report over 1M items.
  - MariaDB is recommended above about 500k items.
  - Slow networks can make digiKam hang on albums with more than 1,000 items.

  — [Database settings docs](https://docs.digikam.org/en/setup_application/database_settings.html)
- Metadata writing:
  - Options to write sidecar only, or nothing.
  - "Update file modification timestamp" is on by default and can be disabled, with a warning about external apps.
  - Lazy sync.

  — [Metadata settings docs](https://docs.digikam.org/en/setup_application/metadata_settings.html)
- The 9.0 metadata fixes included "Exiftool does not create sidecar files for readonly elements" — [9.0.0 announcement](https://www.digikam.org/news/2026-03-08-9.0.0_release_announcement/)
- The fingerprint rebuild ran a laptop out of RAM (user report in bug 513884), and 9.2 fixed an O(N²) fingerprint slowdown — [Bug 513884](https://bugs.kde.org/show_bug.cgi?id=513884); [9.2.0 announcement](https://www.digikam.org/news/2026-11-29-9.2.0_release_announcement/)

### Inferences
- Server side: mount the Nextcloud data directory read-only into a digiKam container and keep the DB on a separate writable volume (`--database-directory` or the DB settings). Disable all metadata writing so that pick labels, faces and tags live only in the DB. A read-only mount enforces this. digiKam reads files directly, so Nextcloud's own cache is untouched.
- Desktop side: if digiKam points at the Nextcloud sync folder, configure "do not write metadata to files" (or sidecar-only). Otherwise every pick label or face write modifies JPEGs or creates `.xmp` sidecars, which the client uploads (new file versions, extra storage, possible conflicts). Also disable timestamp updates.
- Put the SQLite DB outside the synced folder; the docs' default "in collection folder" would otherwise sync the DB.
- Scale: 6k–12k photos per year (about 50k total) is well within SQLite limits.
- Runtimes on a CPU-only home server for a full first run (fingerprints + faces + IQS) are not documented. A rough guess of tens of minutes to a few hours is based on the GSoC figure of about 0.1 s/image for IQS; there are no figures for faces.

### Gaps
- No documentation found on digiKam behaviour with WebDAV mounts (davfs2/rclone). Generic warnings about slow network FS apply.
- No measured runtimes for fingerprints, faces or IQS on 10k–50k images on CPU-only hardware.
- Nextcloud-specific interactions (occ files:scan, versioning of sidecars) are outside this note's sources.

---

## 8. Personalisation / retraining; reusing the model outside digiKam

### Takeaway
digiKam offers no way to retrain or personalise the aesthetic model; it has no training UI or user-feedback loop for IQS. Personalisation in digiKam exists only for face recognition, through confirmed faces. The model file itself is reusable: it is a plain frozen TensorFlow graph that OpenCV DNN loads, and its preprocessing is fully specified in the source. A Python batch job can therefore load it with `cv2.dnn.readNetFromTensorflow` and read the full 3-class softmax as a continuous score. Fine-tuning would have to go through the original Keras/NIMA training code (iqs-digikam), not digiKam.

### Cited Findings
- Model format and loading: frozen TF `.pb` loaded with OpenCV DNN (≥ 4.5.5 per GSoC), hosted externally because of its size — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)
- Loading, preprocessing and postprocessing in digiKam: `readNetFromTensorflow`, 299×299 RGB, `x/127.5 − 1`, CPU target; postprocessing is argmax over 3 outputs — [aesthetic_detector.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/detectors/aesthetic_detector.cpp)
- Download URL and checksum: files.kde.org/digikam/aestheticdetector/weights_inceptionv3_299.pb, SHA256 `8923e3da…138538` — [dnnmodels.conf](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/dnnmodels/dnnmodels.conf); [files.kde.org listing](https://origin.files.kde.org/digikam/aestheticdetector)
- Training pipeline: Keras NIMA scripts with dataset converters for AVA, EVA and combined sets, `NIMA/train.sh` and `config.json` hyperparameters; no fine-tuning procedure documented — [iqs-digikam README](https://github.com/phuockhanhle/iqs-digikam)
- The output is a softmax layer giving "the probability that the image belongs to each class" — [GSoC 2022 blog post](https://phuockhanhle.github.io/jekyll/update/2022/06/19/gsoc-2022.html)
- Face personalisation: the recognition training set is built from user-confirmed faces, filtered by a face-quality step; 8.7 remembers rejected suggestions — [8.6.0 announcement](https://www.digikam.org/news/2025-03-15-8.6.0_release_announcement/); [8.7.0 announcement](https://www.digikam.org/news/2025-06-30-8.7.0_release_announcement/)

### Inferences
- Python reuse sketch (untested):
  ```python
  net = cv2.dnn.readNetFromTensorflow("weights_inceptionv3_299.pb")
  img = cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)
  img = (
      cv2.resize(img, (299, 299), interpolation=cv2.INTER_NEAREST_EXACT).astype("float32")
      / 127.5
      - 1
  )
  net.setInput(cv2.dnn.blobFromImage(img))
  probs = net.forward()  # shape (1, 3): [rejected, pending, accepted] (order inferred)
  ```
  A continuous score such as `p_accepted` or `E = 0·p0 + 1·p1 + 2·p2` would allow ranking, unlike digiKam's 3-bucket pick label.
- For personalisation to the user's favourites, the practical approach is to keep the model frozen. Extract penultimate-layer features (via `net.forward(<layer name>)`, if layer names are accessible) or use a modern embedding model (CLIP or similar). Then train a light classifier (logistic regression) on favourite vs. non-favourite from previous years. Retraining NIMA end-to-end on a few hundred favourites would risk overfitting and needs TF/Keras tooling.
- The 2022 InceptionV3/NIMA model is dated compared with 2024–2026 aesthetic predictors (e.g. CLIP-based LAION aesthetic, Q-Align class models). It is a reasonable but not state-of-the-art feature; this point is from general knowledge, not sourced in this note.

### Gaps
- License terms for redistributing or using `weights_inceptionv3_299.pb` were not found.
- Output layer names and order were not verified by actually loading the model.
- Whether OpenCV ≥ 4.10/4.12 (pip `opencv-python`) still imports this TF graph without issues was not verified. digiKam 9.2 bundles OpenCV 4.14, which suggests it does.

---

## 9. Verdict: server-side component vs. desktop manual step vs. inspiration/model source

### Takeaway
digiKam is not suitable as an automated server-side component of a yearly batch pipeline. There is no CLI, D-Bus or headless trigger for maintenance tasks (only an open wishlist bug), it is a GUI app, and its quality output is a coarse 3-bucket pick label with no score. It is workable as an optional desktop-side manual step, mainly for face naming and visual duplicate review. Its best value for this project is as a model and design source: reuse `weights_inceptionv3_299.pb` (aesthetics), YuNet/SFace (faces) and the Haar/imgSeek approach directly from Python/OpenCV in a sidecar container.

### Cited Findings
- No CLI or headless maintenance: the open wishlist [Bug 513884](https://bugs.kde.org/show_bug.cgi?id=513884) and the CLI options in [main.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/app/main/main.cpp).
- IQS output is argmax → pick label only: [imagequalityparser.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/imagequalityparser.cpp); [aesthetic_detector.cpp](https://invent.kde.org/graphics/digikam/-/raw/master/core/libs/imgqsort/detectors/aesthetic_detector.cpp)
- The container option is an interactive browser GUI with security caveats: [linuxserver docs](https://docs.linuxserver.io/images/docker-digikam/)
- Results are readable via SQL in SQLite files: [Database settings docs](https://docs.digikam.org/en/setup_application/database_settings.html); [dbconfig.xml.cmake.in](https://invent.kde.org/graphics/digikam/-/raw/master/core/data/database/dbconfig.xml.cmake.in)

### Inferences
**Server-side (sidecar container, automated):** not recommended.
- Pros: one tool covers fingerprints/duplicates, faces, quality and auto-tags; mature; results are queryable via SQLite; the Nextcloud data directory can be mounted read-only.
- Cons:
  - No unattended trigger. It would need GUI scripting (Xvfb/Selkies + xdotool or a computer-use agent), which is fragile.
  - Heavy GUI image (Qt6/KF6, about 1 GB+ of models if all are downloaded).
  - The linuxserver image has no auth by default and a sudo terminal.
  - Schema changes between versions.
  - The IQS gives only 3 buckets, not a ranking.
  - The quality model is generic (AVA-style), not personalised.

**Desktop-side manual step (once a year):** feasible as an optional helper.
- Run digiKam on the synced Nextcloud folder with the DB outside the sync folder and metadata writing disabled (or sidecar-only).
- Run Maintenance: new items → fingerprints → duplicates → faces → IQS.
- Name faces in the GUI, then let the server pipeline read or export the SQLite DB (or a CSV produced by a small script).
- Pros: the GUI is good for face confirmation and visual duplicate cleanup.
- Cons: manual; risk of metadata write-back through the sync client; a desktop-to-server data hand-off is needed; digiKam image IDs and paths differ from Nextcloud file IDs, so mapping is by relative path.

**Inspiration and model source:** recommended.
- Load the aesthetic `.pb` with OpenCV DNN in Python to get softmax probabilities as one ranking feature.
- Use YuNet/SFace (OpenCV Zoo) for face count, size and family recognition.
- Use Haar/imgSeek-style or perceptual hashes or CNN embeddings for burst and near-duplicate clustering.
- Train a small personalised classifier on past favourites.
- Write the proposals back as Nextcloud tags or a folder. Favourites stay the final human decision.

### Gaps
- No real-world benchmark of the digiKam aesthetic model versus modern aesthetic models on personal or family photos was found.
- No hands-on test of the .pb in current pip OpenCV, or of digiKam under Xvfb in Podman, was performed in this research.
