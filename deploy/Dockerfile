# Gink server: sign-in, AI, sync, payments, images, voices -- and Gink on the web at /app.
# Build from the PROJECT ROOT:  docker build -f deploy/Dockerfile -t gink-server .
FROM python:3.12-slim
WORKDIR /srv
# a font with every letter, for the PDFs Gink makes and converts (0.1.170: file_maker.py, file_editor.py)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY deploy/requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
# the server runs as this unprivileged user, never as root (deploy/start.py hands it the data disk first)
RUN useradd --system --uid 10001 --user-group --home-dir /srv --shell /usr/sbin/nologin gink
# backend_server.py (+ billing_catalog.py) run on their own, without the rest of the app.
COPY src/ginkassistant/services/backend_server.py ./backend_server.py
# billing: country detection, prices and payment methods (imported by backend_server.py)
COPY src/ginkassistant/services/billing_catalog.py ./billing_catalog.py
# Gink on the web (/app): the safe formatter and the pre-built web app (tools/build_web_app.py)
COPY src/ginkassistant/services/markdown_render.py ./markdown_render.py
# code blocks read the way they were meant, and plain words for emails (0.1.166; markdown_render.py imports it)
COPY src/ginkassistant/services/md_fences.py ./md_fences.py
COPY src/ginkassistant/services/attachments.py ./attachments.py
# real-time information in answers (weather, time, currency...): backend_server._add_live_context
COPY src/ginkassistant/services/live_info.py ./live_info.py
# big files on disk or in object storage (Cloudflare R2, Backblaze B2, S3): backend_server._blob_module
COPY src/ginkassistant/services/blob_store.py ./blob_store.py
# Media Studio's looks and ideas, the same in the apps, the web app and the API
COPY src/ginkassistant/services/image_ideas.py ./image_ideas.py
# what counts as a memory worth offering, and which facts replace older ones (web app, API)
COPY src/ginkassistant/services/memory_rules.py ./memory_rules.py
# each chat's own memory (0.1.166): /memory/chat and /v1/chat/memory
COPY src/ginkassistant/services/chat_memory.py ./chat_memory.py
# what Gink does with a photo (every client): works out what it needs, careful with health and patients
COPY src/ginkassistant/services/vision_rules.py ./vision_rules.py
# real maps (0.1.160): Gink's map style for /vmap/style.json; Gink's own links for Genie's prompt
COPY src/ginkassistant/services/map_style.py ./map_style.py
# Places with their details: the full map (0.1.174)
COPY src/ginkassistant/services/places.py ./places.py
COPY src/ginkassistant/services/about_gink.py ./about_gink.py
# reading for answers (0.1.161): pasted pages, GitHub code
COPY src/ginkassistant/services/web_reader.py ./web_reader.py
COPY src/ginkassistant/services/code_reader.py ./code_reader.py
# any link, seen and read (0.1.164): which site and kind, official previews, the shield (web_reader.py imports it)
COPY src/ginkassistant/services/link_kinds.py ./link_kinds.py
# a video a link leads to, watched whole (0.1.166; web_reader.py imports it; ffmpeg from imageio-ffmpeg)
COPY src/ginkassistant/services/video_watch.py ./video_watch.py
# Live News that shows what it says (0.1.166): each story with its own video, and the player page
COPY src/ginkassistant/services/news_stories.py ./news_stories.py
# the morning briefing (0.1.171): /briefing for Gink on the web, /v1/briefing for developers -- the apps' own builder
COPY src/ginkassistant/services/briefing.py ./briefing.py
# research beyond the open web (0.1.172): papers, books, code history, open media and data, public figures -- each
# record with its metadata, relations and licence (chat, agents' research_sources, /v1/research, /v1/sources)
COPY src/ginkassistant/services/knowledge_sources.py ./knowledge_sources.py
# low internet (0.1.173): answers that continue after a dropped connection, requests done once (Idempotency-Key),
# large files in parts (encrypted; the key in memory only)
COPY src/ginkassistant/services/resumable.py ./resumable.py
COPY src/ginkassistant/services/big_files.py ./big_files.py
# every request fitted into the AI model's limits (0.1.163): long chats, artifacts, plain-words refusals
COPY src/ginkassistant/services/context_fit.py ./context_fit.py
# long chats read whole (0.1.170): their older turns folded, not left out (context_fit.py imports it)
COPY src/ginkassistant/services/chat_reader.py ./chat_reader.py
# files everywhere (0.1.170): read, changed in their own format, converted and made -- /files/*, /v1/files/*, Genie, agents
COPY src/ginkassistant/services/file_editor.py ./file_editor.py
COPY src/ginkassistant/services/file_maker.py ./file_maker.py
# audio and voice notes (0.1.172): trimmed, cut, sped up, cleaned, converted; speech made as MP3/OGG (file_editor imports it)
COPY src/ginkassistant/services/audio_editor.py ./audio_editor.py
# the Workspace's projects (0.1.169): kinds, limits and what a project's chat or agent reads
COPY src/ginkassistant/services/projects.py ./projects.py
# agents work out numbers exactly (0.1.169): the calculate tool
COPY src/ginkassistant/services/safe_math.py ./safe_math.py
# running code safely (0.1.169): Python and JavaScript in WebAssembly -- on by default since 0.1.172, once the server's
# own self-check passes (GINK_CODE_SANDBOX=off turns it off). Its runtimes are fetched here, checked against pinned
# SHA-256 hashes and compiled once (a failed download just leaves it off).
COPY src/ginkassistant/services/code_sandbox.py ./code_sandbox.py
COPY tools/fetch_sandbox.py /tmp/gink-fetch/tools/fetch_sandbox.py
COPY src/ginkassistant/services/code_sandbox.py /tmp/gink-fetch/src/ginkassistant/services/code_sandbox.py
RUN python /tmp/gink-fetch/tools/fetch_sandbox.py /srv/sandbox --precompile --optional && rm -rf /tmp/gink-fetch
ENV GINK_SANDBOX_DIR=/srv/sandbox
COPY src/ginkassistant/services/web_app ./web_app
# server-only libraries (0.1.161: Mermaid for diagram artifacts) -- not in the apps' packages
COPY deploy/vendor ./vendor
# starts the server as "gink" (Render mounts /var/data owned by root: this hands it over, then drops root)
COPY deploy/start.py ./start.py
RUN chown -R gink:gink /srv
ENV PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
# Docker's own check (Render uses healthCheckPath: /health from render.yaml)
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/health', timeout=4)"]
CMD ["python", "start.py"]
