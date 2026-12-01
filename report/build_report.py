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
import pandas as pd

PROC = os.path.join(ROOT, "data", "processed")
core = pd.read_csv(os.path.join(PROC, "eval_results.csv"))
params = pd.read_csv(os.path.join(PROC, "eval_params.csv")).iloc[0]
judge = pd.read_csv(os.path.join(PROC, "eval_judge.csv")).iloc[0]
mood = pd.read_csv(os.path.join(PROC, "eval_mood.csv"))
amode = pd.read_csv(os.path.join(PROC, "eval_artists_mode.csv")).set_index("method")
fresh = pd.read_csv(os.path.join(PROC, "eval_fresh_mode.csv"))
fbk = pd.read_csv(os.path.join(PROC, "eval_feedback.csv")).set_index("round")
mood_acc = (mood.expected == mood.predicted).mean()
ours_core = core[core.Method == "Hybrid + MMR (ours)"].iloc[0]
hyb_core = core[core.Method == "Hybrid (audio + artist TF-IDF)"].iloc[0]
f_ours = fresh[fresh.method == "ours"].set_index("freshness")
f_pop = fresh[fresh.method == "popular in your genre"].iloc[0]
f_rand = fresh[fresh.method == "random"].iloc[0]
pct = lambda v: f"{100 * v:.0f}%"
pct1 = lambda v: f"{100 * v:.1f}%"

doc = rb.build_doc()
story = rb.cover_story(
    title_lines=["Melo", "A Vibe-Driven Music Recommender"],
    subtitle="Type how you feel, pick an artist or a few, and get a playlist that fits: from "
             "your artists only, or from new ones just outside your comfort zone.",
    meta_line="AIML project expo  ·  Content-based recommendation, semantic vibe matching "
              "&amp; taste comparison  ·  December 2026",
)

# ---- 1. Introduction ------------------------------------------------------
story.append(rb.section_header("1", "Introduction", "What Melo does and why"))
story.append(Paragraph(
    "Melo is a music recommender that starts from words, not sliders. A listener picks one or "
    "more artists and simply types the vibe they want (“rainy night drive”, “locking in for "
    "exams”, “just got dumped lol”). Melo reads the meaning of that text, turns it into audio "
    "targets, and builds a playlist in one of two modes:", rb.S_BODY))
story.extend(rb.bullets([
    "<b>Only my artists</b>: songs by the chosen artist(s) only, even a single artist, with the "
    "tracks that fit the vibe picked out of their catalogue.",
    "<b>Fresh finds</b>: songs by other artists in the same scene and vibe, with a freshness dial "
    "that pushes a controlled share of the playlist into neighbouring genres.",
]))
story.append(Paragraph(
    "Every song comes with a one-line reason. Listeners have accounts, their mixes are saved to "
    "a stash, and they can find other people, browse their public mixes and compare tastes with "
    "a match score, an overlaid taste radar and songs to swap. Hearting or skipping songs "
    "re-tunes the playlist on the spot, and Melo says what it learned.", rb.S_BODY))
story.append(Spacer(1, 10))
story.append(rb.stat_row([
    ("457,633", "tracks in the merged catalogue"),
    ("51,311", "artists; 8,024 with 15+ songs"),
    ("~0.2 s", "to build a playlist"),
]))
story.append(Spacer(1, 16))
story.append(Paragraph("The pipeline at a glance", rb.S_H2))
story.extend(rb.flow_diagram(
    ["Artists + vibe text", "Taste + mood targets", "Mode scoring + MMR"],
    dashboard_label="Playlist with reasons  ·  stash  ·  taste map  ·  compare with friends",
    accent_index=2,
))
story.append(PageBreak())

# ---- 2. Related work ------------------------------------------------------
story.append(rb.section_header("2", "Related work", "The ideas Melo builds on"))
story.append(Paragraph("Content-based filtering", rb.S_H2))
story.append(Paragraph(
    "Content-based recommenders describe each item by features and rank candidates by similarity "
    "to a profile of what the user likes. They need no other users' history, so they work from "
    "the first click, which suits a demo where every visitor is new.", rb.S_BODY))
story.append(Paragraph("Diversity-aware re-ranking (MMR)", rb.S_H2))
story.append(Paragraph(
    "Maximal Marginal Relevance (Carbonell &amp; Goldstein, 1998) picks each next item to be "
    "relevant yet unlike what is already chosen. Melo uses it to keep playlists varied, and ties "
    "its strength to the freshness dial.", rb.S_BODY))
