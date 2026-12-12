[![](https://img.shields.io/github/actions/workflow/status/MArpogaus/nextcloud-photobook/test.yaml.svg?label=test&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/actions/workflows/test.yaml) [![](https://img.shields.io/github/actions/workflow/status/MArpogaus/nextcloud-photobook/image.yaml.svg?label=image&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/actions/workflows/image.yaml) [![](https://img.shields.io/badge/pre--commit-enabled-brightgreen.svg?logo=pre-commit&style=flat-square)](https://github.com/MArpogaus/nextcloud-photobook/blob/main/.pre-commit-config.yaml)

# Nextcloud Photobook

## About The Project

Once a year a photo book: 200 to 500 suggestions from the 6,000 to
12,000 photos of a year. The suggestions learn from the favorites of
earlier books. They appear in Memories as the restricted tag
`photobook-<year>`. The final choice stays a favorite.

- `sql/export.sql` exports the photo manifest of one Nextcloud user in a
  read-only session.
- The engine (`src/photobook`, DVC pipeline in `dvc.yaml`) runs in a
  container without network or capabilities. It embeds the 1024 previews
  with the SigLIP 2 vision tower and groups bursts into moments. Then it
  trains a logistic regression on earlier favorites and picks at most
  one photo per moment. It also finds the trips of the year from the GPS
  positions and counts the suggestions per trip. The variant `event`
  keeps one trip from taking more than its share.
- `host/photobook-apply.sh` sets the tag with `occ` and touches nothing
  else.
- The Nextcloud app (`app/photobook`) shows the last run, its trips and
  the backtest in the administration settings and requests a run. A root
  path unit on the host reads the request and starts the run. Its
  install is in docs/operations.md, section "The app".

The design and its options are in
[docs/design.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/docs/design.md),
the next steps and the feature backlog in
[docs/backlog.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/docs/backlog.md).

## Getting Started

### Installation

CI builds and signs the image `ghcr.io/marpogaus/nextcloud-photobook`.
The host needs only the one-time setup in docs/operations.md. The
development setup is in
[CONTRIBUTING.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/CONTRIBUTING.md).

### Usage

First run the backtest on the host. It shows whether the suggestions
beat simple baselines on your earlier books. After a pass, step 2
installs the unit. Then start the yearly run with "Suggest photos" in
the app, or on the host:

``` bash
run0 systemctl start --no-block nextcloud-photobook@2026.service
```

Then review Memories, Tags, `photobook-2026`. The setup, the backtest
and the logs are in
[docs/operations.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/docs/operations.md).

## Contributing

Commit messages follow Conventional Commits; see
[CONTRIBUTING.md](https://github.com/MArpogaus/nextcloud-photobook/blob/main/CONTRIBUTING.md).

## Use of LLM Coding Tools

This project was developed with the help of LLM coding assistants. The authors reviewed and take responsibility for all content.

## License

Distributed under the [MIT
License](https://github.com/MArpogaus/nextcloud-photobook/blob/main/LICENSE).
The bundled SigLIP 2 weights are Apache-2.0.

## Contact

[Marcel Arpogaus](https://github.com/MArpogaus)
