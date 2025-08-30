from flask import Flask, request, jsonify, render_template, Response
from urllib.parse import quote_plus, urlparse
import feedparser
import requests
import trafilatura
import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import re
import os

app = Flask(__name__)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

def normalise_whitespace(s):
    return re.sub(r"\s+", " ", s or "").strip()

def split_sentences(text):
    if not text:
        return []
    text = normalise_whitespace(text)
    parts = re.split(r'(?<=[\.\?\!])\s+(?=[A-Z\"“])', text)
    return [p.strip(' "\'“”‘’') for p in parts if p.strip()]

def summarise_text(text, max_sentences=3, min_len=40):
    sents = split_sentences(text)
    if not sents:
        return ""
    filtered = [s for s in sents if len(s) >= min_len and not re.search(r"\b(I|we|you|my|our|opinion|column)\b", s, re.I)]
    candidates = filtered or sents
    return " ".join(candidates[:max_sentences])

def fetch_article(url, timeout=15):
    """Return (text, author) using trafilatura. Falls back to None on failure."""
    try:
        downloaded = trafilatura.fetch_url(url, timeout=timeout, no_ssl=True, user_agent=UA)
        if not downloaded:
            return None, None
        # Try JSON output for metadata (author)
        extracted_json = trafilatura.extract(downloaded, output_format="json", with_metadata=True, include_comments=False, include_tables=False)
        author = None
        text_only = None
        if extracted_json:
            data = json.loads(extracted_json)
            text_only = data.get("text")
            # authors may be a list or string
            auth = data.get("author")
            if isinstance(auth, list):
                author = ", ".join([str(a) for a in auth if a])
            elif isinstance(auth, str):
                author = auth
        if not text_only:
            text_only = trafilatura.extract(downloaded, include_comments=False, include_formatting=False, include_tables=False, with_metadata=False)
        return text_only, author
    except Exception:
        return None, None

def extract_quotes_about_person(text, person_name):
    if not text or not person_name:
        return []
    quotes = re.findall(r'“([^”]+)”|\"([^\"]+)\"|‘([^’]+)’|\'([^\']+)\'', text)
    quotes = [next(filter(None, grp)) for grp in quotes if any(grp)]
    person_norm = person_name.strip()
    last_name = person_norm.split()[-1] if " " in person_norm else person_norm
    out = []
    for q in quotes:
        qn = q.strip()
        if re.search(rf"\b{re.escape(person_norm)}\b", qn, re.I) or re.search(rf"\b{re.escape(last_name)}\b", qn, re.I):
            out.append(qn)
    seen = set(); deduped = []
    for q in out:
        key = q.lower()
        if key not in seen:
            deduped.append(q)
            seen.add(key)
    return deduped

def guess_outlet(entry):
    try:
        if hasattr(entry, "source") and getattr(entry.source, "title", None):
            return entry.source.title
    except Exception:
        pass
    try:
        netloc = urlparse(entry.link).netloc or ""
        return netloc.replace("www.", "")
    except Exception:
        return "Unknown outlet"

