# -*- coding: utf-8 -*-
"""
report_base.py — reusable design system for pastel-pink-and-brown minimalist PDF reports.

HOW TO USE THIS FILE:
1. Copy it into the working directory for the current task (e.g. /home/claude/report_base.py).
2. In your build script, do `from report_base import *` (or copy the pieces you need directly
   into a single build script — either works, but copying the whole file first and importing
   is faster and less error-prone than retyping styles from scratch).
3. Set REPORT_TITLE, REPORT_TAG (the small masthead label), and FOOTER_ORG below to match the
   current report before building.
4. Build your `story` list using the helper functions below (section_header, outline_box,
   bullets, rule, stat_row, level_card, link_card, etc.) — see report_template_example.py in
   this same references/ folder for a full worked example with placeholder content.

DESIGN PRINCIPLES THIS FILE ENCODES (read this before improvising new visual elements):
- Color is an ACCENT, never a fill. Cards are white with a thin border — not colored blocks.
  The one exception is a deliberately sparing use of a filled rose bar/badge for genuine
  "necessary diagrams" (e.g. an effort-split bar, numbered timeline badges) — at most one or
  two such elements per report, never decorative.
- Typography pairs a serif (Times-Bold / Times-Italic) for headings and taglines against plain
  Helvetica for body text and UI-ish labels (kickers, captions, buttons). Don't mix serif into
  body paragraphs or sans into headings.
- Structure is one-topic-per-page: each major numbered section starts on a fresh page via
  PageBreak(). Content WITHIN a section is allowed to flow across multiple pages if it's long
  — never force extra page breaks just to avoid a short trailing page. A short page with
  whitespace at the bottom is fine and expected; a page that got artificially stretched or has
  a big gap in the MIDDLE of it is not.
- The cover page is minimal: one thin rose horizontal rule, the title in Times-Bold, an italic
  one-line subtitle, and a single small line of plain-text metadata at the bottom (institution /
  team / date). No colored background blocks, no metadata tables, no decorative pill rows.
- Every section header follows the same pattern: a small rose kicker ("SECTION N"), a Times-Bold
  H1 title, an italic muted subtitle, then a thin rose-light horizontal rule.
- Bullets always use a proper hanging indent (leftIndent == abs(firstLineIndent)) so wrapped
  lines land under the text, not under the bullet glyph.
- Links are real clickable annotations (ReportLab's <a href="..."> in a Paragraph does this
  natively) styled in the rose accent color, underlined, so they read as obviously clickable.
- Numbers/stats get outsized Times-Bold rose treatment — this is the one place large accent-
  colored text is encouraged, as a focal point.
- Progression (e.g. roadmap levels, timeline phases) is shown with a thin colored accent bar or
  small numbered badge that ramps from light to dark across the sequence — never with graduated
  fills across whole cards.
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table,
    TableStyle, NextPageTemplate, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER

# =====================================================================
# CONFIGURE THESE FOUR THINGS PER REPORT — everything else stays fixed
# =====================================================================
REPORT_TAG = "PROJECT REPORT"          # small caps label, top-left of every interior page header
REPORT_LABEL = "Project roadmap"       # small label, top-right of every interior page header
FOOTER_ORG = "RNSIT  \u00b7  Cyber security engineering"   # bottom-left of every interior page
OUTPUT_PATH = "/home/claude/report.pdf"

# =====================================================================
# PALETTE — muted, used sparingly. Do not add new hues without asking.
# =====================================================================
WHITE        = white
INK          = HexColor("#3D2F2B")     # body text
BROWN        = HexColor("#6B4A43")     # headings (secondary weight, e.g. H2 / labels)
BROWN_DARK   = HexColor("#4A322D")     # headings (primary weight, e.g. H1 / titles)
BROWN_SOFT   = HexColor("#8C7A74")     # secondary / muted / italic subtitle text
HAIRLINE     = HexColor("#E7DCD9")     # neutral dividers, footer rules
ROSE         = HexColor("#B5486A")     # THE single accent colour — kickers, links, numbers, rules
ROSE_LIGHT   = HexColor("#EBC3D0")     # lighter accent — section-header rule, light card borders
CARD_BORDER  = HexColor("#E8DAD6")     # default thin card border colour

# Progression ramp for multi-step roadmaps / levels (light -> dark), used as thin accent bars only
LEVEL_RAMP = [HexColor("#EBC3D0"), HexColor("#DCA0B7"), HexColor("#C97C97"),
              HexColor("#A5586F"), HexColor("#6B4A43")]

PAGE_W, PAGE_H = A4

# =====================================================================
# STYLES
# =====================================================================
S_COVER_TITLE = ParagraphStyle("covertitle", fontName="Times-Bold", fontSize=24,
                                leading=30, textColor=BROWN_DARK, alignment=TA_LEFT)
S_COVER_SUB = ParagraphStyle("coversub", fontName="Times-Italic", fontSize=12.5,
                              leading=18, textColor=BROWN_SOFT, alignment=TA_LEFT)
S_COVER_META = ParagraphStyle("covermeta", fontName="Helvetica", fontSize=9,
                               leading=14, textColor=BROWN_SOFT)

S_KICKER = ParagraphStyle("kicker", fontName="Helvetica-Bold", fontSize=8.3,
                           leading=11, textColor=ROSE, spaceAfter=5)
S_H1 = ParagraphStyle("h1", fontName="Times-Bold", fontSize=20,
                       leading=25, textColor=BROWN_DARK, spaceAfter=3)
S_H1SUB = ParagraphStyle("h1sub", fontName="Times-Italic", fontSize=10.5,
                          leading=15, textColor=BROWN_SOFT, spaceAfter=10)
S_H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.8,
                       leading=14, textColor=BROWN, spaceBefore=10, spaceAfter=5)
S_GROUP = ParagraphStyle("group", fontName="Helvetica-Bold", fontSize=8.6,
                          leading=12, textColor=ROSE, spaceBefore=16, spaceAfter=7)
S_CHAPTER = ParagraphStyle("chapter", fontName="Times-BoldItalic", fontSize=13,
                            leading=17, textColor=ROSE, spaceBefore=16, spaceAfter=6)

S_BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.8, leading=15.5,
                         textColor=INK, spaceAfter=6)
S_BULLET = ParagraphStyle("bullet", parent=S_BODY, leftIndent=13, firstLineIndent=-13,
                           spaceAfter=6.5)

S_CARD_TITLE = ParagraphStyle("cardtitle", fontName="Helvetica-Bold", fontSize=10.5,
                               leading=14, textColor=BROWN_DARK)
S_CARD_BODY = ParagraphStyle("cardbody", fontName="Helvetica", fontSize=9.2,
                              leading=13.8, textColor=INK, spaceAfter=4)
S_LINK = ParagraphStyle("link", fontName="Helvetica", fontSize=8.9, leading=14,
                         textColor=ROSE, leftIndent=11, firstLineIndent=-11, spaceAfter=7)

S_LEVEL_KICKER = ParagraphStyle("lvlkick", fontName="Helvetica-Bold", fontSize=7.6,
                                 leading=11, textColor=BROWN_SOFT, spaceAfter=2)
S_LEVEL_TITLE = ParagraphStyle("lvltitle", fontName="Helvetica-Bold", fontSize=12.5,
                                leading=16, textColor=BROWN_DARK)
S_LEVEL_ONE = ParagraphStyle("lvlone", fontName="Helvetica-Oblique", fontSize=9.2,
                              leading=13, textColor=BROWN_SOFT, spaceAfter=6)
S_LEVEL_LBL = ParagraphStyle("lvllbl", fontName="Helvetica-Bold", fontSize=9,
                              leading=13, textColor=BROWN, spaceBefore=2, spaceAfter=3)
S_LEVEL_BODY = ParagraphStyle("lvlbody", fontName="Helvetica", fontSize=9.2, leading=13.8,
                               textColor=INK, spaceAfter=3, leftIndent=12, firstLineIndent=-12)

S_STAT_NUM = ParagraphStyle("statnum", fontName="Times-Bold", fontSize=19,
                             leading=22, textColor=ROSE, alignment=TA_CENTER)
S_STAT_LBL = ParagraphStyle("statlbl", fontName="Helvetica", fontSize=8, leading=11.5,
                             textColor=BROWN_SOFT, alignment=TA_CENTER)

S_CLOSING = ParagraphStyle("closing", fontName="Times-Italic", fontSize=9.3,
                            leading=14, textColor=BROWN_SOFT, alignment=TA_CENTER)
S_FLOW = ParagraphStyle("flow", fontName="Helvetica-Bold", fontSize=9.5, leading=14,
                         textColor=BROWN_DARK, alignment=TA_CENTER)
S_FLOW_ARROW = ParagraphStyle("flowarrow", fontName="Helvetica", fontSize=11,
                               textColor=BROWN_SOFT, alignment=TA_CENTER)
S_TIMELINE_NUM = ParagraphStyle("tlnum", fontName="Times-Bold", fontSize=12,
                                 leading=12, textColor=WHITE, alignment=TA_CENTER)
S_TIMELINE_LBL = ParagraphStyle("tllbl", fontName="Helvetica-Bold", fontSize=7.6,
                                 leading=10, textColor=BROWN_DARK, alignment=TA_CENTER)
S_FILLBAR_LBL = ParagraphStyle("fillbarlbl", fontName="Helvetica-Bold", fontSize=8.2,
                                leading=11, textColor=WHITE, alignment=TA_CENTER)
S_PULLQUOTE = ParagraphStyle("pull", fontName="Times-Italic", fontSize=12.5,
                              leading=18, textColor=BROWN_DARK, alignment=TA_LEFT)


# =====================================================================
# HELPER FUNCTIONS — build the story list out of these
# =====================================================================

def bullets(items, style=S_BULLET, mark="&bull;&nbsp;&nbsp;"):
    """List of Paragraph flowables with proper hanging-indent bullets."""
    return [Paragraph(mark + it, style) for it in items]


def rule(color=HAIRLINE, thickness=0.75, space=12):
    return HRFlowable(width="100%", thickness=thickness, color=color, spaceAfter=space)


def outline_box(content_flowables, colWidth=16.4 * cm, pad=13, border=CARD_BORDER):
    """The default card: white background, thin border, no fill. Use for topic cards,
    source/link cards, quote boxes, flow-diagram boxes, mini process tables, etc."""
    t = Table([[content_flowables]], colWidths=[colWidth])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.9, border),
        ("LEFTPADDING", (0, 0), (0, 0), pad), ("RIGHTPADDING", (0, 0), (0, 0), pad),
        ("TOPPADDING", (0, 0), (0, 0), pad - 2), ("BOTTOMPADDING", (0, 0), (0, 0), pad - 2),
    ]))
    return t


def section_header(number, title, subtitle):
    """The standard section opener: SECTION N kicker, Times-Bold H1, italic subtitle, rule.
    Always follow this with story.append(PageBreak()) at the START of the NEXT section (i.e.
    each section_header begins a fresh page for the section that follows it)."""
    return KeepTogether([
        Paragraph(f"SECTION {number}", S_KICKER),
        Paragraph(title, S_H1),
        Paragraph(subtitle, S_H1SUB),
        rule(color=ROSE_LIGHT, thickness=1, space=14),
    ])


def stat_row(stats, colWidth=5 * cm, gap_colWidth=5.35 * cm):
    """stats: list of (big_number_string, caption_string) tuples, ideally 3 of them.
    Renders as a row of outline_box cards with a big rose Times-Bold number on top."""
    boxes = []
    for num, lbl in stats:
        inner = [Paragraph(num, S_STAT_NUM), Spacer(1, 3), Paragraph(lbl, S_STAT_LBL)]
        boxes.append(outline_box(inner, colWidth=colWidth, pad=13))
    row = Table([boxes], colWidths=[gap_colWidth] * len(stats))
    row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return row


def flow_diagram(step_labels, dashboard_label=None, accent_index=None):
    """A simple left-to-right process diagram of outline boxes connected by arrows, e.g.
    'AI agent' -> 'Permission proxy' -> 'MCP servers'. Pass accent_index to give one box
    the rose border instead of the neutral one (e.g. the box that's the actual deliverable).
    If dashboard_label is given, adds a down-arrow + a full-width rose-bordered box beneath —
    the pattern used for '<component> -> <component> -> <component> -> summary output'."""
    n = len(step_labels)
    box_w = 4.6 * cm if n <= 3 else 3.6 * cm
    cells = []
    for i, label in enumerate(step_labels):
        border = ROSE if accent_index == i else CARD_BORDER
        cells.append(outline_box([Paragraph(label, S_FLOW)], colWidth=box_w, pad=11, border=border))
        if i < n - 1:
            cells.append(Paragraph("&rarr;", S_FLOW_ARROW))
    widths = []
    for c in cells:
        widths.append(box_w if not isinstance(c, Paragraph) else 0.7 * cm)
    row = Table([cells], colWidths=widths)
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    flowables = [row]
    if dashboard_label:
        flowables.append(Spacer(1, 4))
        down = Table([["", Paragraph("&darr;", S_FLOW_ARROW), ""]],
                      colWidths=[6.35 * cm, 0.7 * cm, 6.35 * cm])
        down.setStyle(TableStyle([("ALIGN", (1, 0), (1, 0), "CENTER")]))
        flowables.append(down)
        flowables.append(Spacer(1, 2))
        flowables.append(outline_box([Paragraph(dashboard_label, S_FLOW)],
                                      colWidth=13.5 * cm, pad=11, border=ROSE))
    return flowables


def level_card(kicker_tag, title_text, one_liner, body_label, items, accent_color):
    """A roadmap/progression card: small kicker tag, bold title, italic one-liner, a bold
    sub-label (e.g. 'New in this level'), then bullets — with a thin colored left accent bar
    (NOT a filled background) whose color should come from LEVEL_RAMP for the step's position."""
    content = [
        Paragraph(kicker_tag, S_LEVEL_KICKER),
        Paragraph(title_text, S_LEVEL_TITLE),
        Paragraph(one_liner, S_LEVEL_ONE),
        Paragraph(body_label, S_LEVEL_LBL),
    ] + [Paragraph("&bull;&nbsp; " + it, S_LEVEL_BODY) for it in items]
    row = Table([[content]], colWidths=[16.0 * cm])
    row.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (0, 0), 16), ("RIGHTPADDING", (0, 0), (0, 0), 4),
        ("TOPPADDING", (0, 0), (0, 0), 4), ("BOTTOMPADDING", (0, 0), (0, 0), 4),
        ("LINEBEFORE", (0, 0), (0, 0), 3, accent_color),
    ]))
    return KeepTogether([row, Spacer(1, 4), rule(space=14)])


