"""Builds Melo-Project-Overview.pdf (plain overview report)."""
import os
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Melo-Project-Overview.pdf")
ROSE, INK, CREAM = colors.HexColor("#E8749B"), colors.HexColor("#2E2A3B"), colors.HexColor("#F7F3D8")

ss = getSampleStyleSheet()
body = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK)
bul = ParagraphStyle("bu", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2)
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=14, textColor=ROSE, spaceBefore=12, spaceAfter=6)
title = ParagraphStyle("t", parent=body, fontName="Helvetica-Bold", fontSize=28, leading=32, textColor=ROSE)
sub = ParagraphStyle("s", parent=body, fontSize=12, textColor=INK, spaceAfter=10)
cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=11)
cellb = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold")


def P(t):
    return Paragraph(t, body)


def B(items):
    return [Paragraph(i, bul, bulletText="•") for i in items]


def table(rows, widths):
    data = [[Paragraph(str(c), cellb if r == 0 else cell) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CFC9A8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("BACKGROUND", (0, 0), (-1, 0), CREAM)]))
    return t


s = []
s += [Spacer(1, 40 * mm), Paragraph("Melo", title),
      Paragraph("Content-based music recommender &mdash; detailed project report", sub),
      P("An AIML mini-project: quiz &rarr; taste profile &rarr; 15-song playlist &rarr; taste map. "), PageBreak()]

s += [Paragraph("1. Overview", h1),
      P("Melo is a content-based music recommender with a cozy pixel-handheld web UI. You pick 5 artists and answer "
        "5 vibe questions. It builds a taste profile, returns a 15-song playlist that is relevant but varied, assigns "
        "a taste archetype, and places you on a pixel-cat &ldquo;orbit&rdquo; map of the catalogue.")]

s += [Paragraph("2. Data", h1), table([
    ["Item", "Detail"],
    ["Source", "Kaggle Spotify Tracks Dataset (data/raw/dataset.csv): 114,000 rows, 125 genres"],
    ["Why static", "Spotify restricted audio-feature API access for new apps in late 2024"],
    ["Cleaning", "Drops missing artist/title, duplicates (by track id and title+artist, keeping the most popular), "
                 "popularity below 20, and durations outside 1&ndash;10 minutes"],
    ["Result", "About 63.7k tracks in tracks_final.csv"],
    ["Artist photos", "49 images from Deezer free API, cached locally; initial-avatars as fallback"]],
    [32, 138])]

s += [Paragraph("3. ML pipeline", h1), Paragraph("<b>Features</b> (src/build_artifacts.py)", body)]
s += B(["<b>Audio vector (X_audio):</b> 9 min-max scaled features: danceability, energy, loudness, speechiness, "
        "acousticness, instrumentalness, liveness, valence, tempo.",
        "<b>Combined vector (X):</b> audio plus genre one-hot at weight 0.5; used for clustering, the map and diversity.",
        "<b>Text vector (tfidf):</b> TF-IDF over genre and artist tokens, each artist as one token.",
        "<b>Clustering:</b> K-Means, 10 clusters, auto-named from drive, mood, texture and top genre "
        "(e.g. &ldquo;High-Energy Upbeat Ska&rdquo;).",
        "<b>Map:</b> PCA to 20 dimensions, then UMAP to 2D (precomputed; takes a few minutes)."])
s += [Spacer(1, 4), Paragraph("<b>Recommendation</b> (src/recommend.py, RecSys class)", body)]
s += B(["<b>1. Seeds:</b> the 20 most popular tracks of each picked artist.",
        "<b>2. Taste vector:</b> mean of the seed tracks.",
        "<b>3. Quiz blend:</b> each answer sets target values for some audio features (e.g. &ldquo;party&rdquo; "
        "sets energy and danceability 0.85); the taste vector is blended toward them with beta = 0.45. "
        "Answers can also add a +0.08 bonus to matching genres.",
        "<b>4. Hybrid score:</b> 0.7 &times; cosine(audio) + 0.3 &times; cosine(TF-IDF).",
        "<b>5. Candidates:</b> top 200, excluding tracks featuring a picked artist (discovery, not repeats).",
        "<b>6. MMR re-ranking:</b> lambda = 0.7 trades relevance against redundancy; max 2 tracks per artist; "
        "near-duplicate titles dropped.",
        "<b>7. Outputs:</b> three meters (hype from energy, joy from valence, calm from acousticness), a mainstream "
        "score, an archetype (dominant cluster), an orbit position (similarity-weighted centroid) and a &ldquo;why&rdquo; "
        "line per track."])