story.append(Paragraph("Semantic text embeddings", rb.S_H2))
story.append(Paragraph(
    "Sentence embeddings place texts with similar meaning close together. Melo uses a small static "
    "embedding model (model2vec, distilled from a sentence transformer) that runs on a CPU with "
    "no internet, so a phrase it has never seen can still be matched to the right moods.", rb.S_BODY))
story.append(Paragraph("Beyond-accuracy evaluation", rb.S_H2))
story.append(Paragraph(
    "Kaminskas &amp; Bridge (2016) argue that recommenders should also be judged on novelty, "
    "diversity and serendipity (relevant and unexpected). Melo's fresh-finds evaluation reports "
    "these alongside relevance. The taste map uses UMAP (McInnes et al., 2018).", rb.S_BODY))
story.append(PageBreak())

# ---- 3. Dataset & preprocessing ------------------------------------------
story.append(rb.section_header("3", "Dataset and preprocessing",
                               "Two public Spotify datasets, merged into one catalogue"))
story.append(Paragraph(
    "Spotify restricted audio-feature access for new apps in late 2024, so Melo uses static "
    "public datasets. Two Kaggle datasets with the same nine audio features were merged: the "
    "<b>Spotify Tracks Dataset</b> (114,000 rows, 114 genres, all eras, full multi-artist "
    "credits) and <b>Spotify 1 Million Tracks</b> (1.16M rows, 82 genres, 2000-2023). The first "
    "keeps older classics; the second gives most artists enough songs for single-artist playlists.",
    rb.S_BODY))
story.append(Paragraph("Cleaning pipeline", rb.S_H2))
story.extend(rb.bullets([
    "Mapped both files onto one schema and concatenated them (1,273,764 rows).",
    "De-duplicated by Spotify track id (the 114k dataset's row wins, as it has full credits), "
    "then by primary artist + normalised title to collapse remasters and re-releases.",
    "Kept tracks with popularity of at least 20 and a length of 1-10 minutes.",
    "Result: 457,633 tracks (56,749 from the 114k set, 400,884 from the 1M set), 51,311 artists, "
    "114 genres.",
]))
story.append(Spacer(1, 10))
story.append(rb.stat_row([
    ("1.27M → 458k", "tracks after merging and cleaning"),
    ("9", "audio features per track"),
    ("114", "genres"),
]))
story.append(Spacer(1, 14))
story.append(plot_card("genres.png",
                       "Figure 1. The most common genres in the merged catalogue.", imgw=13.4 * cm))
story.append(PageBreak())

# ---- 4. Methodology -------------------------------------------------------
story.append(rb.section_header("4", "Methodology", "From typed words to a ranked playlist"))
story.append(Paragraph("Features and precomputed artifacts", rb.S_H2))
story.append(Paragraph(
    "The nine audio features are min-max scaled to 0-1. A TF-IDF matrix over genre and artist "
    "tokens describes who and what style a track is. K-Means (k = 10) names ten taste "
    "archetypes and PCA then UMAP place every track on a 2D taste map. To fit in 6 GB of RAM, "
    "K-Means and UMAP are fitted on random samples (120k and 60k tracks) and then applied to all "
    "tracks in chunks; the large genre one-hot matrix is never stored but rebuilt on demand.",
    rb.S_BODY))
story.append(Paragraph("Reading the vibe", rb.S_H2))
story.append(Paragraph(
    "About 45 hand-written mood anchors (e.g. “rainy: rain on the window, cozy grey weather”) "
    "each carry audio targets such as low energy or high acousticness, plus genre hints. The "
    "typed text and every anchor are embedded; the three most similar anchors are blended with "
    "softmax weights into the playlist's targets. Text whose best match is below a threshold "
    "(calibrated on gibberish) is treated as “no clear vibe”.", rb.S_BODY))
