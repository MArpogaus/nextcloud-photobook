[![](https://img.shields.io/github/actions/workflow/status/MArpogaus/nextcloud-photobook/test.yaml.svg?label=test&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/actions/workflows/test.yaml) [![](https://img.shields.io/github/actions/workflow/status/MArpogaus/nextcloud-photobook/image.yaml.svg?label=image&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/actions/workflows/image.yaml) [![](https://img.shields.io/badge/pre--commit-enabled-brightgreen.svg?logo=pre-commit&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/blob/main/.pre-commit-config.yaml)

# Nextcloud Photobook

## About The Project

Once a year a photo book: 200 to 500 suggestions from the 6,000 to 12,000 photos of a year, learned from the favorites of earlier books. The suggestions appear in Memories as the restricted tag `photobook-<year>`; the final choice stays a favorite.

- `sql/export.sql` exports the photo manifest of one Nextcloud user in a read-only session.
- The engine (`src/photobook`, DVC pipeline in `dvc.yaml`) runs in a container without network or capabilities. It embeds the 1024 previews with the SigLIP 2 vision tower, groups bursts into moments, trains a logistic regression on earlier favorites and picks at most one photo per moment.
- `host/photobook-apply.sh` sets the tag with `occ` and touches nothing else.

The design, its options and its open questions are in [docs/design.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/docs/design.md).

## Getting Started

### Installation

The image `ghcr.io/marpogaus/nextcloud-photobook` is built and signed by CI. For development:

``` bash
uv sync --extra develop
uv run --no-sync pytest
```

### Usage

Step 1 is the backtest: it shows whether the suggestions beat simple baselines on your earlier books. Run these commands on the host as `core`. They assume the service user `nextcloud` with home `/var/services/nextcloud` and are checked on the test VM first (S2).

``` bash
root-gate on --timer 12h
IMAGE=ghcr.io/marpogaus/nextcloud-photobook@sha256:<digest>
NC_USER=<your Nextcloud user id>
nc() { run0 systemd-run --machine=nextcloud@ --user --wait --pipe --collect --quiet "$@"; }
```

One-time setup: the state subvolume (out of snapshots and backups), the host scripts and the parameters.

``` bash
run0 -u nextcloud btrfs subvolume create /var/services/nextcloud/data/photobook
run0 -u nextcloud chmod 0700 /var/services/nextcloud/data/photobook
nc sh -c 'mkdir -p ~/bin && for f in photobook-run.sh photobook-apply.sh; do
  podman run --rm --network=none --entrypoint cat "$1" /opt/photobook/host/$f > ~/bin/$f
  chmod 0755 ~/bin/$f; done' sh "$IMAGE"
nc sh -c 'podman run --rm --network=none --entrypoint cat "$1" /opt/photobook/params.yaml \
  > ~/data/photobook/params.yaml' sh "$IMAGE"
```

Inventory (S1): photos, favorites and preview coverage per year. Write the years whose favorites match a printed book into `books.book_years` of `params.yaml`, and all years to process into `years`.

``` bash
nc sh -c 'podman run --rm --network=none --entrypoint cat "$1" /opt/photobook/sql/inventory.sql |
  podman exec -i -u postgres -e PGOPTIONS="-c default_transaction_read_only=on" nextcloud-db \
  psql -U nextcloud -d nextcloud -v ON_ERROR_STOP=1 -v uid="$2"' sh "$IMAGE" "$NC_USER"
run0 -u nextcloud vi /var/services/nextcloud/data/photobook/params.yaml
```

Start, follow, stop and read the backtest. It runs for hours and holds a shutdown inhibitor, so the staged reboot waits.

``` bash
run0 systemd-run --unit=photobook-backtest --collect \
  systemd-inhibit --what=shutdown --who=photobook --why=backtest \
  systemd-run --machine=nextcloud@ --user --unit=photobook-run --wait --pipe --collect \
  -p RuntimeMaxSec=36h -p MemoryMax=2G -p CPUQuota=300% -p CPUWeight=20 \
  --setenv=PHOTOBOOK_IMAGE="$IMAGE" --setenv=PHOTOBOOK_USER="$NC_USER" \
  /var/services/nextcloud/bin/photobook-run.sh evaluate
run0 journalctl _SYSTEMD_USER_UNIT=photobook-run.service -f       # follow
run0 systemctl --machine=nextcloud@ --user stop photobook-run      # stop
run0 journalctl _SYSTEMD_USER_UNIT=photobook-run.service -n 40     # result table
```

The last log line says `photobook: done evaluate`. The table above it shows "pass" or "fail" for variant `moment`. A stopped or failed run resumes at the year it was working on.

Step 2, after a pass, deploys the unit `host/nextcloud-photobook@.service` with the Ansible role. Each year: add the year to `years` and run `run0 systemctl start --no-block nextcloud-photobook@<year>.service`, then review Memories → Tags → `photobook-<year>`.

## Contributing

Commit messages follow Conventional Commits; see [CONTRIBUTING.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/CONTRIBUTING.md).

## License

Distributed under the [MIT License](https://github.com/MArpogaus/nextcloud-photobook/blob/main/LICENSE). The bundled SigLIP 2 weights are Apache-2.0.

## Contact

[Marcel Arpogaus](https://github.com/MArpogaus)