s += [Paragraph("4. Evaluation", h1),
      P("src/evaluate.py simulates 300 users, each with a known &ldquo;true taste&rdquo; cluster, 5 picked artists and "
        "25 held-out liked songs, and measures how well each method recovers them."),
      Spacer(1, 4), table([
          ["Method", "HitRate@15", "Precision@15", "Diversity", "Genre spread"],
          ["Random", "0.007", "0.000", "0.249", "13.99"],
          ["Popularity-only", "0.000", "0.000", "0.162", "10.0"],
          ["Cosine (audio)", "0.070", "0.005", "0.086", "10.4"],
          ["Cosine + MMR", "0.077", "0.006", "0.115", "13.8"],
          ["Hybrid + MMR (shipped)", "0.047", "0.004", "0.070", "2.5"]], [55, 28, 30, 28, 29]),
      Spacer(1, 6)]
s += B(["Every personalized method beats random and popularity-only, which validates the approach.",
        "The shipped hybrid scores lower than audio-only: the TF-IDF side concentrates results into about 2.5 genres, "
        "lowering hit rate and variety. A higher alpha, or audio + MMR, would score better on these metrics.",
        "Hit rate is a harsh metric here because the held-out songs are a tiny random sample of a cluster."])

s += [Paragraph("5. Backend (app/main.py, FastAPI)", h1),
      P("Everything is loaded once at startup (hence a 30&ndash;60 second boot); requests are then fast."),
      Spacer(1, 4), table([
          ["Endpoint", "Purpose"],
          ["GET /api/artists", "50-artist quiz grid with genre and image"],
          ["GET /api/quiz", "Quiz config from quiz.json"],
          ["POST /api/recommend", "Playlist, meters, archetype, orbit position, folder style, generated name (e.g. drive-happy-62)"],
          ["POST /api/feedback", "Appends thumbs up/down to feedback.jsonl"]], [45, 125])]

s += [Paragraph("6. Frontend (app/static/)", h1),
      P("Vanilla JavaScript with a hash router, no framework; pixel theme in pixel.css and pages.css.")]
s += B(["<b>mix:</b> artist grid with search and shuffle, 5 emoji multiple-choice questions, a &ldquo;brewing&rdquo; "
        "animation, then the result with archetype, 15 tracks, genre tags, Spotify search links and hearts.",
        "<b>stash:</b> saved playlists as pixel folders (localStorage), with sorting and search.",
        "<b>orbit:</b> taste map shaped like a running cat; cells coloured by cluster, hover finds a real song, click "
        "adds it to a mix. Fully client-side from orbit_grid.json (160&times;100 grid, 512 KB).",
        "<b>Chrome:</b> parade of cat sprites, mascot, HUD (clock, meters, XP) and optional 8-bit sound effects.",
        "<b>Cat art</b> is generated by scripts from reference images in data/refs/."])

s += [Paragraph("7. Report, tooling and stack", h1)]
s += B(["report/build_report.py (+ report_base.py, make_figs.py) builds the styled project-report PDF.",
        "run.ps1 starts the server; .claude/launch.json defines the preview server.",
        "<b>Stack:</b> Python 3.13, pandas, numpy, scikit-learn, umap-learn, FastAPI, uvicorn, pydantic, joblib, "
        "matplotlib, requests; plain HTML/CSS/JS frontend."])

s += [Paragraph("8. Issues and loose ends", h1)]
s += B(["<b>Python mismatch:</b> venv packages were built for 3.13 but the venv ran 3.14 (cause of the import errors).",
        "<b>Outdated README:</b> still lists /api/spectrum and a Spectrum page, and the old name; recommend.py keeps "
        "unused spectrum() and recommend() methods.",
        "<b>Hybrid weighting:</b> default alpha = 0.7 underperforms audio-only in the evaluation.",
        "<b>Naming:</b> the project is called melo everywhere.",
        "<b>No git history yet;</b> data/processed holds about 125 MB of generated artifacts, so decide what to ignore.",
        "<b>Unused:</b> notebooks/ is empty; data/cat.png and data/refs/ only feed the sprite scripts.",
        "<b>OneDrive</b> can corrupt or slow a large venv and the roughly 70 MB model file."])


def footer(c, d):
    c.saveState()
    c.setFont("Helvetica", 8)
    c.setFillColor(INK)
    c.drawString(20 * mm, 10 * mm, "Melo · Project overview")
    c.drawRightString(190 * mm, 10 * mm, str(d.page))
    c.restoreState()


SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                  bottomMargin=18 * mm, title="Melo - Project overview", author="Melo").build(
    s, onFirstPage=footer, onLaterPages=footer)
print(OUT)