story.append(Paragraph("Four signals, z-scored and mixed", rb.S_H2))
story.extend(rb.bullets([
    "<b>Vibe</b>: closeness to the vibe's targets, only on the features the vibe talks about.",
    "<b>Sound</b>: closeness to the picked artists' average sound, pulled 60% toward the vibe.",
    "<b>Scene</b>: each artist has a genre profile (share of their songs per genre). This tells "
    "US pop from Indian or Latin pop even though all three say “pop”.",
    "<b>Popularity</b>: a similar level of mainstream-ness to the picked artists.",
]))
story.append(Paragraph("Mode 1: only my artists", rb.S_H2))
story.append(Paragraph(
    "Candidates are every song crediting the picked artists, scored 60% vibe, 25% popularity, "
    "15% sound. MMR (lambda 0.85) removes near-duplicates and artists are balanced when several "
    "are picked. If too few songs fit, the playlist is shorter rather than padded.", rb.S_BODY))
story.append(Paragraph("Mode 2: fresh finds", rb.S_H2))
story.append(Paragraph(
    "Picked artists are excluded. Songs are scored 35% scene, 30% sound, 25% vibe, 10% "
    "popularity, plus a small bonus for collaborators of the picks. The freshness dial f "
    "(0 to 1) splits the playlist into two lanes: <b>your lane</b> (your main genres) and a "
    "<b>fresh lane</b> (neighbouring genres) taking about 60% &#215; f of the songs. Neighbours "
    "are 50% “artists who play both genres” and 50% “genres that sound alike”, and a language-"
    "region rule stops jumps into a language you did not pick. Higher f also lowers the "
    "popularity target and the MMR lambda (0.85 &#8722; 0.35f).", rb.S_BODY))
story.append(Paragraph("Learning from hearts, live", rb.S_H2))
story.append(Paragraph(
    "Every heart or skip on a saved mix re-runs the recommender with the full feedback "
    "history (Rocchio relevance feedback). The sound target moves toward the hearted songs and "
    "away from the skipped ones, t' = t + 0.7 (mean hearted &#8722; t) &#8722; 0.3 (mean "
    "skipped &#8722; t); a “sounds like what you hearted” signal joins the score; in fresh "
    "mode the hearted artists also pull the scene. Hearted songs stay pinned, skipped songs never "
    "return, and the change in target is reported in plain words (“more acoustic, slower”).",
    rb.S_BODY))
story.append(Paragraph("Comparing two people", rb.S_H2))
story.append(Paragraph(
    "A person's taste comes from songs in their public mixes plus hearted songs (counted "
    "twice). The match score is 50% scene similarity, 35% sound similarity (radar difference) "
    "and 15% shared artists, and each part is shown to the users.", rb.S_BODY))
story.append(PageBreak())

# ---- 5. System design -----------------------------------------------------
story.append(rb.section_header("5", "System design", "A cached backend, accounts and a pixel front-end"))
story.append(Paragraph(
    "Melo is a FastAPI service with a browser front-end. The catalogue, feature matrices, models "
    "and the embedding model load once at start-up, so a playlist is a few vectorised matrix "
    "operations. Rewriting MMR as a running max-similarity update made it about 1,000 times "
    "faster (2-8 s to under 10 ms) with identical output.", rb.S_BODY))
story.append(Spacer(1, 10))
story.extend(rb.flow_diagram(
    ["Browser (pixel UI)", "FastAPI + SQLite", "RecSys + mood model"],
    dashboard_label="Playlist  ·  saved mix  ·  profile  ·  taste comparison",
    accent_index=1,
))
story.append(Spacer(1, 14))
story.append(Paragraph("Accounts and privacy", rb.S_H2))
story.extend(rb.bullets([
    "Passwords are hashed with bcrypt; sessions use a random 256-bit token in an HttpOnly "
    "cookie, and the database stores only its SHA-256 hash.",
    "Wrong passwords are rate-limited (5 per 5 minutes) and the error never reveals whether a "
    "username exists.",
    "Mixes are public by default with a per-mix private switch; others never see private mixes.",
]))
story.append(Paragraph("Screens", rb.S_H2))
story.extend(rb.bullets([
    "<b>Splash</b>: an animated pixel cat and the logo. <b>Log in / sign up</b>.",
    "<b>Mode</b> choice, then <b>artists</b> (grid of 150 plus search over all 51k) and <b>vibe</b> "
    "(live reading of matched moods, freshness dial in fresh mode).",
    "<b>Stash</b> of saved mixes, the <b>orbit</b> taste map, and <b>people</b>: profiles, public "
    "mixes and compare.",
]))
story.append(PageBreak())

