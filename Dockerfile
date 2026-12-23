FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

# the Codex CLI is a static binary published on the project's GitHub releases; both archives are pinned by digest
FROM python:3.12-slim AS codex
ARG TARGETARCH
ADD --checksum=sha256:191243322a421a9d6004051abae7258438566b726ac748d91a10c6aaf01bfeff \
    https://github.com/openai/codex/releases/download/rust-v0.177.4/codex-aarch64-unknown-linux-musl.tar.gz /tmp/arm64.tar.gz
ADD --checksum=sha256:ce7f935d57c42f85e579062da33705e99bd1f88dd174d2abd866db077e63d22c \
    https://github.com/openai/codex/releases/download/rust-v0.177.4/codex-x86_64-unknown-linux-musl.tar.gz /tmp/amd64.tar.gz
# the CLI's web search tool runs through its code-mode host, a separate binary in the same release
ADD --checksum=sha256:5137c24c435d6f1b1bc6961eb76774633e9672d4ae0ae4df915d021f2dac4dc4 \
    https://github.com/openai/codex/releases/download/rust-v0.177.4/codex-code-mode-host-aarch64-unknown-linux-musl.tar.gz /tmp/host-arm64.tar.gz
ADD --checksum=sha256:cef25d7c09536ee5cf7584e8fb0ace45c8ea589079919c6fcdc1dcca9a8190ae \
    https://github.com/openai/codex/releases/download/rust-v0.177.4/codex-code-mode-host-x86_64-unknown-linux-musl.tar.gz /tmp/host-amd64.tar.gz
# --build-arg CODEX=0 leaves the CLI (about 300 MB) out; the Codex provider then reports "CLI not installed"
ARG CODEX=1
RUN mkdir /out /tmp/host && if [ "$CODEX" = 1 ]; then tar -xzf /tmp/$TARGETARCH.tar.gz -C /tmp && tar -xzf /tmp/host-$TARGETARCH.tar.gz -C /tmp/host \
    && install -m 755 /tmp/codex-*-unknown-linux-musl /out/codex && install -m 755 /tmp/host/codex-code-mode-host-* /out/codex-code-mode-host; fi

# ffmpeg (LGPL-2.1, no GPL or nonfree parts) decodes browser recordings for voice: audio decoders and demuxers only, about 2 MB;
# the release tarball's GPG signature (FFmpeg release key FCF986EA15E6E293A5644F10B4322F04D67658D8) was checked before pinning
FROM python:3.12-slim AS ffmpeg
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev make xz-utils && rm -rf /var/lib/apt/lists/*
ADD --checksum=sha256:1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433 https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz /tmp/ffmpeg.tar.xz
RUN tar -xJf /tmp/ffmpeg.tar.xz -C /tmp && cd /tmp/ffmpeg-9.1 && ./configure --disable-everything --disable-autodetect --disable-doc \
    --disable-network --disable-ffplay --disable-ffprobe --disable-avdevice --disable-swscale --disable-asm --enable-small \
    --enable-protocol=file,pipe --enable-demuxer=matroska,ogg,wav,mov --enable-parser=opus,vorbis,aac \
    --enable-decoder=opus,vorbis,aac,pcm_s16le,pcm_f32le --enable-encoder=pcm_f32le --enable-muxer=pcm_f32le \
    --enable-filter=aresample,aformat,anull,atrim && make -j"$(nproc)" ffmpeg && strip ffmpeg && install -D ffmpeg /out/ffmpeg

FROM python:3.12-slim
RUN pip install --no-cache-dir reportlab==5.1.3 pypdfium2==5.15.2 anthropic==2.21.0 sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4
COPY --from=codex /out/ /usr/local/bin/
COPY --from=ffmpeg /out/ /usr/local/bin/
COPY --from=web /web/dist /srv/web
COPY LICENSE NOTICE THIRD_PARTY_NOTICES.md licenses/ /usr/share/licenses/job-hunt/
RUN useradd --uid 1000 --no-create-home --home-dir /tmp app
USER app