def link_card(title_text, description, url, link_text=None):
    """A source/reference card: bold title, plain description, then one clickable rose
    underlined link. Use for 'Sources and further reading' style sections."""
    link_text = link_text or url
    cell = [
        Paragraph(title_text, S_CARD_TITLE), Spacer(1, 3),
        Paragraph(description, S_CARD_BODY), Spacer(1, 4),
        Paragraph(f"<a href='{url}' color='#B5486A'><u>{link_text}</u></a>", S_LINK),
    ]
    return KeepTogether([outline_box(cell), Spacer(1, 9)])


def topic_card(name, definition, links):
    """A 'topic to learn' card: bold topic name, plain-English definition, then one or more
    clickable links, each prefixed with a bullet. links: list of (label, url) tuples."""
    link_paras = [Paragraph(f"&bull;&nbsp; <a href='{u}' color='#B5486A'><u>{t}</u></a>", S_LINK)
                  for t, u in links]
    cell = [Paragraph(name, S_CARD_TITLE), Spacer(1, 3),
            Paragraph(definition, S_CARD_BODY), Spacer(1, 4)] + link_paras
    return KeepTogether([outline_box(cell), Spacer(1, 9)])


def timeline_strip(items):
    """A horizontal row of small filled-rose numbered circle badges with a short label under
    each — used as a compact 'here are the N phases/steps' overview before a detailed
    narrative. items: list of (number_string, short_label) tuples, ideally <= 6 of them."""
    n = len(items)
    col_w = 16.4 * cm / n
    cells = []
    for num, label in items:
        badge = Table([[Paragraph(num, S_TIMELINE_NUM)]], colWidths=[0.85 * cm], rowHeights=[0.85 * cm])
        badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), ROSE),
                                    ("ROUNDEDCORNERS", [13, 13, 13, 13]),
                                    ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
                                    ("ALIGN", (0, 0), (0, 0), "CENTER")]))
        inner = Table([[badge], [Spacer(1, 4)], [Paragraph(label, S_TIMELINE_LBL)]],
                       colWidths=[col_w - 0.2 * cm])
        inner.setStyle(TableStyle([("ALIGN", (0, 0), (0, -1), "CENTER"),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                    ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
        cells.append(inner)
    row = Table([cells], colWidths=[col_w] * n)
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return row


def split_bar(left_label, right_label, left_fraction=0.7,
              left_color=None, right_color=HexColor("#D9C6BF"), total_width=16.4 * cm):
    """A single-row two-tone bar for showing a proportion (e.g. '80-90% AI / 10-20% human',
    'free tier vs paid tier'). left_fraction is 0-1. Use sparingly — this is one of the very
    few places a filled color block is appropriate in this design system. Uses white label
    text (S_FILLBAR_LBL), not S_TIMELINE_LBL — the latter is brown-on-white for use under the
    numbered circles in timeline_strip, and reads poorly against a colored fill."""
    left_color = left_color or ROSE
    left_w = total_width * left_fraction
    right_w = total_width - left_w
    left_cell = Table([[Paragraph(left_label, S_FILLBAR_LBL)]], colWidths=[left_w], rowHeights=[1.05 * cm])
    left_cell.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), left_color),
                                    ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
                                    ("ALIGN", (0, 0), (0, 0), "CENTER")]))
    right_cell = Table([[Paragraph(right_label, S_FILLBAR_LBL)]], colWidths=[right_w], rowHeights=[1.05 * cm])
    right_cell.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), right_color),
                                     ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
                                     ("ALIGN", (0, 0), (0, 0), "CENTER")]))
    row = Table([[left_cell, right_cell]], colWidths=[left_w, right_w])
    row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return row