# ---- 6. Results ------------------------------------------------------------
story.append(rb.section_header("6", "Results and evaluation", "Four questions, tested offline"))
story.append(Paragraph(
    "An earlier version simulated users from Melo's own clusters (circular) and scored every "
    "method below 8%. It was replaced with protocols whose ground truth Melo never sees.", rb.S_BODY))

story.append(Paragraph("6.1  Does the core engine learn taste?", rb.S_H2))
story.append(Paragraph(
    f"Simulated genre fans pick 3-5 artists from one genre; a song counts as relevant if it is "
    f"that genre by a different artist. Genre labels are hidden from every model (text uses artist "
    f"names only), settings are tuned on {int(params.n_tune)} users and reported on "
    f"{int(params.n_test)} different ones with 95% bootstrap intervals.", rb.S_BODY))
rows = []
for _, r in core[core.Part == "headline"].iterrows():
    rows.append([r.Method, f"{r['Precision@15']:.3f}", f"{r.Lift:.1f}x", f"{r['NDCG@15']:.3f}",
                 f"{r['HitRate@15']:.2f}", f"{r.ArtistSpread:.1f}"])
story.append(metrics_table(["Method", "Prec@15", "vs random", "NDCG@15", "HR@15", "Artists/list"],
                           rows, best_row="Hybrid + MMR (ours)"))
story.append(Spacer(1, 8))
story.append(plot_card("core_eval.png",
                       "Figure 2. Precision@15 with 95% confidence intervals on held-out users."))
story.extend(rb.bullets([
    f"The hybrid is <b>{hyb_core.Lift:.0f}x better than random</b> and clearly beats audio-only "
    f"and artist-text-only (intervals do not overlap).",
    f"MMR deliberately trades some precision ({hyb_core['Precision@15']:.3f} to "
    f"{ours_core['Precision@15']:.3f}) for variety: {hyb_core.ArtistSpread:.1f} to "
    f"{ours_core.ArtistSpread:.1f} different artists per playlist, and more users get at least "
    f"one relevant song ({ours_core['HitRate@15']:.2f}).",
    "With genre tags allowed, the deployed system scores ~100%; that is reported only as a "
    "sanity check, since it reads the answer off the label.",
]))
story.append(plot_card("tune_alpha.png",
                       f"Figure 3. Tuning the audio/text mix on the tune set; best alpha = {params.best_alpha}."))
story.append(PageBreak())

story.append(Paragraph("6.2  An independent referee: the mood judge", rb.S_H2))
story.append(Paragraph(
    f"To test vibes without grading our own homework, a separate classifier (gradient-boosted "
    f"trees, audio features only) was trained on {int(judge.n_tracks):,} tracks that people had "
    f"tagged with mood genres (sad; sleep/ambient; chill/study; party/dance/edm/hardstyle; "
    f"happy). It never sees Melo's hand-written targets. 5-fold balanced accuracy: "
    f"<b>{pct(judge.balanced_accuracy)}</b> against 20% chance.", rb.S_BODY))

story.append(Paragraph("6.3  Does Melo understand the vibe text?", rb.S_H2))
story.append(Paragraph(
    f"60 everyday phrases (12 per mood, written separately from the anchors, e.g. “she left me "
    f"on read”, “deadlift PR day”) were labelled with their intended mood. The mood model lands "
    f"on the intended mood for <b>{pct(mood_acc)}</b> of them, and 8 of 10 gibberish inputs are "
    f"rejected.", rb.S_BODY))
story.append(plot_card("mood_confusion.png",
                       "Figure 4. Intended mood (rows) against the mood model's reading (columns).",
                       imgw=10.6 * cm))
story.append(PageBreak())

story.append(Paragraph("6.4  Only my artists: does the pick fit the vibe?", rb.S_H2))
story.append(Paragraph(
    "60 artists with 40+ songs, each with 2 phrases for each of the 5 moods (600 playlists). "
    "The judge checks how many of the 15 songs match the intended mood, compared with the "
    "artist's 15 most popular songs and 15 random songs of theirs.", rb.S_BODY))
story.append(metrics_table(
    ["Method", "Vibe hit", "Judge confidence"],
    [[m, pct1(amode.loc[m, "vibe_hit"]), f"{amode.loc[m, 'vibe_prob']:.3f}"]
     for m in ["ours", "most popular", "random"]], best_row="ours"))
