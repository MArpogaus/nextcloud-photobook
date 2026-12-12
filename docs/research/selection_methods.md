# Selection methods for an AI-assisted yearly photo book (personal model + diverse budgeted selection + offline evaluation)

Context: 6,000–12,000 smartphone photos per year; 200–500 candidates to propose; past book photos are Nextcloud favorites (about 2–5 % positives per year); CPU only; features: CLIP/SigLIP/DINO embeddings, quality/aesthetic scores, face attributes and identities, time, GPS. Research date: December 2026.

## Q1: Prior work on personal photo collection summarization, photo-book creation and industry systems

### Takeaway
Academic work since about 2010 converges on one formula: **importance/quality per photo + collection context (events, near-duplicates) + coverage/diversity**. The most relevant user-centred study (Ceroni et al. 2015) found that owners rate *event coverage* and *personal aspects* as more important than technical image quality. It also found that putting collection-level context (cluster size, near-duplicate set) **into the learned model as features** beat imposing coverage as a hard rule. Industry systems (Google Photo Stacks/Top Shot/Clips, Apple Memories) publish only partial details: near-duplicate stacking with a "top pick", face/smile/eyes cues, pairwise-preference training, and a people/knowledge graph.

### Cited Findings
**Academic: collection summarization and photo selection**
- Ceroni et al., ICMR 2015, "To Keep or not to Keep: An Expectation-oriented Photo Selection Method for Personal Photo Collections". The method combines image-level and collection-level criteria. Tested on >18,000 images, it outperforms prior methods without manual annotations — [doi 10.1145/2671188.2749372](https://doi.org/10.1145%2F2671188.2749372)
- Ceroni's slides on the same work: 42 users and 91 collections in the user study; each user selected 20 % of each event collection "for preservation and revisiting". Findings: "Image quality as least important selection criterion"; "Personal and hidden aspects rated as highly important"; "Event coverage also highly important". Experimental dataset: 91 collections, 42 users, 18,147 photos, 20 % selected, each photo judged by its owner — [Ceroni slides (PhotoPrism mirror)](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Ceroni features: quality (blur, contrast, darkness, noise); faces (presence, position and relative size in 9 quadrants); 346 TRECVID concept detectors; collection-based features (temporal cluster/sub-event membership, cluster size, cluster quality avg/std/min/max, faces in cluster, "has near-duplicates?", near-duplicate set size). Results: "Concepts are more discriminative than quality and faces"; "Modeling collection-level information as a set of features is more effective than explicitly imposing coverage". Plugging the learned importance into coverage-based methods (cluster→iterate→select, or summary optimization) improves those methods, but the pure learned model ("Expo") "is still better or comparable". Listed future direction: user personalization — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Baselines used by Ceroni:
  - Rabbath et al. (TOMM 2011) "Cluster → Iterate → Select": temporal clustering [Cooper et al. 2005], round-robin over clusters, picking the best photo by quality+faces each round.
  - Sinha et al. (ICMR 2011) summary optimization: maximise Qual + Div + Cov (Cov = number of collection photos represented by the summary).
  — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Rabbath, Sandhaus, Boll, "Automatic creation of photo books from stories in social media", ACM TOMCCAP 7(Suppl.):27, 2011; earlier version at an ACM SIGMM workshop in 2010. Same group: "Semantic Photo Books" (SPIE 2011) and "Blog2Book" — [OFFIS](https://www.offis.de/offis/publikation/automatic-creation-of-photo-books-from-stories-in-social-media-2.html), [Crossref](https://api.crossref.org/works/10.1145%2F2037676.2037684)
- Tschiatschek, Iyer, Wei, Bilmes, NIPS 2014, "Learning Mixtures of Submodular Functions for Image Collection Summarization". Shows that many earlier summary-scoring functions are submodular. Defines coverage, likelihood and diversity components, learns the mixture weights with large-margin structured prediction, and introduces the V-ROUGE metric plus 14 image collections with human summaries — [NeurIPS](https://papers.neurips.cc/paper_files/paper/2014/hash/41321d693c015a6a92f55f29c8a76079-Abstract.html), [PDF](https://people.ece.uw.edu/bilmes/p/mypubs/sebastian2014-submod-image-sum.pdf)
- Wang, Lin, Shen, Mech, Miller, Cottrell, BMVC 2017 (Adobe/UCSD), "Recognizing and Curating Photo Albums via Event-Specific Image Importance". Uses a Siamese network for event-specific importance, a CNN plus LSTM for album event type, and iterative joint refinement. CUFED dataset: 1,883 albums, 23 event types; importance = average of 5 AMT workers' votes given the event type — [ar5iv](https://ar5iv.labs.arxiv.org/html/1707.05911), [arXiv](https://arxiv.org/abs/1707.05911)
- Kuzovkin et al., CAe 2017, "Context-aware Clustering and Assessment of Photo Collections". Photo quality is judged relative to a cluster/context and collection statistics, because overall collection quality varies with factors such as user skill. The 2019 ACM TAP follow-up, "Context in Photo Albums: Understanding and Modeling User Behavior in Clustering and Selection", adds a user study on how people group similar photos, plus hierarchical clustering — [Eurographics DL](https://diglib.eg.org/items/1e7d114f-e9d6-49a0-93c7-96d827e2b988/full), [AMiner 2019](https://www.aminer.org/pub/5d79a6fa47c8f76646d43f2f/context-in-photo-albums-understanding-and-modeling-user-behavior-in-clustering-and)
- Chang, Yu, Wang, Ashley, Finkelstein, SIGGRAPH 2016, "Automatic Triage for a Photo Series": within-series best-shot ranking (details in Q5) — [PDF](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf)
- Recent (2026) personal-album work is mostly retrieval/understanding, not curation: PhotoBench (personalized intent-driven retrieval over real albums), PAL-Bench (profile reconstruction from longitudinal albums), DeepImageSearch (agents over visual histories). I found **no 2024–2026 paper on learned photo-book selection from a user's own past books** — [PhotoBench arXiv 2603.01493](https://arxiv.org/html/2603.01493), [PAL-Bench arXiv 2606.16175](https://arxiv.org/pdf/2606.16175), [DeepImageSearch arXiv 2602.10809](https://arxiv.org/pdf/2602.10809)

**Industry**
- Google Photos "Photo Stacks" (announced Nov 2023, Android rollout Jan 2024): "automatically identify and group similar photos that were taken close together into Photo Stacks and select the top pick that best captures that moment". The user can change the top pick — [Google blog](https://blog.google/products/photos/google-photos-organization-updates-november-2023/), [Google support](https://support.google.com/photos/answer/14169846)
- Google Clips (2018):
  - Expert photographers/editors picked good segments; raters then made "over 50,000,000 pairwise comparisons on clips sampled from over 1,000 videos", because it is "much easier to choose the better of a pair than it is to specify a number".
  - A MobileNet "Image Content Model" feeds a piecewise-linear quality score, trained so the preferred clip scores higher.
  - Bonuses for familiar (recurring) faces, smiles and pets. Composition/colour/light were *not* modeled. Visually similar moments are clustered to limit redundancy.
  — [Google Research blog](https://research.google/blog/automatic-photography-with-google-clips/)
- Google Pixel 3 "Top Shot" (2018): picks alternative frames from ±1.5 s around the shutter press. Criteria reported in coverage: smiles, open eyes, lighting, emotional expressions, blur/focus. Uses a MobileNet-based SSD on device; dozens of free parameters tuned with Google Vizier; preference data from hundreds of volunteers — [Google Research blog](https://www.research.google/blog/top-shot-on-pixel-3/), [9to5Google summary](https://9to5google.com/2018/12/20/google-ai-pixel-3-top-shot/)
- Apple Photos:
  - The key photo of a Memory is influenced by the popularity of "iconic scenes" learned across iOS users with differential privacy. This has powered Memories key-photo selection since iOS 16, and Places key photos in iOS 17 — [Apple ML Research](https://pr-mlr-shield-prod.apple.com/research/scenes-differential-privacy)
  - Apple's people-recognition knowledge graph "powers the beloved Memories feature" — [Apple ML Research](https://machinelearning.apple.com/research/recognizing-people-photos)
  - A shared on-device scene-analysis backbone (16 M parameters, all heads <9.7 ms) supports Memories — [Apple ML Research](https://machinelearning.apple.com/research/on-device-scene-analysis)

### Inferences
- The learned-importance-plus-context design (Ceroni) maps directly onto this setting, which has far more labels: several years × hundreds of favorites, compared with 20 %-selection labels in 91 collections.
- Industry systems treat "near-duplicate stack → one top pick" as a separate, explicit step. That supports the two-stage design (moment selection, then best shot) recommended in Q7.
- Because owners weight personal/people aspects and coverage over pure quality, generic aesthetic scores (LAION, TOPIQ) should be **features**, not the ranking objective.

### Gaps
- I could not read the full Ceroni 2015 results table (charts only in the slides), so exact precision@k values are missing. Sinha et al. 2011 and Obrador et al. 2010 were not fetched directly.
- No public detail on how Google Photos Memories or Apple Memories rank beyond the points above. Microsoft and Meta write-ups on photo curation were not found in this pass.
- No public dataset of real photo books with their source collections was found. The user's own history is effectively a unique dataset.

## Q2: Personalized aesthetics (PIAA) and learning from a user's favorites on frozen embeddings

### Takeaway
On academic PIAA benchmarks, personalization from **10 labeled images** reaches SROCC ≈0.5–0.67 and from **100 images** ≈0.52–0.75 (FLICKR-AES). On *real personal curations* (REAL-CUR) the figures are lower, ≈0.44–0.58 (10-shot) and ≈0.56–0.62 (100-shot). A 2026 ACL-Findings study shows that **plain ridge regression on frozen foundation-model features** is roughly on par with specialized fine-tuned PIAA models.

For this project the user has *thousands* of binary labels over several years, well above the 100-shot regime. That strongly favours a simple linear/logistic probe (or small GBDT/MLP) on frozen CLIP/SigLIP embeddings plus tabular features over any fine-tuning.

### Cited Findings
- Datasets:
  - FLICKR-AES: first PIAA dataset, ~40K Flickr images, each scored by ≥5 annotators.
  - PARA: 31,220 photos, 438 users, ~25 ratings per image, with 8 aesthetic attributes and personal traits.
  - LAPIS (CVPR-W 2025): 11,723 artworks, 578 users, ~24 ratings per image.
  (from search snippets of recent PIAA papers; original dataset papers not fetched) — [arXiv 2607.15752](https://arxiv.org/html/2607.15752), [arXiv 2502.20518](https://arxiv.org/pdf/2502.20518), [LAPIS CVPRW 2025](https://openaccess.thecvf.com/content/CVPR2025W/CVEU/papers/Maerten_LAPIS_A_novel_dataset_for_personalized_image_aesthetic_assessment_CVPRW_2025_paper.pdf)
- Yun & Choo (KAIST), ECCV 2024, "Scaling Up PIAA via Task Vector Customization", built on OpenCLIP ViT-B/16 and ViT-L/14. FLICKR-AES, 37 users, average SROCC (10-shot / 100-shot):

  | Method | 10-shot | 100-shot |
  |---|---|---|
  | PAM | 0.513 | 0.524 |
  | PA-IAA | 0.543 | 0.639 |
  | BLG-PIAA | 0.561 | 0.669 |
  | PIAA-SOA | 0.618 | 0.691 |
  | TAPP-PIAA | 0.591 | 0.685 |
  | MTCL | 0.667 | 0.737 |
  | Ours | 0.668 | 0.748 |

  — [arXiv 2407.07176](https://arxiv.org/pdf/2407.07176)
- Same paper, cross-database on **REAL-CUR** (real personal curations), SROCC 10-shot / 100-shot:

  | Method | 10-shot | 100-shot |
  |---|---|---|
  | PA-IAA | 0.443 | 0.562 |
  | BLG-PIAA | 0.448 | 0.578 |
  | MTCL | 0.495 | 0.599 |
  | Ours | 0.577 | 0.621 |

  — [arXiv 2407.07176](https://arxiv.org/pdf/2407.07176)
- Same paper: when the zero-shot SROCC of all base models is ≈0 for a user, the method can fail; only 1 of 73 cases had SROCC <0.2 — [arXiv 2407.07176](https://arxiv.org/pdf/2407.07176)
- Ryu & Yanaka, arXiv April 2026 (ACL 2026 Findings), "What Do Vision-Language Models Encode for PIAA?":
  - Method: StandardScaler + RidgeCV on frozen hidden states of Qwen3-VL / Gemma 3; 200 users per dataset; 10- or 100-shot support sets; 50 test images.
  - 100-shot Spearman ρ: PARA ≈0.59–0.61; LAPIS ≈0.57.
  - Fine-tuned SOTA PIAA-ICI in-domain on PARA: 0.620 (on par). Cross-domain on LAPIS, PIAA-ICI drops to 0.206 while the ridge stays at 0.568.
  - Text-output baselines (few-shot prompting, LoRA) are worse.
  - DINOv3 features give the lowest aesthetic-attribute correlations (AADB overall 0.666 vs 0.727 for Qwen3-VL 4B).
  — [arXiv 2604.11374 HTML](https://arxiv.org/html/2604.11374v1), [abs](https://arxiv.org/abs/2604.11374)
- 2026 MLLM-based PIAA (PRAC, arXiv 2607.15752) reports gains under 10-shot and 100-shot protocols on PARA, FLICKR-AES, REAL-CUR and AADB (search snippet only; full text unavailable, HTTP 500) — [arXiv 2607.15752](https://arxiv.org/pdf/2607.15752)
- Practical hobby example ("Train a Personal Image Scoring Model"):
  - Setup: UForm 768-d embeddings; kept=1 vs deleted=0; ~5,000 positives vs 20,000+ negatives (~1:4); an MLP trained with BCE.
  - CPU cost: embedding ~8,000 images on CPU took ~30 min.
  - Lessons: wrong labels surface when inspecting confident errors; leakage checking needs **embedding-similarity near-duplicate detection**, not only file hashes; managing a stateful embedding store is the main operational pain.
  - Gap: no held-out accuracy/AUC was reported.
  — [ahxxm blog](https://ahxxm.github.io/179.moew/)
- Pairwise vs absolute labels: Google Clips found raters more consistent when choosing between two items than when giving scores, and trained the scorer on 50 M pairwise comparisons — [Google Research blog](https://research.google/blog/automatic-photography-with-google-clips/)

### Inferences
- **Classification vs ranking:** with binary favorites and thousands of positives, a calibrated logistic regression (class_weight="balanced" or prior-corrected) on [L2-normalized SigLIP/CLIP embedding ‖ quality scores ‖ face/people features ‖ time/GPS/context features] is the strongest-per-effort baseline. Pairwise/listwise learning-to-rank adds most value **within** a moment or event (Q5), where the labels are naturally comparative.
- **Expected numbers:** PIAA SROCCs (0.5–0.75) measure regression on 1–5 ratings and are not directly comparable to recall@K on binary favorites. They indicate that personal taste is only partly predictable from images. The REAL-CUR numbers (≈0.6 at 100-shot) are the closest analogue to "a private user's own album".
- **Embedding choice:** the 2026 probing study suggests vision-language-trained features (CLIP/SigLIP/VLM) carry more aesthetic signal than self-supervised DINO features. DINO is still useful for near-duplicate detection (instance-level similarity). This is an inference from the probing result, not a direct test on personal favorites.
- **How many labels are needed:** the literature shows usable personalization from 10–100 rated images. For binary "in the book or not" labels, a few hundred positives per year × 3+ years should be ample for a linear probe. Extra years mostly help with taste drift and event-level statistics.

### Gaps
- No published study evaluates linear probes on CLIP/SigLIP for **binary "photo-book favorite" labels** in personal collections. Recall/AUC numbers for that exact task were not found.
- PRAC (2026) and CABRIA (Sci. Rep. 2026) numbers could not be verified (full texts not retrieved).
- The LAION "improved aesthetic predictor" (MLP on CLIP ViT-L/14) is widely used as a feature, but its page was not fetched in this session.

## Q3: Label noise and structure — PU learning, near-duplicate siblings, imbalance, taste drift, leakage-free evaluation

### Takeaway
Non-favorites are **unlabeled, not negative**, which makes this a positive-unlabeled (PU) problem. Under the classic SCAR assumption the "favorite vs rest" classifier differs from the true positive-class probability only by a constant factor, so **the ranking is unchanged**. For a top-K recommender a plain weighted logistic regression is therefore already PU-correct.

The real violations of SCAR are structural:
- the per-event budget ("fine but didn't fit");
- near-duplicate siblings of chosen photos.

These are best handled by context features and by grouping/evaluation design, not by exotic PU losses. Evaluation must be split by **year** (forward-chaining), never randomly, because bursts leak across random splits.

### Cited Findings
- Elkan & Noto (KDD 2008) assume labeled positives are a random subset of all positives (SCAR), with constant label frequency c = Pr(s=1|y=1). A classifier for "labeled vs unlabeled" converts to the true-class probability by dividing its output by c — [Elkan & Noto 2008 PDF](https://members.cbio.mines-paristech.fr/~jvert/svn/bibli/local/Elkan2008Learning.pdf), [Bekker & Davis survey](https://arxiv.org/pdf/1811.04820)
- Bekker et al. (2018) argue SCAR is often too strong and propose SAR ("Selected At Random"), where the labeling probability depends on the example's attributes — [arXiv 1808.08755](https://arxiv.org/pdf/1808.08755)
- Chang et al. 2016 built series of near-duplicates (SIFT matching, colour-histogram EMD, same people via face identity, ≤8 images per series). Their labels are **within-series pairwise preferences** (98,780 MTurk responses), not absolute good/bad — [Chang 2016 PDF](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf)
- Ceroni's model uses "has near-duplicates?", near-duplicate set size and cluster statistics as features. It found that encoding collection context as features beats hard coverage constraints — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- The hobby classifier post warns that near-duplicates must be removed via embedding similarity to avoid train/test leakage, even after exact-hash deduplication — [ahxxm blog](https://ahxxm.github.io/179.moew/)

### Inferences
- **Why plain logistic regression is fine for ranking:** under SCAR, p(y=1|x) = p(s=1|x)/c is a monotone transform, so top-K order is unchanged. PU corrections (nnPU, c-estimation) matter only for calibrated probabilities, e.g. to decide *how many* to propose, not for the order.
- **The SAR part is the event budget.** Whether a fine photo is chosen depends on how many other good photos the same event has. Mitigations:
  - add context features (event size, the photo's score rank within its event and within its burst, number of photos that day; Ceroni-style);
  - or train a two-level model: P(moment chosen | moment features, event context), then P(this shot | moment chosen).
- **Near-duplicate siblings (recommended handling):** cluster bursts/near-duplicates into "moments", e.g. same day, Δt < 30–120 s and embedding cosine above a threshold tuned on the data.
  - Moment-level model: label a moment positive if any member is a favorite, with moment features = max/mean over members or the best member.
  - Shot-level model: train only on moments that contain a favorite, using pairwise labels favorite > sibling.
  - Exclude siblings from the negative set of the global model. Otherwise it learns "near-identical photo = bad", which is pure noise.
  - These thresholds are inferred heuristics to be tuned; no source gives values for smartphone libraries.
- **Class imbalance (2–5 %):** use class weights or simply rank. Evaluate with ranking metrics (AP, recall@K), not accuracy. Avoid naive undersampling within bursts.
- **Taste drift:** use forward-chaining (train on years < Y, test on Y) and compare against leave-one-year-out. Try exponential sample-weight decay for older years (half-life 2–3 years as a starting point). Re-fit each year once the new book is done.
- **Leakage:** split by year, or at least by event. Compute moment clusters before splitting. Make sure the same trip spanning New Year's Eve does not straddle train/test.

### Gaps
- No paper found that applies PU learning explicitly to personal photo favorites or photo books.
- No empirical study of taste drift over years in personal photo selection was found.

## Q4: Diversity and coverage under a budget — events, MMR/DPP/submodular selection, budget allocation, people coverage

### Takeaway
Use a **two-level selection**:
1. Segment the year into events (adaptive time gaps plus GPS), then allocate the 200–500 slots across events with a rule **learned from the user's past books**. Past books reveal the favorites-per-event versus event-size curve, which is very likely sublinear (inference).
2. Within each event, greedily maximise a monotone submodular objective: learned personal quality + facility-location coverage, with at most one item per near-duplicate moment, plus soft people-coverage constraints.

MMR is the simplest correct baseline. A fast greedy DPP and apricot's facility location are ready-made CPU-friendly alternatives. Ceroni's evidence warns that hard coverage rules can be worse than a well-featured importance model, so diversity weights should be tuned on past years.

### Cited Findings
- **Event segmentation:**
  - PhotoTOC (Platt, Czerwinski, Field, Microsoft Research 2002/2003) clusters by creation time with an **adaptive gap** criterion: a boundary is an unusually long gap compared with the local average gap, computed on a log scale. Earlier Kodak work by Loui et al. used a fixed threshold. Very large time clusters trigger a fallback to colour-based clustering — [MSR TR-2002-17](https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf), [MSR page](https://www.microsoft.com/en-us/research/?p=151619)
  - Cooper, Foote, Girgensohn, Wilcox, "Temporal event clustering for digital photo collections" (ACM MM 2003; ACM TOMCCAP 2005): similarity-based clustering by time and content at multiple temporal scales — [Crossref](https://api.crossref.org/works/10.1145%2F1083314.1083317)
- **Coverage-based selection baselines** (Rabbath 2011 cluster→round-robin; Sinha 2011 Qual+Div+Cov optimisation) were outperformed by a learned importance model that has collection context as features. Feeding learned importance into these coverage methods improved them — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- **Submodular summarization:** coverage, diversity and likelihood components, with mixture weights learned from human summaries via large-margin structured prediction (Tschiatschek et al. NIPS 2014) — [NeurIPS](https://papers.neurips.cc/paper_files/paper/2014/hash/41321d693c015a6a92f55f29c8a76079-Abstract.html)
- **apricot** (Schreiber, Bilmes, Noble, JMLR 2020; `pip install apricot-select`): submodular selection in Python with scikit-learn-style selectors. Facility location needs memory quadratic in n (sparse similarity matrices supported); feature-based functions scale to millions; lazy greedy + numba — [JMLR](https://jmlr.org/papers/v21/19-467.html), [arXiv 1906.03543](https://arxiv.org/abs/1906.03543)
- **DPP:** Chen, Zhang, Zhou, NeurIPS 2018, "Fast Greedy MAP Inference for DPP to Improve Recommendation Diversity". Exact greedy MAP with greatly reduced complexity (reviewers: O(M³) vs O(M⁵) naive), a better relevance–diversity trade-off, and a sliding-window variant for diversity only among nearby items — [arXiv 1709.05135](https://arxiv.org/pdf/1709.05135), [NeurIPS poster](https://nips.cc/virtual/2018/poster/11548)
- **What owners value:** event coverage is rated "highly important" by owners selecting from their own collections — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Google Clips limits redundancy by clustering visually similar moments and keeping the best, least redundant ones — [Google Research blog](https://research.google/blog/automatic-photography-with-google-clips/)

### Inferences
- **Event segmentation recipe:** sort by EXIF time (fix timezone/camera clock issues first). Use PhotoTOC-style adaptive gaps: split where log(gap) exceeds the local mean of log-gaps over a ±k window by a margin. Add hard splits on large GPS jumps (e.g. >20–50 km) and on day changes when at home. Merge multi-day trips into "super-events" (consecutive days far from home). All thresholds are to be tuned so that past favorites' events look plausible.
- **Budget allocation, learned from history:** for each past event e, compute n_e (photos) and f_e (favorites). Fit f_e ≈ a · n_e^β (log-log regression). Add covariates such as "away from home", "distinct people count" and "mean predicted score", or use a Poisson GLM. Then scale predictions to the target total K. β≈1 means proportional, β≈0.5 square root, β≈0 equal per event. The data decides.
  - Alternative without explicit allocation: a global greedy with a concave-over-modular per-event term, e.g. Σ_e √(Σ_{i∈S∩e} w_i), which yields diminishing returns per event automatically. This is a standard submodular construction.
  - Guarantee a minimum of one photo for every event whose best moment score exceeds a threshold.
- **Within-event selection:**
  - MMR: pick argmax_i [λ·ŝ_i − (1−λ)·max_{j∈S} sim(i,j)].
  - Or facility location + modular quality: F(S) = Σ_i ŝ_i·[i∈S] + γ·Σ_{v∈event} max_{j∈S} sim(v,j).
  - Hard constraint: at most one photo per near-duplicate moment unless the second has a very different embedding. Tune λ/γ by maximising moment-recall@K on held-out years.
- **People coverage:** from face clustering, build per-person counts in past books (e.g. the share of book photos containing each family member). Add a saturating coverage term per key person, Σ_p min(c_p, |S ∩ photos_p|), or a quota check after greedy selection. This stays submodular and greedy-friendly.
- **DPP vs submodular vs MMR:** at the per-event scale (tens to hundreds of photos) all are cheap on CPU. MMR or facility location is easier to tune and explain. A DPP with kernel L_ij = q_i·sim_ij·q_j is an elegant single-knob alternative (q_i = exp(α·ŝ_i)).

### Gaps
- No published study learns per-event photo-book budgets from a user's past books. The allocation rule above is an inference.
- No published comparison of MMR vs DPP vs facility location specifically for personal photo books was found.

## Q5: Burst/near-duplicate grouping and best-shot selection within a group

### Takeaway
Best-shot selection within a series is a well-studied **pairwise preference** problem. Crowd preferences predict owners' choices in about 65 % of series. The best 2016 Siamese CNN reached 73 % pairwise accuracy on reasonably consistent pairs, against 57 % for the best prior model; a 2022 graph method reached ~75 % on a re-split.

The user's history yields exactly this kind of label for free: favorite > non-favorite sibling in the same moment. A small pairwise logistic model on feature differences is the natural, CPU-cheap implementation. Google Photo Stacks productizes the same "group + top pick" step.

### Cited Findings
- Chang et al., SIGGRAPH 2016 (Princeton/Adobe), "Automatic Triage for a Photo Series":
  - Data: 15,545 unedited personal photos in 5,953 series; 98,780 MTurk pairwise responses; ⌈20/n⌉ responses per pair for a series of n photos; split 4,560/195/967 series (train/val/test).
  - Best model: VGG-based Siamese network, predicting human preference **73 %** of the time on pairs with ≥70 % human agreement, vs **57 %** for the best prior method (Khosla et al. 2015 memorability).
  - Owner check: in **358 of 551** series from 10 album owners (≈65 %), the owners chose the same photo as the MTurk majority. In 69.5 % of the disagreeing series, MTurk raters were themselves inconsistent.
  - What raters cite: rejections for blur, dark lighting, washed colours, distracting fore/backgrounds; preferences for sharper, closer, brighter photos and wide-angle shots.
  - Hand features used: face position/area/angle/smile/eye openness, CIELAB colour histograms, saliency-based composition, CORNIA clarity, plus ImageNet CNN features.
  — [Chang 2016 PDF](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf)
- SPS-MVG (2022, multi-view graph learning) re-split the Chang dataset: about 72.3 % pairwise accuracy for VGG-16 and 74.7 % for its own model (not directly comparable to 2016) — [arXiv 2203.09736](https://arxiv.org/pdf/2203.09736)
- Google Photo Stacks groups "nearly identical photos of the same subject that were taken together within a short time frame" and selects a "top pick" (user-overridable) — [Google support](https://support.google.com/photos/answer/14169846), [Google blog](https://blog.google/products/photos/google-photos-organization-updates-november-2023/)
- Top Shot uses smiles, open eyes, lighting, emotional expressions and blur cues; parameters were tuned on human preferences — [9to5Google](https://9to5google.com/2018/12/20/google-ai-pixel-3-top-shot/), [Google Research blog](https://www.research.google/blog/top-shot-on-pixel-3/)

### Inferences
- **Grouping:** connect photos with Δt below a threshold (e.g. ≤60–120 s; Live Photos/bursts share IDs) **and** cosine similarity above a threshold on DINO/SigLIP embeddings (DINO tends to be better for instance-level near-duplicates). Take connected components, capped in size (Chang capped series at 8, splitting larger ones with k-means). Optionally require the same face-identity set, as Chang did.
- **Learned within-moment ranker:** for every moment containing ≥1 favorite and ≥1 non-favorite, create pairs (fav, sibling).
  - Model: logistic regression on x_fav − x_sib (RankNet-style) using quality scores, face attributes (eyes open, smile, face size/sharpness for key people), exposure/blur and an embedding difference projected by PCA.
  - Expected accuracy: Chang's 65 % owner/crowd agreement and the ~73 % model accuracy suggest a realistic ceiling of roughly 70–80 % (inference).
  - Ties: when the favorite set contains 2+ photos of one moment, treat them as equally preferred.
- **Moment recall** (Q6) decouples "did we find the moment" from "did we pick the same frame", which matters because frame choice is intrinsically noisy (≈35 % owner/crowd disagreement).

### Gaps
- The exact accuracy of owner-specific (personalized) within-series rankers is not reported in the sources found.
- No source gives validated Δt/cosine thresholds for smartphone near-duplicate grouping.

## Q6: Evaluating against past photo books — metrics and expected performance

### Takeaway
Use **forward-chaining by year** and report:
- recall@K and precision@K (K=200/500);
- AP/NDCG;
- **moment-recall@K** (a hit if any sibling of a favorite is proposed);
- **event recall** (share of book events with ≥1 proposal);
- per-event budget error and people coverage.

The closest published benchmark (CUFED event albums, crowd importance labels) shows precision at the top 5 % of about 0.18–0.21, against 0.044 random (≈4–5× lift), and about 0.40–0.41 at the top 20 % (vs 0.19). Real personal selection is harder and noisier (owner vs crowd disagreement ≈35 % even within bursts). With moment-level matching and a K larger than the true book size, substantially higher recall is plausible, but this must be measured.

### Cited Findings
- **CUFED / ML-CUFED** (Wang et al. BMVC 2017), metrics MAP@t% and P@t% for t = 5…30 % of each album:
  - P@5%: random 0.044, event-agnostic CNN 0.178, proposed 0.205, ground-truth-event upper bound 0.205.
  - P@10%: 0.090 / 0.281 / 0.300 / 0.311.
  - P@20%: 0.193 / 0.404 / 0.413 / 0.428.
  - MAP@20%: random 0.256, proposed 0.470.
  — [ar5iv 1707.05911](https://ar5iv.labs.arxiv.org/html/1707.05911)
- Ceroni et al. evaluate precision at different k (selection ratios), with owner-chosen 20 % as ground truth, and report statistically significant gains over clustering and summary-optimisation baselines (numbers only in chart form) — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Tschiatschek et al. propose **V-ROUGE**, an automatic ROUGE-like summary metric for image collections against human reference summaries — [NeurIPS 2014](https://papers.neurips.cc/paper_files/paper/2014/hash/41321d693c015a6a92f55f29c8a76079-Abstract.html)
- Chang et al.'s benchmark uses log-likelihood and pairwise accuracy, and evaluates accuracy only on pairs with ≥70 % human agreement because low-agreement pairs are essentially noise — [Chang 2016 PDF](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf)
- PIAA work evaluates personalization by averaging SROCC per user over 10 random support sets, because results vary with the chosen few-shot set — [arXiv 2407.07176](https://arxiv.org/pdf/2407.07176)

### Inferences
- **Protocol:** for each test year Y (with ≥2 earlier years for training), train on years < Y, run the full pipeline with K ∈ {200, 300, 500}, and compare with Y's favorites. Also report leave-one-year-out as an upper-bound reference. Pre-compute moments and events on the full year before evaluation.
- **Metrics (definitions):**
  - recall@K = |favorites ∩ proposed| / |favorites|; precision@K likewise.
  - moment-recall@K = share of favorite moments with ≥1 proposed member.
  - event recall = share of events with ≥1 favorite that get ≥1 proposal.
  - budget fidelity = L1 or JS divergence between proposed and actual per-event counts.
  - people coverage = per-person ratio of proposed vs actual appearances.
  - NDCG@K / AP on the ranked list before diversification shows whether the scorer alone is good.
  - Report the diversity effect as the delta of moment-recall and event recall between "scorer top-K" and "diversified top-K".
- **Baselines to beat:** random; uniform-in-time sampling; generic aesthetic/quality top-K; quality + MMR (no personal model); personal model without diversity.
- **Rough expectation (inference, not from a source):**
  - The user's K/N ratio (200–500 out of 6,000–12,000 ≈ 2–8 %) corresponds to the CUFED t≈5 % regime, where a supervised CNN reached P≈0.2. An exact-photo precision@K of ~0.2–0.4 would be a reasonable first target.
  - If K ≈ 1.5–2× the book size, recall of exact photos might be ~30–60 % and moment-recall noticeably higher. These ranges must be validated on the user's data; no comparable published number exists for binary photo-book favorites.
- **Human-in-the-loop reality check:** since the tool *proposes* candidates, the main KPI is moment-recall@K at a K the user is willing to review (e.g. 500). Precision mainly affects review time.

### Gaps
- No public benchmark reports recall@K of automatic selection against **real printed photo books**.
- Exact Ceroni precision@k values are not available from the sources fetched.

## Q7: Recommended recipe (Python, CPU, hobby scale)

### Takeaway
Two-stage pipeline:
1. A **frozen-embedding personal scorer**: logistic regression or LightGBM over SigLIP/CLIP embedding + quality + faces/people + time/GPS + Ceroni-style context features.
2. **Moment grouping and a pairwise best-shot ranker**.

Then event segmentation, **budget allocation learned from past books**, and greedy **MMR / facility-location** selection with people-coverage terms, evaluated by forward-chaining per year on moment-recall@K and event recall. Each component is backed by the cited evidence above; the specific combination and parameter suggestions are inferences.

### Cited Findings
- Simple linear (ridge) models on frozen VLM features match fine-tuned PIAA in-domain and generalize better cross-domain — [arXiv 2604.11374](https://arxiv.org/html/2604.11374v1)
- Collection-context features beat hard coverage constraints; concept/semantic features beat pure quality and face features — [Ceroni slides](https://dl.photoprism.app/assets/slides/Personal%20Photo%20Management%20and%20Preservation.pdf)
- Pairwise preference training is effective and natural for within-burst choice — [Chang 2016](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf), [Google Clips](https://research.google/blog/automatic-photography-with-google-clips/)
- Ready-made selection libraries/algorithms: apricot (facility location, lazy greedy) — [JMLR 2020](https://jmlr.org/papers/v21/19-467.html); fast greedy DPP — [arXiv 1709.05135](https://arxiv.org/pdf/1709.05135)
- Adaptive time-gap event clustering — [PhotoTOC TR](https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf)
- Under SCAR, a positive-vs-unlabeled classifier is a rescaled true-class classifier (same ranking) — [Elkan & Noto 2008](https://members.cbio.mines-paristech.fr/~jvert/svn/bibli/local/Elkan2008Learning.pdf)
- CPU embedding cost data point: ~8,000 images in ~30 min with a CLIP-like model on CPU — [ahxxm blog](https://ahxxm.github.io/179.moew/)

### Inferences (the concrete recipe)
1. **Ingest:** read EXIF (time, GPS, camera/front-camera, Live Photo/burst IDs) and the Nextcloud favorite flag. Drop screenshots, documents and memes via a zero-shot CLIP text prompt, or a small classifier trained on them.
2. **Features per photo (cached in Parquet/SQLite, computed once):**
   - SigLIP(2)/CLIP image embedding (L2-normalized), plus optionally DINOv2/v3 for near-duplicates.
   - Quality/aesthetic: TOPIQ/MUSIQ/LAION aesthetic, blur/exposure.
   - Faces: count, largest-face area, eyes-open/smile of the main faces, identities of top-N people (one-hot), "contains child/partner".
   - Time: hour, weekday, is-holiday.
   - GPS: distance from home, novelty of the place, country change.
   - Context features: event size, rank of the photo's score within its event and moment, moment size, photos that day.
3. **Moments:** connected components over (Δt ≤ ~90 s AND cosine ≥ tuned threshold). **Events:** adaptive log-gap segmentation plus GPS jumps; multi-day trips merged.
4. **Global scorer:**
   - Training data: moment-level or shot-level with siblings of favorites excluded from the negatives.
   - Model: logistic regression (C tuned, class_weight balanced) on [embedding PCA-256 ‖ tabular features]. Compare with LightGBM on [PCA-64 ‖ tabular].
   - Recency sample weights. Calibrate with Platt scaling on the most recent training year.
5. **Within-moment ranker:** pairwise logistic regression on feature differences (fav − sibling); pick the top shot per moment.
6. **Budget:** fit log f_e = log a + β·log n_e (+ covariates) on past events; scale to K; floor of 1 for events whose best moment score ≥ τ; cap per event.
7. **Selection per event:** greedy MMR or quality + facility location (apricot, or 30 lines of NumPy). Constraint: ≤1 per moment by default. After the pass, a people-coverage pass adds the best photos of under-represented key people until their share in past books is approached.
8. **Evaluation:** forward-chaining by year; recall@K, precision@K, moment-recall@K, event recall, budget fidelity, people coverage. Ablations: no personal model, no diversity, no budget learning. Tune λ/γ/β on the year before the test year, never on the test year.
9. **Operation:** export the proposals as a Nextcloud tag/album (e.g. "Fotobuch-Kandidaten 2026"). The user's final picks become next year's training labels. Re-fit yearly.

### Gaps
- Exact parameter values (Δt, cosine thresholds, λ, β) have no published defaults for smartphone libraries and must be tuned on the user's data.
- CPU throughput for SigLIP2 or TOPIQ on 10k images was not measured in the sources found. The only data point is ~8,000 images in ~30 min with UForm.
