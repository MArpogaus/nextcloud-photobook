# ML models and libraries for scoring and grouping personal photos on CPU (excluding digiKam), status December 2026

Scope: annual batch job on a private home server (x86-64, 3–4 cores, a few GB RAM, no GPU) that proposes 200–500 photo-book candidates from 6,000–12,000 photos (1024 px previews). Earlier photo-book photos are Nextcloud favorites and serve as labels.

**About "own measurement" entries:** Several numbers below were measured in this research session (2026-12-12) in a Linux sandbox. Setup: 4 vCPU "Intel Xeon @ 2.30GHz" with AVX-512/AVX512-VNNI/AMX flags (a server-class CPU), PyTorch 2.15.0+cpu, open_clip 4.3.0, timm 1.0.32, mediapipe 1.4.0, pyiqa (latest from PyPI), llama-cpp-python 0.3.38 (built from source with GGML_NATIVE). **3 threads** were used throughout to match the target. Embedding backbones were timed with random weights, which gives the same FLOPs and the same latency as trained weights. Batch size was 8 (2 for large models). Input was 224 px unless noted. These are single-run figures, not repeated statistically. **Estimate:** a typical home-server CPU without AVX-512 (e.g. Intel N100/N305, older Core i3/i5, Ryzen embedded) will probably be about 1.5–3× slower. That factor is not measured. Scripts are in the session scratchpad (`/tmp/claude-0/s/407111726241/scratchpad/scripts/`), which may be cleared later.

## Key question 1: image quality and aesthetics (pyiqa, TOPIQ, MUSIQ, LIQE, CLIP-IQA, MANIQA, NIMA, LAION aesthetic, aesthetic-predictor-v2.5, Q-Align and 2025–26 VLM-IQA). Which run acceptably on CPU? Licenses? Biases?

### Takeaway
pyiqa (IQA-PyTorch) is the one actively maintained hub: v0.1.17 shipped on 2026-11-28, and 2026 brought several model additions. Its code is now under the **PolyForm Noncommercial 1.0.0** license, which fits private use but is not OSI open source. Measured with 3 threads on about 1024×768 inputs: CNN/ViT-based metrics (TOPIQ, MUSIQ, NIMA, CLIP-IQA+, LIQE) take 0.3–2 s per image on CPU. MANIQA and TReS take 13–30 s. Q-Align-class 7–8B VLM scorers are GPU-only in practice. The best CPU-viable aesthetic score is TOPIQ-IAA (AVA SRCC 0.791 vs. NIMA 0.713 and LAION-aes 0.665). The best CPU-viable technical scores are TOPIQ-NR and MUSIQ-KonIQ (KonIQ SRCC 0.93 / 0.87; SPAQ smartphone set 0.87). LAION-type aesthetic predictors have a documented bias toward landscapes, cityscapes and realistic portraits.

### Cited Findings