def mini_table(title, left_head, left_items, right_head, right_items,
                left_width=9.8 * cm, right_width=6.0 * cm):
    """A two-column comparison card inside a bordered box — e.g. 'AI's autonomous actions' vs
    'human operator's actions', or 'before' vs 'after'. Each side gets its own bold header
    and bullet list. title is a small muted caption shown above the box."""
    left_content = [Paragraph(left_head, S_CARD_TITLE), Spacer(1, 3)] + \
                    bullets(left_items, style=ParagraphStyle("mtL", parent=S_CARD_BODY,
                                                              leftIndent=9, firstLineIndent=-9),
                            mark="&bull;&nbsp; ")
    right_content = [Paragraph(right_head, S_CARD_TITLE), Spacer(1, 3)] + \
                     bullets(right_items, style=ParagraphStyle("mtR", parent=S_CARD_BODY,
                                                                leftIndent=9, firstLineIndent=-9),
                             mark="&bull;&nbsp; ")
    row = Table([[left_content, right_content]], colWidths=[left_width, right_width])
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 13), ("RIGHTPADDING", (0, 0), (0, 0), 10),
        ("LEFTPADDING", (1, 0), (1, 0), 12), ("RIGHTPADDING", (1, 0), (1, 0), 13),
        ("LINEBEFORE", (1, 0), (1, 0), 0.75, HAIRLINE),
        ("TOPPADDING", (0, 0), (-1, -1), 11), ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
    ]))
    box = outline_box([row], pad=0)
    label = Paragraph(title, ParagraphStyle("minititle", fontName="Helvetica-Bold", fontSize=8.4,
                                             leading=11, textColor=BROWN_SOFT, spaceAfter=4))
    return KeepTogether([label, box])