def parse_pub_date(entry):
    for attr in ("published_parsed","updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            try:
                return datetime(*t[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None

def google_news_rss_url(query, days):
    base = "https://news.google.com/rss/search"
    q = quote_plus(f'"{query}" when:{days}d')
    return f"{base}?q={q}&hl=en-GB&gl=GB&ceid=GB:en"

def within_date(pub_dt, start_date, end_date):
    d = pub_dt.date()
    return start_date <= d <= end_date

def search_news(subject, start_dt, end_dt, max_items=80):
    days_span = max(1, min(365, (end_dt.date() - start_dt.date()).days + 1))
    url = google_news_rss_url(subject, days_span)
    feed = feedparser.parse(url)
    results = []
    seen = set()
    start_date = start_dt.date()
    end_date = end_dt.date()
    for entry in feed.entries[:max_items]:
        link = getattr(entry, "link", None)
        if not link or link in seen:
            continue
        pub = parse_pub_date(entry) or datetime.utcnow().replace(tzinfo=timezone.utc)
        if not within_date(pub, start_date, end_date):
            continue
        seen.add(link)
        outlet = guess_outlet(entry)
        author = getattr(entry, "author", None)
        text, author2 = fetch_article(link)
        if (not author) and author2:
            author = author2
        summary_src = text or getattr(entry, "summary", "") or getattr(entry, "description", "")
        summary = summarise_text(summary_src, max_sentences=3)
        quotes = extract_quotes_about_person(text or "", subject)
        results.append({
            "date": pub.date().isoformat(),
            "title": normalise_whitespace(getattr(entry, "title", "")),
            "link": link,
            "outlet": outlet,
            "author": author or "—",
            "summary": summary,
            "quotes": quotes
        })
    grouped = {}
    for item in results:
        grouped.setdefault(item["date"], []).append(item)
    for d in grouped:
        grouped[d] = sorted(grouped[d], key=lambda x: (x["outlet"].lower(), x["title"].lower()))
    ordered = [{"date": d, "articles": grouped[d]} for d in sorted(grouped.keys(), reverse=True)]
    return ordered

@lru_cache(maxsize=256)
def cached_search(subject, start_iso, end_iso):
    try:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = datetime.fromisoformat(end_iso)
    except Exception:
        end_dt = datetime.utcnow()
        start_dt = end_dt - timedelta(days=7)
    return search_news(subject, start_dt, end_dt)

def render_markdown_report(subject, start_iso, end_iso, groups):
    lines = []
    lines.append(f"# Media Monitoring Report: {subject}")
    lines.append(f"_Date range: {start_iso} to {end_iso}_")
    lines.append("")
    for g in groups:
        lines.append(f"## {g['date']}")
        for a in g['articles']:
            title = a['title'] or 'Untitled'
            outlet = a['outlet'] or 'Unknown outlet'
            byline = a['author'] or '—'
            link = a['link']
            lines.append(f"**[{title}]({link})** — {outlet} · {byline}")
            if a['summary']:
                lines.append(f"> {a['summary']}")
            if a['quotes']:
                lines.append("**Quotes mentioning subject:**")
                for q in a['quotes']:
                    qtext = q.strip()
                    if not (qtext.startswith('“') or qtext.startswith('"')):
                        qtext = f'“{qtext}”'
                    lines.append(f"- {qtext}")
            lines.append("")
    return "\n".join(lines)

# ---------------- Routes ----------------

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/search", methods=["POST"])
def api_search():
    data = request.get_json(force=True)
    subject = data.get("subject", "").strip()
    start_date = data.get("start_date", "").strip()
    end_date = data.get("end_date", "").strip()
    if not subject:
        return jsonify({"error": "Subject is required."}), 400
    try:
        start_dt = datetime.fromisoformat(start_date) if start_date else datetime.utcnow() - timedelta(days=7)
        end_dt = datetime.fromisoformat(end_date) if end_date else datetime.utcnow()
    except Exception:
        return jsonify({"error": "Invalid date format. Use YYYY-MM-DD."}), 400
    if end_dt < start_dt:
        start_dt, end_dt = end_dt, start_dt
    results = search_news(subject, start_dt, end_dt)
    return jsonify({
        "subject": subject,
        "start_date": start_dt.date().isoformat(),
        "end_date": end_dt.date().isoformat(),
        "groups": results
    })

@app.route("/api/export", methods=["POST"])
def api_export():
    data = request.get_json(force=True)
    subject = data.get("subject", "").strip()
    start_date = data.get("start_date", "").strip()
    end_date = data.get("end_date", "").strip()
    if not subject:
        return jsonify({"error": "Subject is required."}), 400
    if not start_date or not end_date:
        end_dt = datetime.utcnow()
        start_dt = end_dt - timedelta(days=7)
        start_date = start_dt.date().isoformat()
        end_date = end_dt.date().isoformat()
    groups = cached_search(subject, start_date, end_date)
    md = render_markdown_report(subject, start_date, end_date, groups)
    fname = f"media_report_{re.sub(r'[^a-zA-Z0-9]+','_',subject)}_{start_date}_to_{end_date}.md"
    return Response(md, headers={
        "Content-Disposition": f"attachment; filename={fname}",
        "Content-Type": "text/markdown; charset=utf-8"
    })

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5050"))
    app.run(host="0.0.0.0", port=port, debug=True)