story.append(Spacer(1, 8))
story.append(plot_card("artists_mode.png", "Figure 5. Vibe hit per mood, only-my-artists mode."))
story.extend(rb.bullets([
    f"Melo's pick beats the artist's most popular songs in <b>{pct(amode.loc['ours', 'win_vs_popular'])}</b> "
    f"of cases, a relative gain of about {pct(amode.loc['ours', 'vibe_hit'] / amode.loc['most popular', 'vibe_hit'] - 1)}.",
    "The gain is modest because an artist's catalogue limits what is possible (Metallica has "
    "very few calm songs). Re-tuning the weights on 37 separate artists changed nothing "
    "(26.0-26.2%), confirming the ceiling is the catalogue, not the scoring.",
]))
story.append(PageBreak())

story.append(Paragraph("6.5  Fresh finds: new music, same vibe?", rb.S_H2))
story.append(Paragraph(
    "100 simulated users (1-3 artists from one scene plus a phrase), at five freshness settings, "
    "against “popular in your genre” and random. Serendipity counts songs that match the vibe, "
    "come from outside the user's main genres, and are not what the popular baseline gives.",
    rb.S_BODY))
frows = [[f"ours, freshness {f:g}", pct(r.vibe_hit), pct(r.new_lane), pct1(r.serendipity), f"{r.novelty:.0f}"]
         for f, r in f_ours.iterrows()]
frows += [["popular in your genre", pct(f_pop.vibe_hit), pct(f_pop.new_lane), pct1(f_pop.serendipity), f"{f_pop.novelty:.0f}"],
          ["random", pct(f_rand.vibe_hit), pct(f_rand.new_lane), pct1(f_rand.serendipity), f"{f_rand.novelty:.0f}"]]
story.append(metrics_table(["Method", "Vibe hit", "New lane", "Serendipity", "Novelty"],
                           frows, best_row="ours, freshness 0.5"))
story.append(Spacer(1, 8))
story.append(plot_card("fresh_tradeoff.png",
                       "Figure 6. Turning the freshness dial: new lanes rise, the vibe holds."))
story.extend(rb.bullets([
    f"Playlists match the vibe <b>about 1.5x as often</b> as either baseline "
    f"({pct(f_ours.vibe_hit.mean())} vs {pct(f_pop.vibe_hit)}), and keep that as freshness rises.",
    f"The dial works as designed: new-lane share rises from 0% to {pct(f_ours.new_lane.iloc[-1])}, "
    f"serendipity from 0% to {pct1(f_ours.serendipity.iloc[-1])}.",
    "Random lists are serendipitous only by accident: they are mostly off-vibe and off-scene.",
]))
story.append(PageBreak())

story.append(Paragraph("6.6  Does learning from hearts help?", rb.S_H2))
story.append(Paragraph(
    "40 simulated listeners, run through the real app API. Each has a hidden mood they really "
    "want; half typed a vibe that matches it and half typed a different one. Each round they "
    "heart the 2 songs that best fit their hidden mood and skip the 1 that fits worst (judged by "
    "the mood judge). We measure how much of the playlist fits the hidden mood.", rb.S_BODY))
story.append(metrics_table(
    ["Listeners", "Round 0", "Round 1", "Round 2", "Round 3"],
    [["with live learning"] + [pct(fbk.loc[r, "hit"]) for r in range(4)],
     ["  typed the right vibe"] + [pct(fbk.loc[r, "typed the same vibe"]) for r in range(4)],
     ["  typed a different vibe"] + [pct(fbk.loc[r, "typed a different vibe"]) for r in range(4)],
     ["no learning (control)"] + [pct(fbk.loc[r, "control"]) for r in range(4)]],
    best_row="with live learning"))
story.append(Spacer(1, 8))
story.append(plot_card("feedback_rounds.png",
                       "Figure 7. Share of the playlist matching what the listener really wants, per round."))
story.extend(rb.bullets([
    f"Three rounds of clicks <b>roughly double</b> the match "
    f"({pct(fbk.loc[0, 'hit'])} to {pct(fbk.loc[3, 'hit'])}); most of the gain comes from the first round.",
    "Hearts also rescue listeners whose typed vibe missed: "
    f"{pct(fbk.loc[0, 'typed a different vibe'])} to {pct(fbk.loc[3, 'typed a different vibe'])}.",
    "It cannot invent songs an artist never made: in only-my-artists mode, asking a hype artist "
    "for calm stays near 0%.",
]))
story.append(PageBreak())

