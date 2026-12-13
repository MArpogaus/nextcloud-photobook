# Test suite

The suite guarantees four things. The engine learns a planted taste from
earlier favorites. It never reads the labels of the year that it ranks.
It plans only photos of the manifest. The pipeline and the host
scripts change only what they own.

`-m "not slow"` skips the tests that fit models or run the driver.
`test_host.py` and `test_app.py` run only with `PHOTOBOOK_DEVSTACK=1`
against a running Nextcloud stack (see their docstrings for the
container names, the URL and the admin password).

## Kinds of test

1. Identities: hashes of equal images are equal, a Hamming distance to
   itself is 0, kept photos come first and count toward K.
2. Independent implementations: none. Recall and the baselines are short
   enough to check by construction.
3. Known-truth recovery: the generator `warm_taste` plants moments and a
   taste. The fitted moment rule rebuilds the planted moments, and the
   per-moment variant beats every baseline by the pass margin.
4. Frozen-data contracts: the generator regenerates bit-identically from
   its seed; reordered manifest rows give the same split bytes.
5. Stability guards: no label leak from the test year, no positives stop
   the engine, unreadable previews fail the year, a kept photo appears once.

## Files

| File | Covers |
|---|---|
| `conftest.py` | One synthetic library per worker; split, quality and thumb embeddings of all years |
| `test_data.py` | Manifest validation, split determinism, preview paths, year loading |
| `test_features.py` | dHash, sharpness and exposure, embedders, sha256 check, unreadable previews |
| `test_models.py` | Moments, rule recovery, PU mask, training years, K, selection, plan |
| `test_metrics.py` | Recall, baselines, test years, label-leak guard, backtest pass and fail, the measures of the motive variant |
| `test_pyproject.py` | The build pins: `[build-system]` and the `build` group agree |
| `test_simulations.py` | Regeneration, the bytes with trips, the planted favorites, planted trips that leave the other photos |
| `test_motives.py` | Motive clusters (complete linkage, copies across events, smallest fileid), the fixed tau and copy, the motive variant |
| `test_surprise.py` | The surprise budget, the quality floor, the stable draw |
| `test_scenes.py` | Scene ids and the gap limit, the cap with kept favorites, refill and surprise, the table column, the plan and the backtest |
| `test_transparency.py` | The photos table covers every photo; the shown file only grows |
| `test_trips.py` | Distances, home, trip detection on planted trips, events, the quota exponent and limits, the event selection, `params.yaml` overrides |
| `test_pipeline.py` | S5: the driver through the entry point: select, a rerun that reuses every row, evaluate, config checks (target, variant name, k, assisted years) |
| `test_golden.py` | The golden files of `test/golden/`: manifest rows of the selected photos, the outputs and the evaluate report of one small run, the manifest reader and the export column list |
| `test_run.py` | The per-photo cache of embed and quality, the checkpoint file, the split window |
| `test_host.py` | `export.sql` (with places in a rolled-back transaction) and `inventory.sql` on a stack, `photobook-apply.sh` diff and scope |
| `test_app.py` | The app's request endpoint, CSRF and stale-run rule, its page with reports and trips, and `photobook-bridge.sh` on a stack |
| `test_units.py` | The shell lines of the root units with stand-ins for `systemctl` and `systemd-run` |
| `test_scripts.py` | `photobook-run.sh` with stand-ins for podman, the engine and the bridge: status order, verdicts, failures, lock, engine and export flags, bad target |

## Reference numbers

- Recall, moment recall and the selections in the unit tests: by
  construction.
- `test_planted_taste_passes`: measured on `warm_taste` with seed 0 (recall@2fav
  0.79, margin +0.34 for variant `moment`). The bounds are the pass rule
  (margin at least 0.10) and recall at least 0.6, about twice the
  measured shortfall.
- `test_rule_recovers_planted_moments`: by construction of the generator
  (moments are hours apart, bursts seconds apart).