**pyiqa / IQA-PyTorch: maintenance and license**
- PyPI releases: 0.1.17 (Nov 28, 2026), 0.1.16 (Jul 8, 2026), 0.1.15/0.1.15.post2 (Mar 18, 2026), 0.1.14.1 (Jun 23, 2025), 0.1.13 (Oct 19, 2024). Python ≥3.10. — [PyPI pyiqa](https://pypi.org/project/pyiqa/#history)
- The README news lists 2026 activity. Dec 2026: FR metrics `nova`. Nov 2026: CPU runtime cut by 47–52% for MAD, NRQM and VIF. Oct 2026: `jld` on DINOv2-S. Jun 2026: `qrealign` (Q-ReAlign, Qwen3.5-VL backbone, 0.8B/4B/9B, needs transformers ≥5.0). May 2026: `fgresq`. — [IQA-PyTorch README](https://github.com/chaofengc/IQA-PyTorch)
- The changelog lists 2025 additions: `qualiclip`/`qualiclip+` (Jan 2025), `sfid` (Jun 2025), `afine` (Sep 2025), `maclip` and `dmm` (Dec 2025). — [history_changelog.md](https://github.com/chaofengc/IQA-PyTorch/blob/main/docs/history_changelog.md)
- License: "This work is licensed under the PolyForm Noncommercial License 1.0.0 … and the NTU S-Lab License for applicable components." PyPI shows the license as PolyForm-Noncommercial-1.0.0. — [IQA-PyTorch README](https://github.com/chaofengc/IQA-PyTorch), [PyPI](https://pypi.org/project/pyiqa/#history)
- The NTU S-Lab License permits use only "for non-commercial purpose"; for commercial use, "please contact the contributor(s)". — [LICENSE-S-Lab](https://github.com/chaofengc/IQA-PyTorch/blob/main/LICENSE-S-Lab)
- pyiqa states it collects datasets "only … for academic, research, and educational purposes". Weights trained on KonIQ, AVA, SPAQ and similar sets inherit dataset terms. No separate weight license is stated. — [IQA-PyTorch README](https://github.com/chaofengc/IQA-PyTorch)
- Model variants (ModelCard): `musiq` (KonIQ default), `musiq-spaq`, `musiq-paq2piq`, `musiq-ava`; `topiq_nr` (KonIQ), `topiq_nr-flive`, `topiq_nr-spaq`, `topiq_nr-face` (GFIQA/GCFIQA faces); `topiq_iaa`, `topiq_iaa_res50` (AVA); `clipiqa`, `clipiqa+` (RN50 default), `clipiqa+_vitL14_512`; `liqe`, `liqe_mix`; `arniqa*`; `qualiclip*`; `maniqa` (KonIQ), `maniqa-kadid`, `maniqa-pipal`; `nima`, `nima-vgg16-ava`, `nima-koniq`, `nima-spaq`; `laion_aes`; `qalign` (quality/aesthetic task); `qrealign(-lite/-pro)`. — [ModelCard.md](https://github.com/chaofengc/IQA-PyTorch/blob/main/docs/ModelCard.md), [Efficiency_benchmark.csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/Efficiency_benchmark.csv)

**Accuracy (pyiqa's own re-evaluation, PLCC/SRCC; KonIQ numbers are in-domain for KonIQ-trained models)**

| Metric | KonIQ-10k | SPAQ (smartphone) | LIVE-C | FLIVE | Source |
|---|---|---|---|---|---|
| topiq_nr | 0.944 / 0.930 | 0.874 / 0.870 | 0.826 / 0.811 | 0.629 / 0.582 | [NR csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/NR_benchmark_results.csv) |
| musiq (KonIQ) | 0.896 / 0.865 | 0.863 / 0.868 | 0.830 / 0.789 | 0.513 / 0.498 | same |
| maniqa | 0.913 / 0.893 | 0.814 / 0.817 | 0.826 / 0.840 | 0.442 / 0.449 | same |
| clipiqa+ (RN50_512) | 0.901 / 0.885 | – | 0.818 / 0.818 | 0.577 / 0.565 | same |
| clipiqa (zero-shot) | 0.721 / 0.657 | – | 0.688 / 0.696 | 0.503 / 0.467 | same |
| dbcnn | 0.920 / 0.903 | 0.855 / 0.847 | 0.774 / 0.756 | – | same |
| qalign (7B) | koniq10k-1024: 0.951 / 0.941 | – | 0.894 / 0.881 | – | same |
| nima (as NR) | 0.716 / 0.666 | 0.515 / 0.520 | – | – | same |
| brisque | 0.211 / 0.230 | 0.533 / 0.526 | 0.351 / 0.313 | – | same |
| niqe | 0.316 / 0.377 | 0.669 / 0.693 | 0.480 / 0.451 | – | same |

| Aesthetic metric (AVA test) | PLCC / SRCC | Source |
|---|---|---|
| qalign (7B) | 0.819 / 0.822 | [IAA csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/IAA_benchmark_results.csv) |
| topiq_iaa (Swin backbone) | 0.790 / 0.791 | same |
| topiq_iaa_res50 | 0.737 / 0.736 | same |
| nima (InceptionResNetV2) | 0.717 / 0.713 | same |
| laion_aes (CLIP ViT-L/14 + MLP) | 0.666 / 0.665 | same |
| nima-vgg16-ava | 0.662 / 0.657 | same |
| clipiqa (zero-shot) | 0.358 / 0.338 | same |

**CPU latency (s/image)**

pyiqa's efficiency benchmark averages over 1080×800 inputs. Thread counts are not given. Own measurements used 1024×768 random input, 3 threads, Xeon sandbox. Sources: [Efficiency_benchmark.csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/Efficiency_benchmark.csv) and own measurement.

| Metric | pyiqa: Xeon E-6150 | pyiqa: M2 | pyiqa: i7-13700K* | Own, 3 threads |
|---|---|---|---|---|
| nima | 0.166 | 0.134 | 0.239 | 0.272 |
| liqe / liqe_mix | 0.372 / 0.370 | 0.28 / 0.35 | 1.13 / 1.14 | liqe_mix was OOM-killed in the sandbox at 1024×768; cause unclear |
| topiq_iaa | 0.425 | 0.374 | 1.086 | 0.838 |
| topiq_iaa_res50 | 0.246 | 0.243 | 0.553 | – |
| laion_aes | 0.456 | 0.397 | 1.255 | 0.935 |
| musiq / musiq-ava | 0.607 / 0.602 | 0.84 / 0.93 | 1.74 / 1.66 | 0.849 / 1.086 |
| arniqa | 0.759 | 0.640 | 1.918 | 1.581 |
| clipiqa / clipiqa+ | 0.989 / 0.858 | 0.80 / 0.70 | 2.53 / 2.18 | clipiqa+: 1.473 |
| topiq_nr | 1.116 | 1.003 | 2.783 | 1.983 |
| dbcnn | 1.529 | 1.849 | 5.27 | – |
| qualiclip+ | – | – | 2.715 | 1.605 |
| maniqa | 13.05 | 10.41 | 54.77 | – |
| clipiqa+_vitL14_512 | 15.18 | 9.97 | 44.03 | – |
| tres | 29.2 | 10.8 | 67.2 | – |
| qalign / qalign_8bit / qalign_4bit | excluded from CPU runs; GPU memory 15.4 / 8.2 / 5.0 GB (V100) | | | – |
| qrealign (all sizes) | CPU run failed: "Triton does not support CPU tensor" (i7); GPU memory 2.6 GB (mini) to 18 GB (pro) | | | – |

\*The i7-13700K column is slower than the older Xeon for most metrics, so it was probably run with a different thread setting. The CSV does not explain this.

**TOPIQ, MUSIQ, LIQE, CLIP-IQA, NIMA, Charm: origins and licenses**
- TOPIQ (Aug 2023, by the pyiqa author) has variants for FR, NR and IAA on a ResNet50 backbone. It is only available through pyiqa, so the PolyForm NC / S-Lab terms apply. — [history_changelog.md](https://github.com/chaofengc/IQA-PyTorch/blob/main/docs/history_changelog.md), [README](https://github.com/chaofengc/IQA-PyTorch)
- MUSIQ (Google) checkpoints exist for AVA, KonIQ, PaQ2PiQ and SPAQ. The MUSIQ subpage states no license ("This is not an official Google product"). — [google-research/musiq](https://github.com/google-research/google-research/tree/master/musiq)
- LIQE (CVPR 2023, CLIP-based) is under the MIT license. — [LIQE GitHub](https://github.com/zwx8981/LIQE)
- CLIP-IQA (IceClear) is licensed under "NTU S-Lab License 1.0", which is non-commercial per the S-Lab license text above. — [CLIP-IQA GitHub](https://github.com/IceClear/CLIP-IQA), [LICENSE-S-Lab](https://github.com/chaofengc/IQA-PyTorch/blob/main/LICENSE-S-Lab)
- NIMA by idealo (MobileNet, Apache-2.0) ships aesthetic (AVA) and technical (TID2013) models. Reported AVA SRCC is about 0.61 (README table "0.071 | 0.626 | 0.609"). A LiteRT (TFLite FP16) port exists at litert-community/NIMA-LiteRT. **No ONNX port of the idealo NIMA was found.** — [idealo README](https://raw.githubusercontent.com/idealo/image-quality-assessment/master/README.md), [NIMA-LiteRT](https://huggingface.co/litert-community/NIMA-LiteRT)
- **Charm** (CVPR 2025, KU Leuven) is a tokenization scheme that keeps composition, high resolution, aspect ratio and multi-scale information on top of a DINOv2 ViT. On AVA, DINOv2-small goes from SRCC 0.706 to 0.779 with Charm (the arXiv Table 13 says 0.777), and DINOv2-large reaches 0.781. — [Charm arXiv](https://arxiv.org/html/2504.02522v2), [CVPR supplement](https://openaccess.thecvf.com/content/CVPR2025/supplemental/Behrad_Charm_The_Missing_CVPR_2025_supplemental.pdf)
- Charm ONNX port (Apache-2.0, "matching the original code and checkpoints"): aesthetic models for AADB, AVA (DINOv2-large), BAID, PARA and TAD66K; quality models for KonIQ-10k and SPAQ. The ONNX graphs have no attention mask, so only images with equal token counts can be batched. — [Miosp/charm-onnx](https://huggingface.co/Miosp/charm-onnx)

**LAION aesthetic predictors**
- improved-aesthetic-predictor (christophschuhmann) is an MLP on CLIP embeddings. Checkpoints such as `sac+logos+ava1-l14-linearMSE.pth` use ViT-L/14. License Apache-2.0. The README publishes no accuracy numbers. The repo has 24 commits and shows no release dates (old project). — [GitHub](https://github.com/christophschuhmann/improved-aesthetic-predictor)
- aesthetic-predictor-v2.5 (discus0434): the code is AGPL-3.0 and scores range 1–10 ("5.5+ is considered a great aesthetic score"). It claims to handle more domains, such as illustrations. It publishes no benchmark numbers. The README example targets the GPU (bf16 `.cuda()`). — [GitHub](https://github.com/discus0434/aesthetic-predictor-v2-5)
- Its source loads `google/siglip-so400m-patch14-384` (SigLIP v1 So400m, not SigLIP 2) plus an MLP head (hidden→1024→128→64→16→1). The weights `aesthetic_predictor_v2_5.pth` are downloaded from the GitHub repo. The last PyPI release is 2024.12.18.1 (Dec 18, 2024), so this is older information with no 2025–26 releases. — [siglip_v2_5.py](https://github.com/discus0434/aesthetic-predictor-v2-5/blob/main/src/aesthetic_predictor_v2_5/siglip_v2_5.py), [PyPI](https://pypi.org/project/aesthetic-predictor-v2-5/)
- Own measurement: the SigLIP So400m/14 at 384 px backbone of aesthetic v2.5 takes **≈2.8 s/image** with 3 threads, about 9.3 h for 12k images. The CLIP ViT-L/14 backbone of LAION-aes v2 takes **≈0.56 s/image**, and pyiqa `laion_aes` end-to-end takes 0.94 s.
- Bias: the 2026 audit "The Algorithmic Gaze" (CMU; arXiv Jan 14, 2026; a preprint and FAccT '26 submission) is about the LAION predictor. It found the predictor "rates realistic images of landscapes, cityscapes, and portraits" highest. Cityscapes, landscapes and portraits are 39% of WikiArt but 73% of images rated ≥6.5. Images below 5.5 were mostly inanimate objects (20/40). Captions mentioning women were more likely to be filtered in, and those mentioning men or LGBTQ+ people more likely filtered out. Training labels come from AVA (Western photographers) and SAC/LAION-Logos. — [arXiv 2601.09896](https://arxiv.org/html/2601.09896v1)
- A separate claim, from a secondary search snippet I did not verify: the ERNIE-Image technical report says LAION-Aesthetic gives "disproportionately high scores to anime and casual snapshots". — [ERNIE-Image report](https://arxiv.org/pdf/2605.25347)

**2024–2026 VLM-based IQA (Q-Align family and successors)**
- Q-Align / OneAlign (mPLUG-Owl2, about 7B; weights tagged MIT) handles quality and aesthetics for images and video. OneAlign reports KonIQ SRCC 0.941, SPAQ 0.932, LIVE-C 0.881 (unseen) and AVA 0.823. The example uses fp16 with `device_map="auto"` and pins transformers 4.36.1. — [HF q-future/one-align](https://huggingface.co/q-future/one-align)
- DeQA-Score (arXiv Jan 2025; MIT; mPLUG-Owl2-llama2-7B base, listed at 8B BF16), Mix3 variant: KonIQ 0.956/0.943, SPAQ 0.938/0.934, KADID 0.955/0.953, LIVE-Wild 0.900/0.887 (PLCC/SRCC). The model card says nothing about CPU or quantization. — [HF DeQA-Score-Mix3](https://huggingface.co/zhiyuanyou/DeQA-Score-Mix3)
- VisualQuality-R1 (RL-to-rank reasoning IQA; Qwen2.5-VL-7B base; code Apache-2.0, weight license not stated). Final 7B model released May 25, 2025; NeurIPS 2025 Spotlight. The scripts assume bf16 and FlashAttention-2, and CPU is not documented. — [GitHub](https://github.com/TianheWu/VisualQuality-R1)
- Q-Insight (GRPO, about 7B, NeurIPS 2025). Its authors say it is slightly worse than DeQA-Score on in-domain KonIQ but better out of distribution. — [arXiv 2503.22679](https://arxiv.org/abs/2503.22679v2), [NeurIPS](https://neurips.cc/virtual/2025/poster/119363)
- A 2026 comparison table in the Q-DeepSight paper (secondary source; all methods KonIQ-trained) gives PLCC/SRCC: DeQA-Score KonIQ 0.953/0.941 and SPAQ 0.895/0.896; Q-Insight KonIQ 0.918/0.895 and SPAQ 0.903/0.903. Cross-set SRCC averages: DeQA 0.744, Q-Insight 0.768, VisualQuality-R1 0.784. — [arXiv 2604.16858](https://arxiv.org/pdf/2604.16858)
- Q-ReAlign (2026; Qwen3.5-VL backbone; Mini 0.8B, Lite 4B, Pro 9B) reports SRCC/PLCC. Pro: KonIQ 0.950/0.952, SPAQ 0.935/0.937, AVA 0.832/0.828. Q-Align on the same table: KonIQ 0.942/0.944, AVA 0.798/0.796. Mean SRCC: Mini 0.879, Lite 0.889, Pro 0.896, Q-Align 0.869. The README says the 0.8B model "requires less than 4 GB of GPU memory and is CPU-runnable", but pyiqa's CPU benchmark failed for it (Triton). The README states no code or weight license. — [Q-ReAlign GitHub](https://github.com/Q-Future/Q-ReAlign), [Efficiency csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/Efficiency_benchmark.csv)

### Inferences
- For this use case, aesthetic and technical scores should be **features** fed into the personal classifier, or filters, rather than the final ranking. AVA/KonIQ "taste" (photo-contest aesthetics, a landscape bias) differs from "would I put this in my family photo book".
- CPU-viable picks:
  - **TOPIQ-IAA** (~0.4–0.8 s) for aesthetics.
  - **TOPIQ-NR** or **MUSIQ-KonIQ** (~0.6–2 s) for technical quality.
  - **NIMA** (~0.2–0.3 s) as a cheap but weaker fallback.
  - The pyiqa license is non-commercial, which is acceptable for private use.
  - Fully Apache/MIT alternatives: LIQE (MIT), Charm ONNX (Apache-2.0, DINOv2-small, so probably cheap, but not measured), idealo NIMA (Apache-2.0).
- On 12k images, running two pyiqa metrics on everything costs about 3–6 h even on the sandbox CPU. It is better to run them only on a pre-filtered shortlist of about 2–3k images (see Key question 7).
- **Not CPU-viable** for 12k images: MANIQA, TReS, clipiqa+_vitL14 (10–70 s/img) and the 7–9B VLM-IQA models (Q-Align, DeQA, VisualQuality-R1, Q-Insight, Q-ReAlign-Pro). By extrapolation from the small-VLM measurements in Key question 6, a 7B model on 3 cores would need tens of seconds to minutes per image. That extrapolation is an estimate, not a measurement.
- Q-ReAlign-Mini (0.8B) is the only VLM-IQA scorer plausibly usable on CPU, but its CPU path is unverified: pyiqa's run failed on Triton.
- The aesthetic predictor v2.5 adds little for this use case. It is slow (So400m at 384 px), AGPL, has no published benchmark, and has had no release since 2024.

### Gaps
- The license of TOPIQ weights is not stated separately from the pyiqa code license. The MUSIQ checkpoint license is not stated on the MUSIQ page.
- No published CPU benchmark exists for Charm, DeQA-Score, VisualQuality-R1 or Q-Insight. No CPU-runnable confirmation for Q-ReAlign-Mini was found beyond its README claim.
- No study was found that evaluates these IQA/IAA models on *personal family photos* (rather than AVA/KonIQ/SPAQ), or that measures bias for or against people or children in IQA models specifically.

## Key question 2: embeddings (open_clip, SigLIP 2, MobileCLIP/MobileCLIP2, DINOv2/DINOv3, Immich ONNX exports). CPU throughput, licenses, best base for a personal classifier

### Takeaway
**SigLIP 2 ViT-B/16 (224 px, Apache-2.0)** is the best default. In Immich's retrieval benchmark it is near the top of the quality/speed Pareto front: English recall 84.9% and **German** 84.3%, against 69.9% and 24.1% for OpenAI ViT-B/32. It costs about 0.1 s per image on 3 CPU threads (own measurement). Its semantic, text-aligned features suit a "would I put this in the photo book" linear or MLP probe, and the same embeddings allow zero-shot text filters. DINOv2/DINOv3-S (21M params, 33–50 ms) are better as a second embedding for **visual near-duplicate** matching. MobileCLIP2's mobile-latency advantage did **not** show up on x86 PyTorch CPU, and its weights are under an Apple research license.

### Cited Findings
- open_clip (`open-clip-torch`) has releases 4.3.0 (Dec 9, 2026), 4.2.2 (Nov 10, 2026), 3.3.0 (Feb 27, 2026), 3.2.0 (Sep 21, 2025) and 3.0.0 (Jul 23, 2025). License MIT. Python ≥3.9 and PyTorch 2.6+. — [PyPI open-clip-torch](https://pypi.org/project/open-clip-torch/#history)
- open_clip 4.3.0 includes model configs for MobileCLIP2-S0/S2/S3/S4/B/L-14, ViT-B-16-SigLIP2 (224/256/384/512, naflex) and ViT-B-32-SigLIP2-256. Own check via `open_clip.list_models()`.
- SigLIP 2 (paper Feb 20, 2025) comes in ViT-B 86M, L 303M, So400m 400M and g 1B, with multi-resolution and NaFlex variants. The paper claims better multilingual understanding, fairness/de-biasing, localization and dense features than SigLIP. — [arXiv 2502.14786](https://arxiv.org/abs/2502.14786)
- The HF model card `google/siglip2-base-patch16-224` lists license **apache-2.0**, about 0.4B params total (image plus text tower), and `get_image_features` for embeddings. — [HF siglip2-base-patch16-224](https://huggingface.co/google/siglip2-base-patch16-224)
- Immich's CLIP benchmark was run on a Ryzen 7800X3D CPU, "without acceleration", f32. Execution time is the mean of 100 passes on the same input. The page does not say whether the timing covers the image or the text encoder. Memory is peak RSS. Recall is the average of R@1/5/10 on Crossmodal-3600.
  - English: ViT-SO400M-16-SigLIP2-384 85.99% (56.6 ms, 3854 MiB); ViT-L-16-SigLIP2-256 85.03% (23.8 ms); **ViT-B-16-SigLIP2 84.86% (5.81 ms, 3038 MiB)**; ViT-B-32-SigLIP2-256 82.28% (3.31 ms); ViT-B-16-SigLIP 81.9% (5.77 ms, 1081 MiB); ViT-B-32 laion2b 77.62% (2.29 ms); ViT-B-32 openai 69.9% (2.26 ms).
  - **German**: ViT-SO400M-14-SigLIP2-378 87.32%; ViT-L-16-SigLIP2-256 86.16%; **ViT-B-16-SigLIP2 84.25%**; ViT-B-32-SigLIP2-256 81.53%; ViT-B-16-SigLIP 75.21%; ViT-B-32 laion2b 40.43%; ViT-B-32 openai 24.13%.
  - Source: [Immich docs: Searching](https://docs.immich.app/features/searching)
- Immich's Hugging Face org hosts these exports, updated Mar 15, 2025: ViT-SO400M-16-SigLIP2-384, ViT-B-16-SigLIP2, ViT-B-16-SigLIP and ViT-B-32 laion2b (CLIP collection), plus nllb-clip, XLM-Roberta and ViT-L-16-SigLIP2-256 (multilingual collection). Immich also hosts buffalo_l (face). — [HF immich-app](https://huggingface.co/immich-app)
- MobileCLIP2 was released 2025-08-28 (TMLR, Featured Certification). Code is MIT, **model weights are under the "Apple ML Research Model TOU"**, and the data is CC-BY-NC-ND. The weights are usable in open_clip with the `dfndr2b` tag.

  | Model | Image params | Mobile latency (iPhone-class) | IN-1k zero-shot |
  |---|---|---|---|
  | MobileCLIP2-S0 | 11.4M | 1.5 ms | 71.5% |
  | MobileCLIP2-S2 | 35.7M | 3.6 ms | 77.2% |
  | MobileCLIP2-B | 86.3M | 10.4 ms | 79.4% |
  | MobileCLIP2-S4 | 321.6M | 19.6 ms | 81.9% |

  The latency is the README's figure; it names only the iPhone 12 Pro Max as test device. The README mentions no ONNX export. — [apple/ml-mobileclip](https://github.com/apple/ml-mobileclip)
- DINOv3 timeline: HF backbones released 2025-08-14; Transformers ≥4.56 (2025-08-29); timm ≥1.0.20 (2025-09-17); ConvNeXt distillation code (2025-11-20); CHMv2 (2026-03-10); FINO branch (2026-06-12). Models: ViT-S/16 21M, S+/16 29M, B/16 86M, L/16 300M, H+/16 840M, 7B/16 6.7B; ConvNeXt T/S/B/L 29–198M. Official downloads are gated (access request). — [facebookresearch/dinov3](https://github.com/facebookresearch/dinov3), [arXiv 2508.10104](https://arxiv.org/abs/2508.10104)
- The DINOv3 License is a custom Meta license: "non-exclusive, worldwide, non-transferable and royalty-free limited license". It bars ITAR, military, nuclear and espionage use. Redistribution must include the agreement. It does not explicitly prohibit commercial use. — [DINOv3 LICENSE.md](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md)
- DINOv2 code and weights are **Apache 2.0**. Models: ViT-S/14 21M, B/14 86M, L/14 300M, g/14 1.1B, with or without registers. The latest repo news is 2025-12-18 (XRay-DINO, which uses a separate non-commercial license). — [facebookresearch/dinov2](https://github.com/facebookresearch/dinov2)

**Own measurement: CPU latency of image towers** (3 threads, Xeon sandbox, PyTorch fp32, batch 8; per image; "12k" is the total for 12,000 images)

| Backbone | Input | Params | ms/img | 12k images |
|---|---|---|---|---|
| open_clip ViT-B-32 | 224 | 88M | 28 | 5.7 min |
| MobileCLIP2-S0 (reparameterized) | 256 | 11M | 37 | 7.3 min |
| MobileCLIP2-S2 (reparameterized) | 256 | 36M | 94 | 19 min |
| MobileCLIP2-B (reparameterized) | 224 | 86M | 121 | 24 min |
| MobileCLIP2-S4 (reparameterized) | 256 | 322M | 263 | 53 min |
| **ViT-B-16-SigLIP2** | 224 | 93M | **106** (ONNX Runtime fp32: 123) | 21 min |
| ViT-B-16-SigLIP2-384 | 384 | 93M | 471 | 94 min |
| DINOv2 ViT-S/14 | 224 | 22M | 50 | 10 min |
| DINOv2 ViT-B/14 | 224 | 86M | 156 | 31 min |
| **DINOv3 ViT-S/16** | 224 | 22M | **33** | 6.5 min |
| DINOv3 ViT-B/16 | 224 | 86M | 116 | 23 min |
| CLIP ViT-L/14 (LAION-aes backbone) | 224 | 304M | 562 | 1.9 h |
| SigLIP So400m/14 (aes-v2.5 backbone) | 384 | 428M | 2,789 | 9.3 h |

Notes on this table:
- MobileCLIP2 without reparameterization was 1.5–1.6× slower (S0 60 ms, S2 145 ms).
- ONNX Runtime 1.29 fp32 gave no speedup over PyTorch 2.15 here: SigLIP2-B 123 ms vs. 106 ms, ViT-B-32 31 ms vs. 28 ms.

**Personalization / few-shot preference**
- Personalized image aesthetics assessment is treated as a few-shot problem: predict one user's ratings from a small labelled set. — [KAIST, arXiv 2407.07176](https://arxiv.org/html/2407.07176v1)
- Linear models on frozen CLIP embeddings are an established baseline. DALL·E 2 trained a linear model on CLIP embeddings from human pairwise comparisons. — [DALL·E 2 paper](https://arxiv.org/pdf/2204.06125)
- With a few hundred labels, high-capacity models overfit, and simple linear models on semantic features do better. — [linear-aesthetics blog](https://jagilley.github.io/linear-aesthetics.html)

### Inferences
- **Recommended:** ViT-B-16-SigLIP2 at 224 px as the main embedding (about 20–60 min for 12k images on a home server). Reasons:
  - It is multilingual, so German zero-shot prompts work (for example "Screenshot", "Kassenbon", "Dokument").
  - It is Apache-2.0.
  - It is the Pareto pick in Immich's table.
  - The text tower can be dropped after computing prompt embeddings once, which saves RAM.
- Use logistic regression with class weights, or a small MLP. Use the previous years' photo-book favorites as positives and the same years' non-favorites as negatives, and cross-validate per year so the classifier does not just learn year-specific events. Add hand-crafted features (face count, eyes-open, smile, sharpness, IQA scores, burst-group rank) to the embedding, or stack them in a second-stage model.
- **Optional second embedding:** DINOv3 ViT-S/16 (33 ms) or DINOv2 ViT-S/14 (Apache-2.0, 50 ms) for visual near-duplicate and burst grouping. The DINOv3 license is permissive enough for private use, but downloads are gated. DINOv2 avoids the gating.
- Larger embeddings (SigLIP2 L/16-256 or So400m) would add only about 1 recall point in Immich's benchmark at 4–10× the cost. They are probably not worth it for a linear probe on about 1–3k positives. This is an inference; it was not tested on photo-book labels.
- MobileCLIP2 is not attractive on x86: no speed advantage was measured, and its weights carry the Apple research TOU.

### Gaps
- No published benchmark compares SigLIP2 vs. DINOv3 vs. CLIP embeddings as a basis for *personal photo-book selection* (preference prediction on personal photos). Accuracy must be validated on the user's own favorites.
- It is unclear whether Immich's "Execution Time" covers the image or the text encoder. The values (5.8 ms for B/16) look too fast for a ViT-B/16 image pass on an 8-core CPU, so they are probably text-side or otherwise not comparable to the own measurements.
- ImageNet zero-shot figures for SigLIP2-B/16 were not captured; the arXiv abstract page has no numbers.

## Key question 3: near-duplicates and bursts (imagehash, czkawka/krokiet, imagededup, fastdup). Hash vs. embedding trade-offs and thresholds

### Takeaway
Use a two-level approach. (1) Cheap perceptual hashes (imagehash dHash/pHash, BSD-2, a few ms each) catch true duplicates and re-saves. (2) Embedding cosine similarity, ideally DINOv2/v3 or the already-computed SigLIP2, combined with an EXIF time window catches bursts and "same scene, slightly different" shots, which hashes miss. Maintenance status: czkawka is active (12.0.2, Sep 2026). imagededup had a small revival in 2025. imagehash is stable but slow-moving (last release Feb 2025). fastdup is maintained but proprietary/non-commercial and pinned to Python <3.13. Published sources give no universal threshold, so calibrate on a few hundred labelled pairs.

### Cited Findings
- imagehash releases: 4.3.2 (Feb 1, 2025), 4.3.1 (Sep 2022), 4.3.0 (Sep 2022). License BSD-2-Clause. — [PyPI ImageHash](https://pypi.org/project/ImageHash/#history)
- imagehash algorithms: aHash, pHash, dHash, wHash, colorhash and crop-resistant hash. A larger hash size is more sensitive to detail. Hashes are usually unchanged by resizing and moderate JPEG compression (quality 50). Mirroring, rotation (90° changes about half the bits) and cropping change the hash. EXIF orientation and ICC profiles can affect results unless handled first. **No recommended Hamming threshold is given.** — [imagehash GitHub](https://github.com/JohannesBuchner/imagehash)
- Own measurement on a 722×1024 image, including internal downscaling: aHash 2.7 ms, dHash 3.2 ms, pHash 12.5 ms, wHash 33 ms. Full JPEG decode of an 820×1024 preview takes about 11 ms.
- czkawka releases: 12.0.2 (Sep 9, 2026), 12.0.1 (Jul 29, 2026), 12.0.0 (Jun 28, 2026), 11.0.1 (Feb 2026), 11.0.0 (Feb 14, 2026), 10.0.0 (Aug 18, 2025).
  - 11.0: the similarity preset was replaced by an integer "Max Difference" in the range 0–40, and HEIF decoding moved to built-in libheif-rs.
  - 12.0: "Geometric invariance" so mirrored, flipped or rotated images can match; the similar-images cache was invalidated; Krokiet got an image-comparison tool.
  - Source: [czkawka releases](https://github.com/qarmin/czkawka/releases)
- czkawka licenses: core, CLI and GTK GUI are MIT; Krokiet and Cedinia are GPL-3.0-only. The GTK GUI is superseded by Krokiet ("no new binaries will be provided"). A CLI exists. Platforms: Linux, Windows, macOS, FreeBSD and Android. — [czkawka README](https://github.com/qarmin/czkawka)
- czkawka core is pure Rust "with no native dependencies, including HEIC/HEIF and AVIF decoding". — [czkawka_core README](https://github.com/qarmin/czkawka/blob/master/czkawka_core/README.md)
- imagededup (idealo) releases: 0.3.3.post2 (Aug 15, 2025), 0.3.3.post1 (Jun 2025), 0.3.3 (May 13, 2025); the previous release was 0.3.2 (Apr 2023). Apache-2.0, Python ≥3.9. Methods: CNN, PHash, DHash, WHash, AHash. — [PyPI imagededup](https://pypi.org/project/imagededup/#history)
- fastdup releases: 2.54 (Aug 23, 2026), 2.53 (May 2026), 2.44–2.47 (Oct–Nov 2025). License "Other/Proprietary License (Non commercial)", not open source. Python ≥3.9,<3.13. Linux and macOS only. — [PyPI fastdup](https://pypi.org/project/fastdup/#history)
- Roboflow recommends DINOv2 for near-duplicate detection and appearance clustering, and CLIP for text-to-image search. — [Roboflow blog](https://roboflow.com/blog/best-image-embedding-models)
- In a CAD-rendering ablation with 400 queries, DINOv2 had an average correct-match rank of 2.21 (median 1) vs. 18.24 (median 6) for CLIP. — [VideoCAD, arXiv 2505.24838](https://arxiv.org/pdf/2505.24838)
- Embedding thresholds are dataset-specific. A medical-imaging benchmark tuned a DINOv2 duplicate cutoff of 0.7711. DINOv2's own data pipeline used cosine >0.45 to find duplicate components at web scale. — [arXiv 2312.07273](https://arxiv.org/pdf/2312.07273), [DINOv2 paper](https://arxiv.org/pdf/2304.07193)

### Inferences
- Recommended burst and near-duplicate grouping:
  1. Sort by EXIF capture time.
  2. Candidate pairs are photos within N seconds (for example ≤10–30 s) or with dHash Hamming ≤ about 10 of 64 bits.
  3. Link pairs whose embedding cosine is above a threshold calibrated on the user's data.
  4. Build connected components or agglomerative clusters.
  5. Keep the best-scored one or two per group.
  
  The ≤10/64 figure is common practice, not taken from a primary source.
- Hashes alone miss bursts with slight subject movement or reframing, while embeddings catch them. Embeddings alone can merge "same place, different moment" photos, which the time window guards against.
- czkawka CLI is a good standalone, fast Rust option (MIT; built-in HEIC). It is less convenient than a Python pipeline that already has embeddings in memory.
- fastdup should be avoided: proprietary, and no Python 3.13+ support. imagededup adds little over imagehash plus own embeddings.

### Gaps
- No primary source gives validated Hamming-distance thresholds for pHash/dHash on smartphone burst photos, or cosine thresholds for SigLIP2/DINOv3 on personal photos.
- The czkawka similar-image hash algorithms and sizes, and their mapping to "Max Difference", were not documented on the pages fetched.

## Key question 4: faces (MediaPipe Face Landmarker blendshapes, InsightFace, OpenCV YuNet/SFace, deepface). Robust detection of closed eyes and smiles

### Takeaway
**MediaPipe Face Landmarker** (Apache-2.0; PyPI mediapipe 1.4.0 released Dec 11, 2026) is the practical choice. It gives 478 landmarks plus 52 blendshapes (eyeBlinkLeft/Right, mouthSmileLeft/Right, and others) in about **11 ms per image** on CPU (own measurement). Its limits: the detector is short-range (about 2 m), so small or distant faces in group shots are missed, and blink scores are confounded by smiling (squinting). Combine blendshapes with landmark eye-aspect ratio and calibrate on the user's own photos. InsightFace models are non-commercial research only (acceptable privately) and give no eye or smile attributes. YuNet (MIT) is a good full-range detector but gives no expression or eye state. deepface offers emotion but no eyes-open attribute.

### Cited Findings
- MediaPipe PyPI releases: 1.4.0 (Dec 11, 2026), 1.3.0 (Dec 3, 2026), 1.2.x (Oct–Nov 2026), 1.0.1 (Aug 14, 2026). Apache-2.0. Wheels for manylinux_2_28 x86_64, CPython 3.9–3.14. — [PyPI mediapipe](https://pypi.org/project/mediapipe/#history)
- Face Landmarker outputs 478 3D landmarks, 52 blendshape scores in [0,1] and an optional 4×4 transform. It runs BlazeFace short-range (128×128), FaceMesh-V2 (256×256) and a blendshape model (input 1×146×2). Options include `numFaces` (default 1) and `minFaceDetectionConfidence` 0.5. `*Left/*Right` refer to the subject's face, so a mirrored input swaps them. — [MediaPipe Face Landmarker docs](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker)
- Model card:
  - Bundle 3.76 MB fp16: detector 230 KB, landmarks 2.55 MB, blendshapes 955 KB (an MLP-Mixer on 146 landmarks). Apache-2.0.
  - Short-range detection, about 2 m. Out of scope: faces rotated >80° or <50% visible.
  - Blendshape V2 MAD is 0.199 overall, 0.192–0.210 across Monk skin tones.
  - The `face_landmarker.task` file dates from May 3, 2023; the component model cards are from 2021–2022, so the models have not been updated since.
  - Source: [HF litert-community/MediaPipe-FaceLandmarker](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker)
- Own measurement (mediapipe 1.4.0, IMAGE mode, num_faces=5, about 1024 px input, Xeon sandbox): **10.5–10.9 ms per image with one face**, 1.7 ms with no face. Headless Linux needed `libEGL.so.1` (installed `libegl1`).
- Own observation (anecdotal, n=2): a broadly smiling portrait gave eyeBlinkLeft/Right 0.27/0.26, eyeSquintLeft 0.74 and mouthSmile 0.96/0.93. A neutral-smile portrait gave eyeBlink 0.06/0.03 and mouthSmile 0.62/0.53. Smiling therefore raises blink scores, and a fixed blink threshold needs care.
- One drowsiness study using MediaPipe blendshapes used a threshold of 0.35 (86.9% window-level accuracy) and identified inter-subject variability as the main problem. Eye-aspect-ratio (EAR) approaches typically use a cutoff of 0.2–0.25. An OpenCV forum user reports that FaceMesh "always shows some distance between the eyelids even when the eyes are completely shut". — [search summary: OpenCV forum](https://forum.opencv.org/t/any-way-to-count-blinks-with-opencv-accurately/15869); drowsiness paper via search ([arXiv 2601.08234](https://arxiv.org/pdf/2601.08234)); this source attribution was not verified by direct fetch
- InsightFace python-package: code MIT ("for academic and commercial use"); pretrained models "for non-commercial research only", whether auto- or manually downloaded. buffalo_l is the default FaceAnalysis pack. Library version 2.1; the changelog mentions a Sep 10, 2026 release. The page mentions no eye or smile attribute model. — [InsightFace python-package](https://github.com/deepinsight/insightface/tree/master/python-package)
- InsightFace offers commercial licensing of the buffalo_l pack by contact; no public price. — [insightface.ai licensing](https://www.insightface.ai/solutions/face-recognition-licensing)
- Immich hosts ONNX mirrors of buffalo_l. — [HF immich-app/buffalo_l](https://huggingface.co/immich-app/buffalo_l)
- YuNet (opencv_zoo, MIT) detects faces from about 10×10 to 300×300 px. The new `2026may` ONNX has dynamic input shape (for OpenCV 5.x ORT engine); the older 2023mar variants include int8. WIDER Face val AP for the base model is 0.884/0.866/0.750 (easy/medium/hard) in the eval table; the intro states 0.834/0.824/0.708, inconsistent. — [opencv_zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
- YuNet + SFace is cited as a commercially friendly alternative to buffalo_l, with SFace giving 128-d vs. 512-d embeddings. — search summary via [mixpeek buffalo_l page](https://mixpeek.com/models/insightface-buffalo-l); the SFace license was not verified directly
- deepface is MIT-licensed. Its facial attributes are age, gender, emotion and race; no eye-state attribute. Latest version conflicts across sources: 0.0.102 (Oct 9, 2026) per pepy, the PyPI RSS shows Mar 1, 2026, and GitHub releases show v0.0.100. — [deepface GitHub](https://github.com/serengil/deepface), [pepy](https://pepy.tech/projects/deepface), [PyPI RSS](https://pypi.org/rss/project/deepface/releases.xml)
- Dedicated eye-state classifiers work on eye crops:
  - OpenVINO `open-closed-eye-0001`: 95.84% accuracy, about 0.011M parameters (2020 documentation).
  - A MobileNetV2 fine-tune on Hugging Face self-reports 99%, unverified.
  - Models trained on MRL Eye generalize poorly across datasets.
  - Sources: [OpenVINO model doc](https://docs.openvino.ai/2020.4/omz_models_public_open_closed_eye_0001_description_open_closed_eye_0001.html), [HF open-closed-eye mobilev2](https://huggingface.co/MichalMlodawski/open-closed-eye-classification-mobilev2), [Springer 2022](https://link.springer.com/article/10.1007/s44196-022-00108-2)
- Commercial reference: Lightroom Classic "Assisted Culling" sorts faces into eyes open, eyes closed and "can't tell", and scores eye sharpness per face (help page updated Jun 2026). — [Adobe help](https://helpx.adobe.com/lightroom-classic/help/assisted-culling.html)

### Inferences
- Recommended face features per photo, computed with MediaPipe (`num_faces` about 10):
  - number of faces and relative face size;
  - for each face: `min(eyeBlinkL, eyeBlinkR)`, `max(...)`, `mouthSmileL+R`, `eyeSquint*`, and EAR from the eyelid landmarks;
  - a photo-level "worst face" score, i.e. any person blinking.
- For eye state, a robust rule is "blink high AND smile low", or let the personal classifier learn the interaction. Alternatively, run a tiny eye-crop classifier only on ambiguous faces.
- Use the face boxes for **local sharpness** (see Key question 5).
- To catch small faces in group photos, run YuNet (MIT, full-range) as the detector. Then crop each face, upscale it, and feed the crop to the Face Landmarker. The cost is a few extra ms per face (inference, not measured).
- Use InsightFace only if identity clustering is wanted (for example "photos with the kids"). Its weights are non-commercial, which is acceptable for private use. Nextcloud Recognize or Immich already provide face clustering.

### Gaps
- No validated, published threshold exists for MediaPipe `eyeBlink*` on still photos, and no benchmark of blendshape accuracy specifically for closed eyes in smartphone photos.
- No CPU latency figures were found for YuNet or SFace on x86, and the exact buffalo_l components were not verified on a fetched page.

## Key question 5: classic technical metrics (blur via Laplacian/FFT, exposure/clipping, noise). Reliability on smartphone photos with portrait-mode bokeh

### Takeaway
A global variance-of-Laplacian score is cheap (about 2.5 ms per 1024 px image in numpy) but unreliable for portrait-mode and bokeh photos. A sharp subject on a smooth background scores as "blurry". Compute sharpness locally: on face boxes or the salient subject, or as a high percentile over tiles. Classic NR metrics (BRISQUE, NIQE) correlate poorly with human judgement on in-the-wild and smartphone sets (KonIQ SRCC 0.23–0.38). Learned IQA or local measures should be used instead.

### Cited Findings
- The standard method (PyImageSearch, 2015) thresholds the global variance of the Laplacian; images below the threshold count as blurry. — [PyImageSearch](https://pyimagesearch.com/2015/09/07/blur-detection-with-opencv/)
- Shallow depth of field defeats global sharpness: "by means of traditional photo sharpness detection algorithms, this is not a sharp photo, even though the subject is in critical focus". — [CEUR Vol-3664 paper18](https://ceur-ws.org/Vol-3664/paper18.pdf)
- Laplacian-style measures respond to edge strength rather than blur. In-focus low-contrast edges and defocused high-contrast edges give similar responses. Patch-wise (16×16) defocus maps are the remedy. — [Deep defocus estimation, arXiv 2107.14443](https://arxiv.org/pdf/2107.14443)
- In pyiqa's benchmark, BRISQUE reaches KonIQ SRCC 0.230 and SPAQ 0.526; NIQE reaches KonIQ 0.377 and SPAQ 0.693. TOPIQ-NR reaches 0.930 and 0.870. — [NR csv](https://github.com/chaofengc/IQA-PyTorch/blob/main/tests/NR_benchmark_results.csv)
- Own measurement: Laplacian variance (numpy 4-neighbour kernel) on 1024×722 takes 2.5 ms; BRISQUE and NIQE in pyiqa take 0.12–0.21 s (pyiqa CSV, Xeon E-6150).

### Inferences
Practical features, all cheap:
1. Sharpness: the Laplacian variance or Tenengrad of the **sharpest face box**, or the 90th–95th percentile over a 4×4 or 8×8 tile grid, normalized by local contrast.
2. Exposure: fraction of pixels at 0–2 and 253–255 per channel, mean luminance, and the luminance dynamic range (5th–95th percentile).
3. Noise: a high-frequency residual in flat regions. Learned IQA (TOPIQ/MUSIQ trained on KonIQ/SPAQ) already covers noise and blur for smartphone images.

Use these as classifier features, or as hard filters only for extreme cases such as a fully blurred frame or a black frame.

### Gaps
- No source quantified how often global Laplacian or FFT blur metrics mislabel smartphone portrait-mode photos, and no source validated a subject-masked variant.
- Noise estimators were not researched in detail.

## Key question 6: small vision-language models on CPU (Moondream, SmolVLM, Qwen2.5-VL/Qwen3-VL small, Gemma 3 4B via llama.cpp/Ollama) for pairwise judging or captions. Realistic seconds per image

### Takeaway
Measured in this session with llama.cpp (llama-cpp-python 0.3.38, Q4_K_M weights, Q8_0 vision projector, 3 threads):
- **Qwen3-VL-2B** takes **about 5–9 s** for a one-token score and 8–13 s for a one-sentence caption at **512 px**, and **about 50 s** at 1024 px.
- **SmolVLM2-2.2B** takes **about 9–13 s** at 512 px.

At those speeds, a VLM pass over all 12k images (more than 24 h) is not feasible. A VLM is usable only for the final 200–500 candidates or for a few hundred tie-break pairs. Naive "rate 1–10" prompting gave identical scores to different photos (anecdotal), so absolute VLM ratings are a poor ranking signal without logprob- or pairwise-based scoring.

### Cited Findings
- Own measurement: Qwen3-VL-2B-Instruct (Qwen official GGUF, Q4_K_M 1.1 GB + mmproj Q8_0 445 MB) via llama-cpp-python 0.3.38 `MTMDChatHandler`, 3 threads, Xeon sandbox:

  | Input | Task | Time per image |
  |---|---|---|
  | 512 px (410×512, 361×512) | "Rate 1–10, one number" | 5.2–9.0 s |
  | 512 px | one-sentence caption (28–30 tokens) | 7.9–13.3 s |
  | 1024 px (820×1024) | score | 50.0 s |
  | 1024 px | caption | 48.6 s |

  The model answered "6" for all three test runs (two different photos).
- Own measurement: SmolVLM2-2.2B-Instruct (ggml-org GGUF, Q4_K_M 1.1 GB + mmproj Q8_0 0.58 GB), same setup, 512 px: score 9.0–12.7 s, caption (12–15 tokens) 10.5–12.3 s. The model answered "8.5" for both photos. Captions were accurate but terse.
- llama-cpp-python 0.3.38 was released on PyPI on Nov 23, 2026. It includes a generic `MTMDChatHandler` (libmtmd) plus handlers for Llava, Moondream, MiniCPM-V 2.6, Qwen2.5-VL and Gemma4. — [PyPI llama-cpp-python](https://pypi.org/project/llama-cpp-python/); own inspection of `llama_chat_format.py`
- Available GGUF sizes: Qwen3-VL-2B Q4_K_M 1,107 MB + mmproj Q8_0 445 MB; SmolVLM2-2.2B Q4_K_M 1,113 MB + mmproj Q8_0 593 MB; Qwen2.5-VL-3B Q4_K_M 1,930 MB + mmproj Q8_0 845 MB; Gemma-3-4B-it Q4_K_M 2,490 MB + mmproj f16 851 MB. — [HF Qwen3-VL-2B GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF), [HF SmolVLM2 GGUF](https://huggingface.co/ggml-org/SmolVLM2-2.2B-Instruct-GGUF), [HF Qwen2.5-VL-3B GGUF](https://huggingface.co/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF), [HF gemma-3-4b GGUF](https://huggingface.co/ggml-org/gemma-3-4b-it-GGUF)
- SmolVLM2-2.2B is Apache-2.0, uses a SigLIP image encoder with a SmolLM2 decoder, and has about 2B params (paper Apr 2025). — [HF SmolVLM2-2.2B-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM2-2.2B-Instruct)
- Intel OpenVINO benchmark (blog Oct 15, 2025; Core Ultra 7 265K, 20 threads, HT off): SmolVLM2-**256M** end-to-end latency 25.9 s in plain PyTorch, 0.74 s in OpenVINO and 0.48 s in OpenVINO 8-bit. The 256M model is much weaker than the 2B models. — [HF blog openvino-vlm](https://huggingface.co/blog/openvino-vlm)
- Edge-VLM energy study (2026; llama.cpp on an RTX 3070 laptop and Jetson Orin NX, so not CPU-only): Qwen2.5-VL-3B visual tokens grow from 73 at 224² to 1,033 at 896². On Jetson, prefill takes 1.6 s at 224² and 18.7 s at 896². Decode dominates energy, 86–97%, so short answers matter most. — [arXiv 2607.09520](https://arxiv.org/html/2607.09520)
- llama.cpp build b11398 (Oct 2026) improved x86 CPU vision-projector time, measured on a 16-thread Ryzen 9950X with a different, 27B model: 448² went from 338 to 263 ms and 896² from 1,800 to 1,517 ms. — [rohitai.com](https://rohitai.com/blog/llama-cpp-b11398-x86-tinyblas-k-tail-vision-performance)
- Moondream 3 Preview (Sep 18, 2025) is a 9B MoE with 2B active parameters, under BSL 1.1 (free for personal and most commercial use; becomes Apache-2.0 two years later). Moondream 3.1 (Jul 2026) uses the "Moondream Model License", which only restricts offering hosted inference. The vendor runtime targets NVIDIA Ampere+ and Apple Silicon. No CPU timings were found. Moondream 2 is Apache-2.0. — [Moondream 3 preview blog](https://moondream.ai/blog/moondream-3-preview), [HF moondream3.1](https://huggingface.co/moondream/moondream3.1-9B-A2B)

### Inferences
Realistic CPU budgets on the target server, extrapolated with an assumed 1–2× slowdown versus the sandbox (an estimate):
- 2B VLM at 512 px: about 8–25 s per image. 500 captions take about 1–3.5 h.
- 300 pairwise "A or B?" judgments with two 512 px images each take about 1.5–4 h.
- 1024 px inputs are about 5–6× slower because visual tokens scale with pixels.

Further points:
- Gemma 3 4B and Qwen2.5-VL-3B are about 1.5–2× larger than the 2B models measured, so roughly proportionally slower (estimate).
- Use VLMs for explanations, captions or theme detection on the shortlist, and for tie-breaks inside burst groups. Do not use them as the primary scorer.
- If scoring is needed, read token logprobs for "good/poor" (Q-Align style) rather than parsing a sampled number. The observed "6" and "8.5" constant outputs show that sampled numbers do not discriminate.

### Gaps
- No published, apples-to-apples CPU-only llama.cpp timings for Qwen3-VL-2B/4B, SmolVLM2, Moondream or Gemma 3 4B were found; the numbers above are this session's own measurements on one CPU.
- Gemma 3 4B, Qwen2.5-VL-3B, Qwen3-VL-4B and Moondream 2/3 were not measured. The Gemma license terms were not checked.
- No evaluation was found of small-VLM accuracy for pairwise photo-preference judgments on personal photos.

## Key question 7: total compute budget for 12,000 images on 3 CPU cores, and ranked shortlist

### Takeaway
A sensible stack fits easily into one night as a **staged pipeline**:
1. Run cheap features and embeddings on all 12k images: about 0.18 s per image, about 35–40 min on the sandbox, an estimated 1–2 h on a slower home-server CPU.
2. Run the personal classifier and burst de-duplication.
3. Run heavier pyiqa IQA/IAA scores only on the top ~2–3k images: about 1.5–3 h.
4. Optionally run a small VLM on the final ~300–500: about 1–3 h.

Running TOPIQ-IAA + TOPIQ-NR on all 12k images would add about 9.4 h on the sandbox alone, too long for one night on a slower CPU.

### Cited Findings (all own measurements, 3 threads, Xeon sandbox, about 1024 px input unless noted; derived from the tables above)

| Stage | Component | ms/img | 12k images | 3k shortlist |
|---|---|---|---|---|
| A | JPEG decode of 1024 px preview | ~11 | 2 min | |
| A | dHash + pHash | ~16 | 3 min | |
| A | global Laplacian, exposure statistics | ~3–5 | 1 min | |
| A | MediaPipe Face Landmarker | ~11 (1.7 with no face) | ≤2 min | |
| A | SigLIP2 ViT-B/16 @224 image embedding | ~106 | 21 min | |
| A | DINOv3-S/16 @224 (optional; or DINOv2-S 50 ms) | ~33 | 6.5 min | |
| | **Stage A total** | **~180** | **~36 min** | |
| B | topiq_iaa (pyiqa) | ~840 | 2.8 h | 42 min |
| B | musiq (KonIQ) | ~850 | 2.8 h | 43 min |
| B | topiq_nr (KonIQ) | ~1,980 | 6.6 h | 1.65 h |
| B | nima (cheap aesthetic) | ~270 | 0.9 h | 14 min |
| B | laion_aes (ViT-L/14) | ~935 | 3.1 h | 47 min |
| C | Qwen3-VL-2B Q4, 512 px, one-token answer | ~5,000–9,000 | 17–30 h (not feasible) | 500 images: 0.7–1.25 h |

- Training a logistic regression on 12k × 768-d embeddings takes negligible time: seconds on CPU. This is general knowledge, not measured here.

### Inferences: ranked shortlist for this use case

1. **SigLIP 2 ViT-B/16 (224) embeddings + a personal logistic-regression/MLP classifier** trained on the photo-book favorites.
   - Apache-2.0, maintained via open_clip 4.3 (Dec 2026) and HF transformers.
   - About 0.1 s per image.
   - Strongest multilingual retrieval of the cheap models, so German zero-shot "junk" filters work too (screenshots, documents, receipts).
   - This is the core ranking signal.
2. **MediaPipe Face Landmarker** (Apache-2.0, maintained; mediapipe 1.4.0 on Dec 11, 2026).
   - Gives face count and size, blink, smile and squint blendshapes, plus EAR from landmarks, in about 11 ms.
   - Optionally add YuNet (MIT) to catch small or distant faces.
   - Provides face boxes for local sharpness.
3. **Burst and near-duplicate grouping:** EXIF time window + imagehash dHash/pHash (BSD-2) + cosine on SigLIP2 or DINOv3-S/DINOv2-S embeddings; keep the best one or two per group. czkawka CLI 12.x (MIT) is the off-the-shelf alternative.
4. **pyiqa TOPIQ-IAA (aesthetics, AVA SRCC 0.79) + TOPIQ-NR or MUSIQ-KonIQ (technical, SPAQ SRCC about 0.87)**, run on the shortlist only, as classifier features. License PolyForm NC / S-Lab NC, which is fine for private use. Apache/MIT alternatives: Charm ONNX (DINOv2-S, AVA SRCC about 0.78, CPU cost unmeasured), LIQE (MIT), or the LAION aesthetic MLP (Apache-2.0; known landscape bias; 0.56–0.94 s).
5. **Local sharpness and exposure heuristics:** face-box or tile-percentile Laplacian, plus clipping fractions. Cheap; use as features and extreme-case filters.
6. *(Optional)* **Small VLM (Qwen3-VL-2B Q4 via llama.cpp)** for captions or themes and pairwise tie-breaks on the final 200–500. About 5–13 s per image at 512 px.

**Not recommended here:**
- 7–9B VLM-IQA (Q-Align/OneAlign, DeQA-Score, VisualQuality-R1, Q-Insight, Q-ReAlign-Pro): GPU-class memory, and no CPU path or CPU numbers.
- aesthetic-predictor-v2.5: SigLIP So400m at 384 px is about 2.8 s per image; AGPL; no benchmarks; no release since Dec 2024.
- MANIQA, TReS, clipiqa+_vitL14: 10–70 s per image on CPU.
- fastdup: proprietary NC license; Python <3.13.
- InsightFace for eye or smile state: no such attribute; non-commercial weights.
- MobileCLIP2 on x86: no speed advantage measured; Apple research TOU on the weights.

### Gaps
- All throughput numbers come from one sandbox CPU with AVX-512/AMX. The real home-server CPU model is unknown, so the 1.5–3× slowdown factor is an estimate. JPEG decode of HEIC originals is not included; the plan assumes pre-generated JPEG previews.
- RAM was not profiled systematically. pyiqa `liqe_mix` was OOM-killed in the sandbox at 1024×768, and an earlier multi-metric run in one process was also killed, so heavy metrics should run one model per process or sequentially, with resizing to about 512–768 px. Immich reports about 3 GiB RSS for SigLIP2-B/16 including the large multilingual text tower. Dropping the text tower after computing prompt embeddings should reduce this; not measured.
