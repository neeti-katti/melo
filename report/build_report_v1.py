# -*- coding: utf-8 -*-
"""
build_report.py - Melo project report, built on the pastel-report-style system.
Run:  .venv\\Scripts\\python.exe report\\build_report.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import report_base as rb
from report_base import (Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether,
                         ParagraphStyle, cm, HexColor)
from reportlab.platypus import Image
from reportlab.lib.utils import ImageReader

# ---- config ---------------------------------------------------------------
rb.REPORT_TAG = "PROJECT REPORT"
rb.REPORT_LABEL = "Melo · Music recommender"
rb.FOOTER_ORG = "Melo  ·  AIML mini-project"
rb.OUTPUT_PATH = os.path.join(HERE, "Melo-Report.pdf")

PLOTS = os.path.join(HERE, "figs")   # palette-matched figures from make_figs.py

# ---- extra styles / helpers in the same visual language -------------------
S_CAP = ParagraphStyle("cap", fontName="Helvetica", fontSize=8.2, leading=11.5,
                       textColor=rb.BROWN_SOFT, alignment=1, spaceBefore=6)
S_TH = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=8.4, leading=11,
                      textColor=rb.ROSE, alignment=1)
S_THL = ParagraphStyle("thl", parent=S_TH, alignment=0)
S_TD = ParagraphStyle("td", fontName="Helvetica", fontSize=9, leading=12,
                      textColor=rb.INK, alignment=1)
S_TDL = ParagraphStyle("tdl", parent=S_TD, alignment=0)
S_TDB = ParagraphStyle("tdb", parent=S_TDL, fontName="Helvetica-Bold", textColor=rb.ROSE)
S_FORMULA = ParagraphStyle("formula", fontName="Helvetica-Bold", fontSize=11, leading=16,
                           textColor=rb.BROWN_DARK, alignment=1)


def plot_card(filename, caption, imgw=12.6 * cm):
    path = os.path.join(PLOTS, filename)
    iw, ih = ImageReader(path).getSize()
    img = Image(path, width=imgw, height=imgw * ih / iw)
    box = rb.outline_box([img, Paragraph(caption, S_CAP)], colWidth=imgw + 0.9 * cm, pad=12)
    centered = Table([[box]], colWidths=[15.4 * cm])
    centered.setStyle(TableStyle([("ALIGN", (0, 0), (0, 0), "CENTER"),
                                  ("LEFTPADDING", (0, 0), (0, 0), 0),
                                  ("RIGHTPADDING", (0, 0), (0, 0), 0)]))
    return KeepTogether([centered, Spacer(1, 10)])


def metrics_table(headers, rows, best_row):
    """A clean data table in the house style: rose header, hairline row lines, white fill."""
    head = [Paragraph(headers[0], S_THL)] + [Paragraph(h, S_TH) for h in headers[1:]]
    data = [head]
    for r in rows:
        name_style = S_TDB if r[0] == best_row else S_TDL
        data.append([Paragraph(r[0], name_style)] + [Paragraph(c, S_TD) for c in r[1:]])
    col0 = 4.3 * cm
    rest = (15.4 * cm - col0) / (len(headers) - 1)
    t = Table(data, colWidths=[col0] + [rest] * (len(headers) - 1))
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 1, rb.ROSE_LIGHT),       # under header
        ("LINEBELOW", (0, 1), (-1, -2), 0.5, rb.HAIRLINE),      # between rows
    ]
    best_i = [i for i, r in enumerate(rows) if r[0] == best_row]
    if best_i:
        bi = best_i[0] + 1
        style.append(("BACKGROUND", (0, bi), (-1, bi), HexColor("#FBF4F7")))  # faint rose tint
    t.setStyle(TableStyle(style))
    return rb.outline_box([t], pad=4)


# ===========================================================================
doc = rb.build_doc()
story = rb.cover_story(
    title_lines=["Melo", "A Content-Based Music Recommender"],
    subtitle="Turning a five-question quiz and a handful of favourite artists into a "
             "diverse 15-song playlist, a taste archetype, and a map of the whole catalogue.",
    meta_line="AIML mini-project  ·  Content-based filtering, MMR diversity & UMAP  ·  October 2026",
)

# ---- 1. Introduction ------------------------------------------------------
story.append(rb.section_header("1", "Introduction", "What Melo does and why"))
story.append(Paragraph(
    "Melo is a content-based music recommender built as an AIML mini-project. Instead of "
    "asking the listener for numbers or sliders, it reads five plain multiple-choice questions "
    "(mood, energy, setting, instrumentation and vocals) together with a few artists the person "
    "likes, and returns a 15-song playlist tuned to that taste. Alongside the playlist it names a "
    "“taste archetype”, places the listener on a 2D map of the entire catalogue, and "
    "explains in one line why each track was chosen.", rb.S_BODY))
story.append(Paragraph(
    "The design goal is the classic recommender trade-off: results that are relevant to the "
    "person's taste, but diverse enough to feel like discovery rather than a list of near-"
    "duplicates. The system also had to run as a self-contained, offline-safe demo, so every "
    "expensive step (clustering, the 2D embedding, the hover map) is precomputed once rather "
    "than at request time.", rb.S_BODY))
story.append(Spacer(1, 10))
story.append(rb.stat_row([
    ("63,676", "tracks in the cleaned catalogue"),
    ("15", "songs per playlist, at most 2 per artist"),
    ("10", "taste clusters / archetypes"),
]))
story.append(Spacer(1, 16))
story.append(Paragraph("The pipeline at a glance", rb.S_H2))
story.extend(rb.flow_diagram(
    ["5-question quiz + artists", "Taste vector", "Hybrid scoring + MMR"],
    dashboard_label="15-song playlist  ·  archetype  ·  taste map",
    accent_index=2,
))
story.append(PageBreak())

# ---- 2. Related work ------------------------------------------------------
story.append(rb.section_header("2", "Related work", "The ideas Melo builds on"))
story.append(Paragraph("Content-based filtering", rb.S_H2))
story.append(Paragraph(
    "Content-based recommenders represent each item as a feature vector and score candidates by "
    "their similarity to a profile built from what the user already likes. Melo follows this "
    "approach directly: tracks become vectors of audio features plus genre and artist text, and "
    "candidates are ranked by cosine similarity to a taste vector. This avoids the cold-start "
    "problem that collaborative methods face for new items, at the cost of limited serendipity.", rb.S_BODY))
story.append(Paragraph("Diversity-aware re-ranking (MMR)", rb.S_H2))
story.append(Paragraph(
    "Ranking purely by similarity tends to return redundant results. Maximal Marginal Relevance "
    "(Carbonell &amp; Goldstein, 1998) re-ranks candidates to balance relevance against novelty, "
    "selecting each next item to be relevant to the query yet dissimilar to what has already been "
    "picked. Melo uses MMR to spread the playlist across moods, artists and genres.", rb.S_BODY))
story.append(Paragraph("Hybrid audio-plus-text and the taste map", rb.S_H2))
story.append(Paragraph(
    "To combine the numeric audio signal with categorical genre and artist information, Melo "
    "blends cosine similarity over scaled audio features with cosine similarity over a TF-IDF "
    "representation of genre and artist tokens. For the “orbit” map, it reduces the "
    "feature space to two dimensions with UMAP (McInnes, Healy &amp; Melville, 2018), which "
    "preserves local neighbourhood structure well and is fast enough to embed the full catalogue.", rb.S_BODY))
story.append(PageBreak())

# ---- 3. Dataset & preprocessing ------------------------------------------
story.append(rb.section_header("3", "Dataset and preprocessing",
                               "From 114k raw rows to a clean 63.7k-track catalogue"))
story.append(Paragraph(
    "The catalogue comes from the public Spotify Tracks Dataset, which holds roughly 114,000 "
    "tracks spanning 125 genres, each row carrying nine audio features (danceability, energy, "
    "loudness, speechiness, acousticness, instrumentalness, liveness, valence and tempo) plus "
    "metadata such as artist, popularity and duration. The dataset is known to contain many "
    "near-duplicate rows — about 24,000 tracks appear more than once under different genre "
    "labels — so de-duplication was a necessary first step, not an optional clean-up.", rb.S_BODY))
story.append(Paragraph("Cleaning pipeline", rb.S_H2))
story.extend(rb.bullets([
    "Dropped index/unnamed columns and rows with missing audio features.",
    "De-duplicated by track id, then by (track name, primary artist) to collapse re-releases.",
    "Kept tracks with popularity of at least 20 and a duration between 60 and 600 seconds, "
    "removing obscure entries, silence and long non-songs.",
    "Result: 63,676 tracks across 114 genres, each with a stable id used throughout the pipeline.",
]))
story.append(Spacer(1, 10))
story.append(rb.stat_row([
    ("114k → 63.7k", "tracks after cleaning"),
    ("9", "audio features used"),
    ("114", "genres retained"),
]))
story.append(Spacer(1, 14))
story.append(plot_card("genres.png",
                       "Figure 1 — Track counts across the most common genres in the cleaned catalogue.",
                       imgw=13.4 * cm))
story.append(PageBreak())

# ---- 4. Methodology -------------------------------------------------------
story.append(rb.section_header("4", "Methodology", "Features, scoring, diversity and the quiz"))
story.append(Paragraph("Feature engineering", rb.S_H2))
story.append(Paragraph(
    "The nine audio features are scaled to a common 0-1 range with a min-max scaler so no single "
    "feature dominates the distance. Genre is added as a weighted one-hot block (weight 0.5) so "
    "it nudges rather than overwhelms the audio signal. Separately, a TF-IDF matrix is built over "
    "genre and artist tokens, giving a 12,189-term text representation that captures "
    "“who and what style” a track is, independent of its sound.", rb.S_BODY))
story.append(Paragraph("Hybrid similarity", rb.S_H2))
story.append(Paragraph(
    "A candidate track is scored as a weighted blend of two cosine similarities to the taste "
    "vector — one over audio features, one over the TF-IDF text:", rb.S_BODY))
story.append(Spacer(1, 4))
story.append(rb.outline_box([Paragraph(
    "score  =  alpha &#215; cos(audio)  +  (1 &#8722; alpha) &#215; cos(text)", S_FORMULA)],
    colWidth=15.0 * cm, pad=12, border=rb.ROSE_LIGHT))
story.append(Spacer(1, 8))
story.append(Paragraph(
    "The audio weight alpha defaults to 0.7. The top-scoring candidates then pass through a "
    "diversity stage before the final 15 are chosen.", rb.S_BODY))
story.append(Paragraph("Diversity, clusters and the map", rb.S_H2))
story.extend(rb.bullets([
    "<b>MMR re-ranking</b> (lambda = 0.7) trades relevance against novelty, capped at 2 songs "
    "per artist, with near-duplicate titles and the seed artists themselves excluded so the list "
    "is genuine discovery.",
    "<b>K-Means (k = 10)</b> over the feature space defines ten taste clusters, each auto-named "
    "into a human-readable archetype (for example “High-Energy Upbeat Ska”).",
    "<b>PCA(20) then UMAP(2D)</b> projects every track to a point on the taste map; this embedding "
    "is precomputed and reused, never recomputed per request.",
]))
story.append(Paragraph("Turning the quiz into numbers", rb.S_H2))
story.append(Paragraph(
    "Each quiz option carries target values for a few audio features plus optional genre hints. "
    "The chosen options are averaged into a quiz target, which is blended with the artist profile "
    "as taste = (1 &#8722; beta) &#215; artist + beta &#215; quiz, with beta = 0.45, and tracks in "
    "a hinted genre get a small similarity bonus. This makes the quiz a friendly front-end to the "
    "same feature vector the recommender already uses.", rb.S_BODY))
story.append(PageBreak())

# ---- 5. System design -----------------------------------------------------
story.append(rb.section_header("5", "System design", "A cached backend and a precomputed front-end"))
story.append(Paragraph(
    "Melo runs as a FastAPI service with a lightweight browser front-end. All heavy artifacts "
    "— the scaled feature matrix, the TF-IDF matrix, the trained scaler/K-Means/UMAP models, "
    "and the precomputed hover-map grid — are loaded once at startup and held in memory, so a "
    "recommendation request is just a few matrix operations and returns in well under a second.", rb.S_BODY))
story.append(Spacer(1, 14))
story.extend(rb.flow_diagram(
    ["Quiz UI (browser)", "FastAPI /api/recommend", "RecSys (cached artifacts)"],
    dashboard_label="Playlist  ·  meters  ·  archetype  ·  orbit position",
    accent_index=1,
))
story.append(Spacer(1, 16))
story.append(Paragraph("Three screens", rb.S_H2))
story.extend(rb.bullets([
    "<b>Mix</b> — pick artists, answer the five questions, and get the playlist with a "
    "per-track “why” explanation.",
    "<b>Stash</b> — every generated playlist is saved locally as a labelled card the listener "
    "can reopen, rename or delete.",
    "<b>Orbit</b> — a canvas taste map of the whole catalogue, coloured by cluster, where "
    "hovering surfaces nearby songs and marks where the listener's taste sits.",
]))
story.append(PageBreak())

# ---- 6. Results & evaluation ---------------------------------------------
story.append(rb.section_header("6", "Results and evaluation",
                               "Offline comparison against four baselines"))
story.append(Paragraph(
    "The recommender was evaluated offline over 300 simulated users. For each user a held-out "
    "favourite is hidden, a playlist is generated, and five metrics are recorded: Hit Rate@15 "
    "(did the held-out track return), Precision@15, intra-list diversity, catalogue coverage, and "
    "the average number of distinct genres per list. Five strategies were compared.", rb.S_BODY))
story.append(Spacer(1, 10))
story.append(metrics_table(
    ["Method", "HR@15", "Prec@15", "Diversity", "Coverage", "Genres/list"],
    [["Random", "0.007", "0.000", "0.249", "0.068", "13.99"],
     ["Popularity-only", "0.000", "0.000", "0.162", "0.000", "10.00"],
     ["Cosine (audio)", "0.070", "0.005", "0.086", "0.041", "10.38"],
     ["Cosine + MMR", "0.077", "0.006", "0.115", "0.033", "13.80"],
     ["Hybrid (audio+TF-IDF) + MMR", "0.047", "0.004", "0.070", "0.057", "2.50"]],
    best_row="Cosine + MMR"))
story.append(Spacer(1, 12))
story.append(rb.stat_row([
    ("0.077", "best Hit Rate@15 (Cosine + MMR)"),
    ("+33%", "genre spread added by MMR"),
    ("300", "simulated users"),
]))
story.append(Spacer(1, 14))
story.append(Paragraph("What the numbers say", rb.S_H2))
story.extend(rb.bullets([
    "<b>Cosine + MMR is the strongest</b> on both Hit Rate and Precision, and clearly beats the "
    "random and popularity baselines.",
    "<b>MMR earns its place:</b> adding it to plain cosine lifts genre spread from 10.4 to 13.8 "
    "distinct genres per list (about +33%) while slightly improving accuracy, not hurting it.",
    "<b>The hybrid signal backfires here:</b> mixing in TF-IDF drops Hit Rate from 0.077 to 0.047 "
    "and collapses genre spread to 2.5, because the artist/genre tokens over-concentrate each list "
    "into a single style.",
]))
story.append(Spacer(1, 10))
story.append(plot_card("tune_lam.png",
                       "Figure 2 — Sweeping the MMR lambda: relevance versus list diversity."))
story.append(plot_card("tune_alpha.png",
                       "Figure 3 — Sweeping the hybrid weight alpha: audio-only versus text-heavy blends."))
story.append(PageBreak())

# ---- 7. Discussion & limitations -----------------------------------------
story.append(rb.section_header("7", "Discussion and limitations",
                               "Reading the results honestly"))
story.append(Paragraph("Why the hybrid underperformed", rb.S_H2))
story.append(Paragraph(
    "The most useful finding is a negative one. Because the TF-IDF features are built from genre "
    "and artist tokens, raising the text weight pulls every candidate toward the seed's exact "
    "genre, which is why genre spread collapses and the held-out track — often in an adjacent "
    "style — is missed more often. For this catalogue, a lower text weight (or audio-only "
    "scoring with MMR) is the better default than the 0.7 hybrid the interactive app currently "
    "ships, and the alpha sweep in Figure 3 supports tuning it down.", rb.S_BODY))
story.append(Paragraph("On the absolute numbers", rb.S_H2))
story.append(Paragraph(
    "The Hit Rates look small because the protocol is deliberately strict: a single held-out track "
    "must resurface among 15 picks drawn from roughly 64,000 candidates, with the seed artist "
    "excluded entirely. The point of the study is the relative ranking of strategies, which is "
    "clear and consistent, rather than the raw hit rate.", rb.S_BODY))
story.append(Paragraph("Other caveats", rb.S_H2))
story.extend(rb.bullets([
    "The offline evaluation drives the recommender through its slider-style profile path, not the "
    "newer five-question quiz path, so it measures the core engine rather than the exact quiz UX.",
    "As a pure content-based system it has no collaborative signal, so it cannot capture "
    "“people like you also enjoyed” patterns and offers limited serendipity.",
    "Simulated users approximate, but do not replace, a real listener study.",
]))
story.append(PageBreak())

# ---- 8. Future work -------------------------------------------------------
story.append(rb.section_header("8", "Future work", "Where this would go next"))
story.extend(rb.bullets([
    "<b>Add a collaborative signal.</b> The app already logs thumbs-up/down feedback; folding "
    "that into a hybrid content-plus-collaborative model would address the serendipity gap.",
    "<b>Tune the blend.</b> Lower the default text weight, or learn alpha per user, based on the "
    "sweep evidence that the heavy hybrid hurts this catalogue.",
    "<b>Evaluate online.</b> Move from simulated users to a small real-listener study with "
    "click-through and save-rate as the success metrics.",
    "<b>Grow the catalogue and the inputs.</b> Add audio previews, more tracks, and "
    "session-based (sequential) recommendations that adapt within a listening session.",
]))
story.append(PageBreak())

# ---- 9. References --------------------------------------------------------
story.append(rb.section_header("9", "References", "Datasets, methods and tools, all linked"))
story.append(rb.link_card(
    "Spotify Tracks Dataset (maharshipandya)",
    "The ~114k-track, 125-genre catalogue with audio features used as Melo's source data.",
    "https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset"))
story.append(rb.link_card(
    "Carbonell & Goldstein (1998) — The Use of MMR, Diversity-Based Reranking",
    "The SIGIR'98 paper defining Maximal Marginal Relevance, the diversity re-ranker used here.",
    "https://www.cs.cmu.edu/~jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf"))
story.append(rb.link_card(
    "McInnes, Healy & Melville (2018) — UMAP",
    "Uniform Manifold Approximation and Projection, the method behind the 2D taste map.",
    "https://arxiv.org/abs/1802.03426"))
story.append(rb.link_card(
    "scikit-learn",
    "Min-max scaling, TF-IDF, K-Means, PCA and cosine similarity used across the pipeline.",
    "https://scikit-learn.org/stable/"))
story.append(rb.link_card(
    "FastAPI",
    "The Python web framework serving the recommender API and static front-end.",
    "https://fastapi.tiangolo.com/"))
story.append(rb.link_card(
    "Deezer API",
    "Public artist-image endpoint used to show real artist photos in the artist picker.",
    "https://developers.deezer.com/api"))
story.append(Spacer(1, 4))
story.append(Paragraph(
    "Prepared as an AIML mini-project report — all metrics are from the project's own offline "
    "evaluation over 300 simulated users; verify figures against the latest run before quoting.",
    rb.S_CLOSING))

doc.build(story)
print("Built:", rb.OUTPUT_PATH)
