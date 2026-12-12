# Photobook engine: Python environment from uv.lock, pinned SigLIP 2 vision
# weights and the pipeline files. Runs without network; see host/.
ARG PYTHON_IMAGE=docker.io/library/python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
	UV_LINK_MODE=copy \
	UV_PYTHON_DOWNLOADS=never \
	UV_PROJECT_ENVIRONMENT=/opt/photobook/venv
WORKDIR /src
COPY pyproject.toml uv.lock ./
# Wheels only, except antlr4-python3-runtime (dvc -> hydra-core), which has
# no wheel; uv.lock pins the hash of its source archive.
RUN uv sync --frozen --no-install-project
COPY README.md LICENSE ./
COPY src ./src
ARG VERSION=0.0.0
RUN SETUPTOOLS_SCM_PRETEND_VERSION=${VERSION} uv build --wheel --out-dir /tmp/dist \
	&& uv pip install --python /opt/photobook/venv/bin/python --no-deps /tmp/dist/*.whl
# timm/vit_base_patch16_siglip_224.v2_webli, Apache-2.0: the vision tower only.
ARG MODEL_REVISION=4c3661e5ac879a276ddc5ddc6d3f0ecc78fd5d82
ARG MODEL_SHA256=9106b0d8d9d02ea90fc3571fffd1557cf444736f695ee40b1e57c856bc3d9494
RUN python -c 'import sys, urllib.request; urllib.request.urlretrieve(*sys.argv[1:])' \
	"https://huggingface.co/timm/vit_base_patch16_siglip_224.v2_webli/resolve/${MODEL_REVISION}/model.safetensors" \
	/tmp/model.safetensors \
	&& echo "${MODEL_SHA256}  /tmp/model.safetensors" | sha256sum -c - \
	&& install -D -m 0644 /tmp/model.safetensors \
		/opt/photobook/models/siglip2-b16-v2-webli.safetensors

FROM ${PYTHON_IMAGE}
LABEL org.opencontainers.image.source="https://github.com/MArpogaus/nextcloud-photobook" \
	org.opencontainers.image.description="Photo book suggestions for Nextcloud" \
	org.opencontainers.image.licenses="MIT"
ENV PATH=/opt/photobook/venv/bin:$PATH \
	PYTHONDONTWRITEBYTECODE=1 \
	PYTHONUNBUFFERED=1 \
	HF_HUB_OFFLINE=1 \
	DVC_NO_ANALYTICS=1
COPY --from=build /opt/photobook /opt/photobook
COPY dvc.yaml params.yaml entrypoint.sh /opt/photobook/
COPY params /opt/photobook/params
COPY scripts /opt/photobook/scripts
COPY sql /opt/photobook/sql
COPY host /opt/photobook/host
ENTRYPOINT ["/opt/photobook/entrypoint.sh"]