# =====================================================================
# PAGE DECORATION (masthead header + footer on every interior page;
# blank white cover page — no colored background blocks)
# =====================================================================

def cover_page(c, doc):
    c.saveState()
    c.setFillColor(WHITE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.restoreState()


def normal_page(c, doc):
    c.saveState()
    c.setFillColor(WHITE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(BROWN_SOFT)
    c.setFont("Helvetica", 7.8)
    c.drawString(2 * cm, PAGE_H - 1.05 * cm, REPORT_TAG)
    c.drawRightString(PAGE_W - 2 * cm, PAGE_H - 1.05 * cm, REPORT_LABEL)
    c.setStrokeColor(HAIRLINE)
    c.setLineWidth(0.75)
    c.line(2 * cm, PAGE_H - 1.22 * cm, PAGE_W - 2 * cm, PAGE_H - 1.22 * cm)
    c.line(2 * cm, 1.3 * cm, PAGE_W - 2 * cm, 1.3 * cm)
    c.setFillColor(BROWN_SOFT)
    c.setFont("Helvetica", 7.6)
    c.drawString(2 * cm, 0.88 * cm, FOOTER_ORG)
    c.drawRightString(PAGE_W - 2 * cm, 0.88 * cm, f"{doc.page - 1}")
    c.restoreState()


def build_doc(output_path=None):
    """Call this to get a configured BaseDocTemplate with the Cover + Normal page templates
    already registered. Cover page has no header/footer; every page after it does."""
    path = output_path or OUTPUT_PATH
    doc = BaseDocTemplate(path, pagesize=A4,
                           topMargin=0, bottomMargin=1.55 * cm,
                           leftMargin=2 * cm, rightMargin=2 * cm)
    cover_frame = Frame(2 * cm, 1.6 * cm, PAGE_W - 4 * cm, PAGE_H - 3.4 * cm, id="cover")
    normal_frame = Frame(2 * cm, 1.55 * cm, PAGE_W - 4 * cm, PAGE_H - 1.5 * cm - 2.05 * cm, id="normal")
    doc.addPageTemplates([
        PageTemplate(id="Cover", frames=[cover_frame], onPage=cover_page),
        PageTemplate(id="Normal", frames=[normal_frame], onPage=normal_page),
    ])
    return doc


def cover_story(title_lines, subtitle, meta_line):
    """title_lines: list of strings, one per line (Times-Bold wraps awkwardly for very long
    titles, so pass pre-split lines for full control, e.g. ['When the Hacker Is the AI',
    'How Little the Human Had to Do']). subtitle: one italic sentence. meta_line: one plain
    small line, e.g. 'RNSIT · Cyber Security Engineering · 4th semester · Team of five · July 2026'."""
    flowables = [Spacer(1, 6.2 * cm), HRFlowable(width="100%", thickness=1.2, color=ROSE, spaceAfter=18)]
    for line in title_lines:
        flowables.append(Paragraph(line, S_COVER_TITLE))
    flowables += [Spacer(1, 10), Paragraph(subtitle, S_COVER_SUB), Spacer(1, 26),
                  Paragraph(meta_line, S_COVER_META), NextPageTemplate("Normal"), PageBreak()]
    return flowables