# ---- 7. Discussion & limitations -----------------------------------------
story.append(rb.section_header("7", "Discussion and limitations", "Reading the results honestly"))
story.extend(rb.bullets([
    "<b>Proxies, not people.</b> Genre labels and the mood judge stand in for real listeners. "
    "The judge is right about 70% of the time, so absolute vibe-hit numbers are rough; the "
    "comparisons between methods are the meaningful part.",
    "<b>Keyword traps in the vibe text.</b> Misses cluster around strong single words: "
    "“celebrating passing my <i>exams</i>” reads as study, “homework on a <i>rainy</i> evening” "
    "as sad. These phrases were not used to retune the anchors, so the 80% stays honest; a "
    "fix needs a fresh test set.",
    "<b>“Happy” is the weakest mood.</b> Only 369 tracks carry the happy tag, so both the judge "
    "and the happy results are the least reliable.",
    "<b>Genre labels are noisy.</b> Some Indian film songs are tagged hip-hop and a Japanese band "
    "is tagged alt-rock, which the language-region rule cannot catch.",
    "<b>Popularity cut.</b> Tracks below popularity 20 were dropped, so very niche music is missing.",
    "<b>No collaborative signal yet.</b> Hearts re-tune your own mixes, but one person's hearts "
    "do not yet improve recommendations for others.",
]))
story.append(PageBreak())

# ---- 8. Future work -------------------------------------------------------
story.append(rb.section_header("8", "Future work", "Where this would go next"))
story.extend(rb.bullets([
    "<b>Real listener study.</b> Ask expo visitors to rate their playlist against a baseline.",
    "<b>Stronger vibe model.</b> Collect labelled phrases from users and fine-tune the matching.",
    "<b>Collaborative layer.</b> Use the accounts' mixes and hearts for “people like you” picks.",
    "<b>Audio previews</b> so visitors can hear songs inside the app.",
]))
story.append(PageBreak())

# ---- 9. References --------------------------------------------------------
story.append(rb.section_header("9", "References", "Datasets, methods and tools, all linked"))
for title, desc, url in [
    ("Spotify Tracks Dataset (maharshipandya)",
     "114k tracks, 114 genres, audio features. One of Melo's two sources.",
     "https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset"),
    ("Spotify 1 Million Tracks (amitanshjoshi, Kaggle)",
     "1.16M tracks from 2000-2023 with the same audio features. Melo's second source.",
     "https://www.kaggle.com/datasets/amitanshjoshi/spotify-1million-tracks"),
    ("Carbonell & Goldstein (1998): MMR, diversity-based reranking",
     "The re-ranking method used to keep playlists varied.",
     "https://www.cs.cmu.edu/~jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf"),
    ("Kaminskas & Bridge (2016): beyond-accuracy objectives",
     "Survey of diversity, serendipity, novelty and coverage in recommenders.",
     "https://dl.acm.org/doi/10.1145/2926720"),
    ("McInnes, Healy & Melville (2018): UMAP",
     "The dimensionality reduction behind the taste map.",
     "https://arxiv.org/abs/1802.03426"),
    ("model2vec (MinishLab)",
     "Small static sentence embeddings used to read the vibe text offline.",
     "https://github.com/MinishLab/model2vec"),
    ("scikit-learn", "Scaling, TF-IDF, K-Means, PCA, gradient boosting and metrics.",
     "https://scikit-learn.org/stable/"),
    ("FastAPI", "The web framework serving the API and front-end.", "https://fastapi.tiangolo.com/"),
    ("bcrypt", "Password hashing for accounts.", "https://pypi.org/project/bcrypt/"),
    ("Deezer API", "Public artist photos for the artist picker.", "https://developers.deezer.com/api"),
]:
    story.append(rb.link_card(title, desc, url))
story.append(Spacer(1, 4))
story.append(Paragraph(
    "All metrics come from the project's own offline evaluation (src/evaluate.py and "
    "src/evaluate_modes.py); re-run them before quoting figures.", rb.S_CLOSING))

doc.build(story)
print("Built:", rb.OUTPUT_PATH)
