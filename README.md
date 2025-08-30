# Media Monitor — Ready-to-Upload

This folder is ready for **drag-and-drop deployment** (no terminal needed).

## Option A — Hugging Face Spaces (free, Docker)
1) Create a **Space** → **SDK: Docker** → **Public**.
2) Upload all files from this folder.
3) In your Space, open `README.md` and paste this **at the very top**:
```
---
title: Media Monitor
sdk: docker
app_port: 5050
---
```
4) Save/Commit → the Space will build. When green, open the Space URL.

## Option B — GitHub → Render (free)
1) Create a GitHub repo (e.g., `media-monitor`).
2) Upload all files from this folder via **Add file → Upload files**.
3) On Render → **New → Web Service** → connect the repo.
4) Render detects the Dockerfile → choose **Free** plan → Deploy.

## Local run (optional)
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
# open http://localhost:5050
```

### What it does
- Subject search + date range
- Searches mainstream coverage via Google News RSS
- Results grouped by date
- Headline, outlet (links to original), and byline (if available)
- Neutral ~3-line summary per article
- Extracts quotes that include the subject’s name
- Export to Markdown
