"""Build the manuscript (paper/manuscript.docx) from results/results.json.

    python paper/build_paper.py

Tables and key statistics come from results/results.json and the separate
correlation sensitivity analysis. The citation check covers author-year pairs.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor

from references import REFS

ROOT = Path(__file__).resolve().parents[1]
R = json.loads((ROOT / "results" / "results.json").read_text())
CS = json.loads((ROOT / "results" / "correlation_sensitivity.json").read_text())
BC = CS["blocks"]["10"]["changes"]
ROLL = pd.read_csv(ROOT / "results" / "rolling_spillover.csv", index_col=0, parse_dates=True)
RHO = pd.read_csv(ROOT / "results" / "dcc_correlation.csv", index_col=0, parse_dates=True)["rho"]
OUT = ROOT / "paper" / "manuscript.docx"

PER = ["2015-2019", "2020-2021", "2022-2023", "2024-2026"]
PLAB = {"full": "Full sample", "2015-2019": "2015–2019", "2020-2021": "2020–2021",
        "2022-2023": "2022–2023", "2024-2026": "2024–2026"}
TITLE = ("Connected but not leading: volatility spillovers between Bitcoin and the "
         "NASDAQ-100 from 2015 to the spot-ETF era")


# ------------------------------------------------------------------ formatting
def n(x, d=2):
    """Number with d decimals and a true minus sign."""
    s = f"{x:,.{d}f}"
    return s.replace("-", "−")


def pv(p):
    return "< 0.001" if p < 0.001 else (f"{p:.4f}" if abs(p - 0.05) < 0.001 else f"{p:.3f}")


def ci(c, d=1):
    return f"[{n(c[0], d)}, {n(c[1], d)}]"


def date(ts):
    ts = pd.Timestamp(ts)
    return f"{ts.day} {ts.strftime('%B %Y')}"


S = R["sample"]
DS = R["describe"]
G = R["garch"]
DCC = R["dcc"]
RB = DCC["rho_by_period"]
CD = R["corr_daily"]
CC = {(c["from"], c["to"]): c for c in R["corr_change"]}
CN = R["cheung_ng"]
CNR = R["cheung_ng_robustness"]
SP = R["spillover"]
RO = R["rolling"]
ROB = {r["variant"]: r for r in R["robustness"]}


def cn(period, direction, K):
    return next(x for x in CN[period] if x["direction"] == direction and x["K"] == K)


def cnr(spec, period, direction, K):
    return next(x for x in CNR if x["spec"] == spec and x["period"] == period
                and x["direction"] == direction and x["K"] == K)


gr_p = [SP[k][g]["p"] for k in SP for g in ("granger_btc_to_ndx", "granger_ndx_to_btc")]
share_n2b = 100 * (1 - RO["baseline"]["share_net_btc_positive"])
var_shares = [100 * (1 - ROB[v]["share_net_btc_positive"]) for v in ROB]
yr_rho = RHO.groupby(RHO.index.year).mean()
yr_tot = ROLL["total"].groupby(ROLL.index.year).mean()
mbp = RO["mean_by_period"]
_rv = pd.read_csv(ROOT / "results" / "weekly_log_rv.csv", index_col=0, parse_dates=True)
_vol = (_rv.apply(lambda c: (c.map(lambda x: __import__("math").exp(x)) * 52) ** 0.5))
_grp = pd.cut(_vol.index.year, [2014, 2019, 2021, 2023, 2026], labels=PER)
VOLMED = _vol.groupby(_grp, observed=True).median()
VOLRATIO = VOLMED["BTC"] / VOLMED["NDX"]
# statistics shown in Table 4: K = 1, 5, 10 and lags 2-5 (from K = 5)
_shown = [x["p"] for per in CN for x in CN[per]] + [x["p_ex1"] for per in CN for x in CN[per] if x["K"] == 5]
n_cn_tests = len(_shown)
n_cn_rej = sum(q < 0.05 for q in _shown)
# NASDAQ-100 -> Bitcoin p-values shown in Tables 4 and 7
_n2b_shown = ([x["p"] for per in CN for x in CN[per] if x["direction"] == "NDX->BTC"]
              + [x["p_ex1"] for per in CN for x in CN[per] if x["direction"] == "NDX->BTC" and x["K"] == 5]
              + [x["p"] for x in CNR if x["direction"] == "NDX->BTC" and x["K"] == 5])


def floor2(x):
    """Lower bound to two decimals, for statements of the form 'all p > ...'."""
    return f"{__import__('math').floor(x * 100) / 100:.2f}"


# ------------------------------------------------------------------ document
doc = Document()
doc.core_properties.title = TITLE
doc.core_properties.author = "Victor Odhiambo Adero"
doc.core_properties.last_modified_by = "Victor Odhiambo Adero"
doc.core_properties.subject = "Research preprint on daily returns and weekly volatility"
doc.core_properties.keywords = "Bitcoin, NASDAQ-100, volatility, DCC-GARCH, spillovers"
doc.core_properties.comments = ""
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Cm(2.5))
TEXTW = 21 - 5.0

FONT = "Times New Roman"


def set_font(style, size, bold=None, italic=None):
    style.font.name = FONT
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]


st = doc.styles["Normal"]
set_font(st, 12)
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.line_spacing = 1.5
for name, size, it in (("Heading 1", 13, False), ("Heading 2", 12, False), ("Heading 3", 12, True)):
    h = doc.styles[name]
    set_font(h, size, bold=True, italic=it)
    h.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
    h.paragraph_format.space_after = Pt(4)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.line_spacing = 1.15
set_font(doc.styles["Title"], 16, bold=True)
style = doc.styles["Title"]
for line in style.element.xpath("./w:pPr/w:pBdr"):
    line.getparent().remove(line)
style.paragraph_format.keep_with_next = True
st.paragraph_format.widow_control = True
footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
foot = footer.add_run("Victor Odhiambo Adero    ·    Research preprint    ·    ")
foot.font.size = Pt(9)
foot.font.name = FONT
foot.font.color.rgb = RGBColor.from_string("555555")
page_number = OxmlElement("w:fldSimple")
page_number.set(qn("w:instr"), "PAGE")
footer._p.append(page_number)

BODY_TEXT = []  # everything printed, for the citation check


def runs(p, text, size=None, bold=None, italic=None):
    """Add text with *italic*, **bold**, ^superscript^ and _subscript_ markup."""
    for tok in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|\^[^^]+\^|_\{[^}]+\})", text):
        if not tok:
            continue
        b, i, sup, sub, t = bold, italic, False, False, tok
        if tok.startswith("**"):
            b, t = True, tok[2:-2]
        elif tok.startswith("*"):
            i, t = True, tok[1:-1]
        elif tok.startswith("^"):
            sup, t = True, tok[1:-1]
        elif tok.startswith("_{"):
            sub, t = True, tok[2:-1]
        r = p.add_run(t)
        r.bold = b
        r.italic = i
        if sup:
            r.font.superscript = True
        if sub:
            r.font.subscript = True
        if size:
            r.font.size = Pt(size)
    BODY_TEXT.append(re.sub(r"[*^]|_\{|\}", "", text))
    return p


def para(text, align="justify", size=None, after=None, before=None, indent_first=True, spacing=None,
         bold=None, italic=None, keep=False):
    p = doc.add_paragraph()
    p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "center": WD_ALIGN_PARAGRAPH.CENTER,
                   "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if before is not None:
        p.paragraph_format.space_before = Pt(before)
    if spacing:
        p.paragraph_format.line_spacing = spacing
    if keep:
        p.paragraph_format.keep_with_next = True
    runs(p, text, size, bold, italic)
    return p


def head(text, level=1):
    doc.add_heading(text, level=level)
    BODY_TEXT.append(text)


EQ = [0]


def eq(text):
    EQ[0] += 1
    p = doc.add_paragraph()
    p.paragraph_format.tab_stops.add_tab_stop(Cm(TEXTW / 2), WD_TAB_ALIGNMENT.CENTER)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(TEXTW), WD_TAB_ALIGNMENT.RIGHT)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(6)
    runs(p, "\t" + text + f"\t({EQ[0]})")
    return EQ[0]


def border(el, edges, sz=8):
    pr = el.get_or_add_tcPr() if el.tag.endswith("tc") else el
    b = OxmlElement("w:tcBorders")
    for edge in edges:
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:color"), "000000")
        b.append(e)
    pr.append(b)


TABN = [0]


def table(caption, rows, widths, note=None, align=None, size=10):
    """Three-rule table: rule above and below the header, rule at the bottom."""
    TABN[0] += 1
    cp = para(f"**Table {TABN[0]}.** {caption}", align="left", after=4, spacing=1.15, keep=True)
    cp.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for column, width in zip(t.columns, widths):
        column.width = Cm(width)
    for ri, row in enumerate(rows):
        for ci_, val in enumerate(row):
            c = t.cell(ri, ci_)
            c.width = Cm(widths[ci_])
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.keep_with_next = bool(note) or ri < len(rows) - 1
            a = (align[ci_] if align else ("left" if ci_ == 0 else "center"))
            p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                           "right": WD_ALIGN_PARAGRAPH.RIGHT}[a]
            runs(p, str(val), size=size, bold=(ri == 0) or None)
            edges = []
            if ri == 0:
                edges = ["top", "bottom"]
            if ri == len(rows) - 1:
                edges.append("bottom")
            if edges:
                border(c._tc, edges)
    if note:
        para(note, align="left", size=9, after=10, spacing=1.0, before=3)
    else:
        para("", after=6)
    return TABN[0]


FIGN = [0]


def figure(path, caption, width=TEXTW):
    FIGN[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width))
    para(f"**Figure {FIGN[0]}.** {caption}", align="left", size=10, after=12, spacing=1.0)
    return FIGN[0]


# ================================================================== TITLE PAGE
p = doc.add_paragraph(style="Title")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
runs(p, TITLE[0].upper() + TITLE[1:])
para("Victor Odhiambo Adero", align="center", after=0, bold=True)
para("Independent researcher · Research preprint · 28 December 2026", align="center", size=10, after=0)
contact = para("", align="center", size=10, after=12)
for label, url in (("https://doi.org/10.5281/zenodo.25709029", "https://doi.org/10.5281/zenodo.25709029"),
                   ("Contact the author", "https://aderovick.github.io/contact/")):
    if contact.text:
        contact.add_run("    ·    ").font.size = Pt(10)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), contact.part.relate_to(url, RT.HYPERLINK, is_external=True))
    run = contact.add_run(label)
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor.from_string("204766")
    run.underline = True
    link.append(run._r)
    contact._p.append(link)

para("**Abstract**", align="left", after=2)
para(
    "Does volatility in Bitcoin help predict volatility in the NASDAQ-100, or vice versa? "
    f"Using {S['daily_n']:,} paired daily returns and {S['weekly_n']} weekly observations from February 2015 "
    "to December 2026, this study compares dynamic conditional correlations, Cheung–Ng tests on "
    "GJR-GARCH residuals and Diebold–Yilmaz spillovers in weekly log realized variance. Daily return "
    f"correlations rose from {n(CD['2015-2019']['r'])} in 2015–2019 to {n(CD['2020-2021']['r'])} "
    f"in 2020–2021 and {n(CD['2022-2023']['r'])} in 2022–2023, then fell to "
    f"{n(CD['2024-2026']['r'])} in 2024–2026. Block bootstrap intervals leave the second increase "
    "uncertain. The ten-week spillover index rose from "
    f"{n(SP['2015-2019']['total'], 1)}% in the first period to {n(SP['2022-2023']['total'], 1)}% in "
    f"2022–2023 and fell to {n(SP['2024-2026']['total'], 1)}% in the last period. One of "
    f"{n_cn_tests} baseline daily tests rejects at the nominal 5% level. This result is sensitive to "
    "lag selection and does not survive a correction for multiple testing. Weekly Granger tests "
    "do not reject, and all net-spillover intervals include zero. Both markets often moved together, "
    "but the estimates provide little consistent evidence that either led the other.",
    spacing=1.15, size=11)
para("**Keywords**  Bitcoin, NASDAQ-100, volatility spillover, DCC-GARCH, causality in variance, "
     "Diebold–Yilmaz index, spot Bitcoin ETF", align="left", spacing=1.15, size=11, after=2)
para("**JEL classification**  C32, C58, G11, G15", align="left", spacing=1.15, size=11)

# ================================================================== 1 INTRODUCTION
head("1. Introduction")
para(
    "Early studies of Bitcoin found it largely cut off from conventional assets. Corbet et al. (2018) "
    "described cryptocurrencies as relatively isolated from other financial markets, Baur et al. (2018) "
    "found Bitcoin returns uncorrelated with stocks, bonds and commodities in both calm and turbulent "
    "periods, and Bouri et al. (2017) concluded that Bitcoin served mainly as a diversifier. That picture "
    "did not survive 2020. Studies of the pandemic period report that the volatility of Bitcoin and of "
    "equity markets became linked (Ghorbel and Jeribi, 2021; Maghyereh and Abdoh, 2022), and an "
    "International Monetary Fund note estimated that spillovers from Bitcoin to US equity volatility "
    "rose sharply after the onset of COVID-19 (Iyer, 2022). On 10 January 2024 the US Securities and "
    "Exchange Commission approved the listing of spot Bitcoin exchange-traded products (SEC, 2024), "
    "so investors can now hold Bitcoin through an ordinary brokerage account alongside equity index "
    "funds. Two recent studies of the post-approval period disagree: Lee and Lee (2026) report "
    "stronger two-way risk transmission between Bitcoin and equities, whereas Kang and Lee (2026) "
    "find that short-horizon connectedness fell after approval.")
para(
    "This paper studies the link between Bitcoin and the NASDAQ-100 over twelve years, from February "
    "2015 to December 2026, a span that covers the early market, the pandemic boom, the 2022–2023 "
    "downturn and nearly three years of spot-ETF trading. It asks three questions. How strongly do the "
    "two markets co-move, and has this changed across these periods? Does a volatility shock in one "
    "market predict volatility in the other? And how much of each market's volatility forecast error "
    "is attributable to the other, and in which direction?")
para(
    "Three features set the study apart. The first is the choice of index. Most studies pair Bitcoin "
    "with the S&P 500 or a global equity index, but the NASDAQ-100, dominated by large technology "
    "firms, is the natural comparison for an asset often traded as a high-growth risk asset, and "
    "Valadkhani (2024) finds that Bitcoin's causal links with US equities are concentrated in the "
    "technology sector. The second is that each question gets a method able to answer it. A DCC model "
    "(Engle, 2002) describes the strength of co-movement but is symmetric, so it cannot say which market "
    "leads; the Cheung and Ng (1996) test addresses lead and lag in volatility directly; and the "
    "Diebold and Yilmaz (2012) index measures the size and direction of spillovers in a vector "
    "autoregression. The paper compares one-week and ten-week spillover estimates, reports bootstrap "
    "intervals for each period and examines how daily results change when the first lag is omitted.")
para(
    "The annual mean conditional correlation rose after 2019, peaked in "
    "2022 and fell back in 2024–2025 before rising again in 2026. A single daily association at lag "
    "one is sensitive to the choice of lags. Differences in observation times offer one explanation. "
    "Weekly tests provide little support for a stable predictive relationship in either direction. "
    "A high spillover index alone therefore gives little guidance on which market moved first.")
para(
    "Section 2 reviews the literature. Section 3 describes the data, Section 4 the methods and "
    "Section 5 the results. Section 6 discusses what they mean, and Section 7 concludes.")

# ================================================================== 2 LITERATURE
head("2. Related literature")
head("2.1 Modelling Bitcoin volatility", 2)
para(
    "Conditional heteroskedasticity models, starting with the ARCH model of Engle (1982) and the GARCH "
    "model of Bollerslev (1986), are the standard tools for asset volatility. Bollerslev (1987) added "
    "Student-t errors to capture fat tails, and Glosten et al. (1993) allowed negative shocks to raise "
    "volatility more than positive ones. Katsiampa (2017) compared GARCH-type specifications for "
    "Bitcoin and found that the choice of model matters for fit. Dyhrberg (2016) used GARCH models to "
    "compare Bitcoin with gold and the US dollar, and Conrad et al. (2018) used a GARCH-MIDAS model to "
    "relate the long-term component of cryptocurrency volatility to conditions in US financial markets. "
    "Andersen and Bollerslev (1998) showed that realized volatility, built from higher-frequency "
    "returns, is a far more accurate measure of the latent volatility that such models forecast, which "
    "motivates the weekly realized measure used in Section 4.")
head("2.2 Bitcoin and conventional assets", 2)
para(
    "The early literature emphasized separation. Corbet et al. (2018) and Baur et al. (2018) found "
    "little connection between Bitcoin and conventional assets, Bouri et al. (2017) found that Bitcoin "
    "was a poor hedge but a useful diversifier, and Klein et al. (2018) showed that its volatility, "
    "correlation and portfolio behaviour were unlike those of gold. Later work, using data that include "
    "2020, reports closer links. Ghorbel and Jeribi (2021) estimated BEKK and DCC models for five "
    "cryptocurrencies alongside the S&P 500, the NASDAQ, the VIX, oil and gold; they found weak links in "
    "calm periods and higher correlations with stock indexes from early 2020. Nguyen (2022) found that "
    "S&P 500 returns affected Bitcoin in high-uncertainty periods. Hung (2022) used the "
    "Diebold–Yilmaz index with daily data to the end of 2021 and found the S&P 500 to be a net receiver "
    "of volatility from Bitcoin, with links that were generally small but strengthened during the "
    "pandemic. Maghyereh and Abdoh (2022), using high-frequency data, found that Bitcoin's volatility "
    "links with stocks turned from weak to positive during the pandemic. Zhao and Zhang (2023) reported "
    "time-varying and asymmetric dependence between Bitcoin and stock markets in a TVP-VAR model. "
    "Valadkhani (2024) found that Bitcoin Granger-causes returns only in the US technology sector, and "
    "only in pullbacks. Iyer (2022) estimated that spillovers from Bitcoin explained about 14–18% of the "
    "variation in US and emerging-market equity volatility after the onset of COVID-19.")
head("2.3 The spot-ETF period", 2)
para(
    "Spot Bitcoin exchange-traded products began trading after the approval of 10 January 2024 "
    "(SEC, 2024). Lee and Lee (2026) used DCC-GARCH and TVP-VAR models around the approval and report "
    "that Bitcoin's correlation with stocks turned from declining to rising, with stronger two-way risk "
    "transmission. Kang and Lee (2026), with a frequency-dependent TVP-VAR on data from January 2020 to "
    "October 2025, report the opposite: short-horizon connectedness fell after approval, the shift "
    "began in 2023, and Bitcoin remained a net receiver of spillovers. This study extends the sample "
    "to December 2026 and adds tests of direction.")
head("2.4 What the methods can and cannot show", 2)
para(
    "Several studies infer the direction of spillovers from DCC estimates (e.g., Özdemir, 2022, among "
    "cryptocurrencies, and Kumar and Anandarao, 2019). The DCC correlation is symmetric in the two "
    "series, however, so it measures the strength of co-movement but cannot identify which market "
    "transmits to which. The causality-in-variance test of Cheung and Ng (1996) asks directly whether "
    "past squared shocks in one market help predict current squared shocks in the other. The spillover "
    "index of Diebold and Yilmaz (2009, 2012) decomposes forecast-error variances in a vector "
    "autoregression. The 2012 version uses the generalized variance decomposition of Koop et al. "
    "(1996) and Pesaran and Shin (1998), which does not depend on the order of the variables but, "
    "because it does not orthogonalize the shocks, attributes part of any same-period correlation to "
    "both directions at once. Antonakakis et al. (2020) refined these measures with time-varying "
    "parameters. A spillover index can therefore be large even when neither variable helps forecast "
    "the other. Section 4 compares horizons and describes a separate test of lagged effects.")

# ================================================================== 3 DATA
head("3. Data")
para(
    "Bitcoin prices are the Coinbase Bitcoin series (CBBTCUSD), in US dollars, recorded daily including "
    "weekends at 5 p.m. PST according to FRED (Coinbase, 2026). The equity series is the daily close "
    "of the NASDAQ-100 index (NASDAQ100, Nasdaq, 2026). Both series came from FRED, Federal Reserve "
    "Bank of St. Louis, on 28 December 2026. The sample begins on 1 February 2015 because the early "
    "Bitcoin record contains many gaps and an abrupt drop followed by a rebound. The later gap on "
    "4 September 2020 produces a two-day Bitcoin return in the native calendar. In the paired series, "
    "the next common close after 3 September is 8 September.")
para(
    "Daily returns are 100 times the change in log prices, computed on the days on which both markets "
    "have a closing value. A Bitcoin return on a Monday therefore covers the weekend. This gives "
    f"{S['daily_n']:,} paired returns from {date(S['start'])} to {date(S['end'])}. The index usually "
    "closes at 4 p.m. Eastern time, several hours before the Bitcoin observation. News between those "
    "times can influence Bitcoin on day *t* and the index at its next close. An apparent lead of one "
    "trading day could therefore reflect the observation schedule.")
para(
    "For the spillover index, weekly realized variance is the sum of squared daily log returns within "
    "each week ending on Friday. Each series uses its own trading calendar. The model uses the log of "
    "this weekly sum. Aggregation reduces the relative timing gap but cannot eliminate it. The "
    f"{S['weekly_n']} weekly observations run from the week ending {date(S['weekly_start'])} to the "
    f"week ending {date(S['weekly_end'])}. The final equity observation falls on 24 December.")
para(
    "Four calendar periods describe the evolution of the relationship. They cover the early market "
    "(2015–2019), the pandemic and subsequent boom (2020–2021), the downturn (2022–2023) and the "
    "years spanning spot ETF approval and subsequent trading (2024–2026). The last interval starts "
    "before the January decision. The design does not identify an effect of approval.")

t1rows = [["Statistic", "Bitcoin", "NASDAQ-100"]]
for key, lab, d in [("n", "Observations", 0), ("mean", "Mean (%)", 3), ("sd", "Standard deviation (%)", 3),
                    ("min", "Minimum (%)", 2), ("max", "Maximum (%)", 2), ("skew", "Skewness", 2),
                    ("exkurt", "Excess kurtosis", 2), ("jb", "Jarque–Bera", 0)]:
    t1rows.append([lab] + [(f"{DS[c][key]:,}" if d == 0 and key == "n" else n(DS[c][key], d)) for c in ("BTC", "NDX")])
t1rows.append(["Ljung–Box *Q*(10), returns"] + [f"{n(DS[c]['q10'], 1)} ({pv(DS[c]['q10_p'])})" for c in ("BTC", "NDX")])
t1rows.append(["Ljung–Box *Q*(10), squared returns"] + [f"{n(DS[c]['q2_10'], 1)} ({pv(DS[c]['q2_10_p'])})" for c in ("BTC", "NDX")])
t1rows.append(["ADF, weekly log realized variance"] + [f"{n(R['adf_logrv'][c]['stat'])} ({pv(R['adf_logrv'][c]['p'])})" for c in ("BTC", "NDX")])
T1 = table("Descriptive statistics of daily returns, February 2015 to December 2026.", t1rows, [7.0, 4.2, 4.2],
           note="*Note:* Returns are 100 × log price changes on common trading days. The Jarque–Bera test "
                "rejects normality for both series (*p* < 0.001). *p*-values in parentheses. ADF is the "
                "augmented Dickey–Fuller statistic with a constant and lag length chosen by BIC.")

# ================================================================== 4 METHODS
head("4. Methods")
head("4.1 Univariate volatility models", 2)
para("Each daily return series is modelled with a constant mean and a GJR-GARCH(1,1) variance "
     "(Glosten et al., 1993) with standardized Student-t errors (Bollerslev, 1987):", keep=True)
e1 = eq("*r*_{t} = *μ* + *ε*_{t},   *ε*_{t} = *σ*_{t}*z*_{t},   *z*_{t} ~ *t*(*ν*)")
e2 = eq("*σ*^2^_{t} = *ω* + (*α* + *γ*·1[*ε*_{t−1} < 0]) *ε*^2^_{t−1} + *β σ*^2^_{t−1}")
para(
    "where *γ* > 0 means that negative returns raise volatility more than positive ones. Persistence is "
    "*α* + *β* + *γ*/2. Parameters are estimated by maximum likelihood with robust standard errors using "
    "the arch package (Sheppard et al., 2026). The standardized residuals "
    "*z*_{t} = *ε*_{t}/*σ*_{t} are the inputs to the DCC model and the causality-in-variance tests. "
    "Section 5.7 repeats the tests with a symmetric GARCH(1,1) and an EGARCH(1,1) filter.")
head("4.2 Dynamic conditional correlation", 2)
para("Following Engle (2002), the correlation between the two standardized residuals evolves as",
     keep=True)
e3 = eq("**Q**_{t} = (1 − *a* − *b*) **Q̄** + *a* **z**_{t−1}**z**′_{t−1} + *b* **Q**_{t−1}")
para(
    "where **Q̄** is the sample covariance of **z**_{t}, and the conditional correlation is "
    "*ρ*_{t} = *q*_{12,t} / (*q*_{11,t} *q*_{22,t})^1/2^. The parameters *a* ≥ 0 and *b* ≥ 0, with "
    "*a* + *b* < 1, are estimated in a second step by Gaussian quasi-maximum likelihood. Their standard "
    "errors come from the inverse Hessian of the second-step likelihood. They omit uncertainty from "
    "the first step and should be treated as approximate. The path of *ρ*_{t} is summarized by period.")
head("4.3 Causality in variance", 2)
para(
    "Let *u*_{t} and *v*_{t} be the demeaned squared standardized residuals of the two markets, and "
    "*r*_{uv}(*k*) the sample correlation between *u*_{t−k} and *v*_{t}. Under the null hypothesis that "
    "past volatility shocks in the first market do not help predict volatility in the second, the "
    "Cheung and Ng (1996) statistic", keep=True)
e4 = eq("*S* = *T* Σ_{k=1}^K^ *r*_{uv}(*k*)^2^")
para(
    "has a chi-square reference distribution with *K* degrees of freedom under regularity conditions. "
    "*T* counts observations. Tests cover both directions and *K* = 1, 5 and 10 for the full sample "
    "and each period, refitting the volatility models within each period. Tests over lags 2–5 use four "
    "degrees of freedom. Dropping the first lag probes sensitivity to timing, though a genuine short "
    "lead could disappear too. The fitted Bitcoin Student-t distribution has fewer than four degrees "
    "of freedom and hence lacks a finite fourth moment. The chi-square approximation for squared "
    "residuals is uncertain here. We treat the resulting *p*-values as exploratory.")
head("4.4 Spillover index", 2)
para(
    "Let **y**_{t} hold the weekly log realized variances of Bitcoin and the NASDAQ-100. A vector "
    "autoregression of order *p*, with *p* chosen by the Bayesian information criterion (Schwarz, 1978) "
    "from one to four lags, is estimated by least squares. With moving-average coefficients **Φ**_{h} and "
    "residual covariance **Σ** (elements *σ*_{ij}), the generalized forecast-error variance share of "
    "variable *i* due to shocks in variable *j* at horizon *H* is (Koop et al., 1996; Pesaran and Shin, "
    "1998)", keep=True)
e5 = eq("*θ*_{ij}(*H*) = *σ*_{jj}^−1^ Σ_{h=0}^H−1^ (**e**′_{i}**Φ**_{h}**Σe**_{j})^2^ / "
        "Σ_{h=0}^H−1^ (**e**′_{i}**Φ**_{h}**ΣΦ**′_{h}**e**_{i})")
para(
    "where **e**_{i} is a selection vector. Each row is divided by its sum so that shares add to 100%. "
    "Following Diebold and Yilmaz (2012), the directional spillover from Bitcoin to the NASDAQ-100 is "
    "the share of the index's forecast-error variance attributed to Bitcoin shocks, and vice versa; the "
    "total spillover index is the average of the two; and the net spillover of Bitcoin is the "
    "difference between what it transmits and what it receives. The horizon is *H* = 10 weeks, as in "
    "Diebold and Yilmaz (2009) for weekly data.")
para(
    "At *H* = 1 the two-variable index depends only on the correlation of innovations within the "
    "same week. At longer horizons the lag coefficients also matter. The normalization changes with "
    "the horizon, so the one-week value is a benchmark. Subtracting it from the ten-week value "
    "cannot isolate transmission over time. Separate Granger Wald tests use HC3 standard errors "
    "(MacKinnon and White, 1985) to assess whether lagged values of one series help predict the other.")
head("4.5 Inference and rolling estimates", 2)
para(
    "Confidence intervals for the directional, total and net spillovers come from a residual bootstrap "
    "with 999 replications: residual vectors are resampled with replacement, new series are built "
    "recursively from the estimated VAR, the VAR is re-estimated, and the 2.5th and 97.5th percentiles "
    "of the bootstrap distribution form the interval. Resampling whole residual vectors preserves the "
    "same-week dependence. Fisher’s *z* calculations for daily correlations treat days as independent. "
    f"To assess sensitivity to serial dependence, we also draw {CS['replications']:,} circular block "
    "bootstrap samples within each period, resampling paired daily returns together. Blocks wrap at "
    "the period boundary. We compare adjacent periods using percentile intervals for the later "
    "correlation minus the earlier one. Block lengths are 5, 10 and 20 trading days. Rolling "
    f"spillover estimates use {RO['baseline']['window']}-week windows and the full-sample lag order "
    f"(*p* = {RO['baseline']['p']}).")
para(
    "All estimation is done in Python. The GJR-GARCH, symmetric GARCH and EGARCH models use the arch "
    "package (Sheppard et al., 2026), and the diagnostic tests use statsmodels (Seabold and Perktold, "
    "2010). The DCC estimator, the Cheung–Ng test, the spillover index, the bootstrap and the HC3 "
    "Granger tests were written for this study and are checked against simulated data with known "
    "properties in the accompanying test suite.")

# ================================================================== 5 RESULTS
head("5. Results")
head("5.1 Descriptive statistics", 2)
para(
    f"Table {T1} summarizes the daily returns. Bitcoin's daily standard deviation, "
    f"{n(DS['BTC']['sd'])}%, is about {DS['BTC']['sd'] / DS['NDX']['sd']:.0f} times that of the "
    f"NASDAQ-100 ({n(DS['NDX']['sd'])}%). Both series are negatively skewed and fat-tailed (excess "
    f"kurtosis {n(DS['BTC']['exkurt'], 1)} and {n(DS['NDX']['exkurt'], 1)}). The largest one-day falls in "
    "both series occurred in March 2020. The Ljung–Box statistics on squared returns are large, "
    "confirming strong volatility clustering. The augmented Dickey–Fuller test rejects a unit root in "
    "both weekly log realized variance series, so the VAR is estimated in levels. Figure 1 plots weekly "
    f"realized volatility. Bitcoin's volatility exceeded the index's in {int((_vol['BTC'] > _vol['NDX']).sum())} "
    f"of {len(_vol)} weeks. The ratio of median annualized volatilities moved from "
    f"{VOLRATIO['2015-2019']:.1f} in 2015–2019 to "
    f"{VOLRATIO['2022-2023']:.1f} in 2022–2023 and {VOLRATIO['2024-2026']:.1f} in 2024–2026.")
F1 = figure(ROOT / "figures" / "fig1_volatility.png",
            "Weekly realized volatility, annualized, February 2015 to December 2026 (log scale). "
            "Shaded and unshaded bands mark the four periods.")

head("5.2 Univariate models", 2)


def g(c, k, d=3):
    x = G[c][k]
    return f"{n(x['est'], d)} ({n(x['se'], d)})"


t2rows = [["Parameter", "Bitcoin", "NASDAQ-100"],
          ["*μ*", g("BTC", "mu"), g("NDX", "mu")],
          ["*ω*", g("BTC", "omega"), g("NDX", "omega")],
          ["*α*", g("BTC", "alpha[1]"), g("NDX", "alpha[1]")],
          ["*γ*", g("BTC", "gamma[1]"), g("NDX", "gamma[1]")],
          ["*β*", g("BTC", "beta[1]"), g("NDX", "beta[1]")],
          ["*ν*", g("BTC", "nu", 2), g("NDX", "nu", 2)],
          ["Persistence *α* + *β* + *γ*/2", n(G["BTC"]["persistence"], 3), n(G["NDX"]["persistence"], 3)],
          ["Log-likelihood", n(G["BTC"]["loglik"], 1), n(G["NDX"]["loglik"], 1)],
          ["*Q*^2^(10), standardized residuals (*p*)", pv(G["BTC"]["q2_10_std_p"]), pv(G["NDX"]["q2_10_std_p"])],
          ["**DCC(1,1)**", "", ""],
          ["*a*", f"{n(DCC['alpha'], 3)} ({n(DCC['se_alpha'], 3)})", ""],
          ["*b*", f"{n(DCC['beta'], 3)} ({n(DCC['se_beta'], 3)})", ""],
          ["*a* + *b*", n(DCC["alpha"] + DCC["beta"], 3), ""]]
T2 = table("GJR-GARCH(1,1)-*t* and DCC(1,1) estimates, full sample.", t2rows, [7.0, 4.2, 4.2],
           note="*Note:* Robust standard errors in parentheses for the GJR-GARCH parameters; for the DCC "
                "parameters, standard errors from the second-step Hessian, which ignore first-step "
                "estimation error. *Q*^2^(10) is the Ljung–Box test on squared standardized residuals.")
para(
    f"Table {T2} reports the full-sample estimates. Volatility is highly persistent in both markets. For "
    f"Bitcoin, the estimated persistence ({n(G['BTC']['persistence'], 3)}) lies at the boundary of the "
    "finite-variance region. At that boundary the model provides no finite long-run variance. "
    f"The leverage coefficient for Bitcoin is imprecise (*γ* = {n(G['BTC']['gamma[1]']['est'], 3)}, *p* = "
    f"{pv(G['BTC']['gamma[1]']['p'])}). Its fitted errors have very heavy tails (*ν* = {n(G['BTC']['nu']['est'], 2)}). The "
    f"NASDAQ-100 shows a strong leverage effect (*γ* = {n(G['NDX']['gamma[1]']['est'], 3)}, *p* "
    f"{pv(G['NDX']['gamma[1]']['p'])}): almost all of its response to news comes from negative returns, "
    f"and the symmetric term *α* is not significant (*p* = {pv(G['NDX']['alpha[1]']['p'])}). The "
    "Ljung–Box tests find no significant remaining autocorrelation in the squared standardized "
    "residuals at the reported lag. Heavy tails still complicate inference.")

head("5.3 Dynamic correlation", 2)
t3rows = [["Period", "Days", "Return correlation [95% CI]", "Mean DCC *ρ*", "10th–90th percentile of *ρ*",
           "Change test *z* (*p*)"]]
for k in ["full"] + PER:
    ch = ""
    idx = PER.index(k) if k in PER else -1
    if idx > 0:
        c = CC[(PER[idx - 1], k)]
        ch = f"{n(c['z'])} ({pv(c['p'])})"
    t3rows.append([PLAB[k], f"{CD[k]['n']:,}", f"{n(CD[k]['r'])} {ci(CD[k]['ci'], 2)}", n(RB[k]["mean"]),
                   f"{n(RB[k]['p10'])} to {n(RB[k]['p90'])}", ch])
T3 = table("Correlation between daily Bitcoin and NASDAQ-100 returns by period.", t3rows,
           [2.6, 1.4, 3.8, 2.0, 3.2, 3.0], size=9,
           note="*Note:* Nominal Fisher intervals and change tests assume independent pairs across days. "
                "The change test compares adjacent periods. See the text for block bootstrap intervals. "
                "*ρ* is the conditional correlation from the full-sample DCC model.")
para(
    f"The DCC parameters in Table {T2} sum to {n(DCC['alpha'] + DCC['beta'], 3)}, suggesting persistent "
    f"dependence. In 2015–2019 the return correlation was {n(CD['2015-2019']['r'])} and the mean conditional "
    f"correlation was {n(RB['2015-2019']['mean'])}. Table {T3} and Figure 2 show the subsequent rise. "
    f"The conditional correlation peaked at {n(RHO.max())} on {date(RHO.idxmax())}. Its annual mean "
    f"fell from {n(yr_rho[2023])} in 2023 to {n(yr_rho[2024])} in 2024 and {n(yr_rho[2025])} in 2025, "
    f"then rose to {n(yr_rho[2026])} in 2026.")
para(
    "The increase from the first period to 2020–2021 remains clear with ten-day blocks. The "
    f"95% interval for the change is {ci(BC['2020-2021']['ci'], 3)}. The next increase, from "
    f"{n(CD['2020-2021']['r'])} to {n(CD['2022-2023']['r'])}, is less certain. The interval "
    f"{ci(BC['2022-2023']['ci'], 3)} includes zero. The decline in the last period has an interval "
    f"of {ci(BC['2024-2026']['ci'], 3)}. Blocks of five and twenty days give the same qualitative "
    "conclusions about these three changes.")
F2 = figure(ROOT / "figures" / "fig2_dcc.png",
            "Conditional correlation between Bitcoin and NASDAQ-100 returns from the DCC(1,1) model. "
            "Dashed lines show the mean in each period.")

head("5.4 Causality in variance", 2)
t4rows = [["Period", "Direction", "*K* = 1", "*K* = 5", "*K* = 10", "Lags 2–5"]]
for k in ["full"] + PER:
    for dlab, dkey in [("Bitcoin → NASDAQ-100", "BTC->NDX"), ("NASDAQ-100 → Bitcoin", "NDX->BTC")]:
        a1, a5, a10 = cn(k, dkey, 1), cn(k, dkey, 5), cn(k, dkey, 10)
        t4rows.append([PLAB[k] if dkey == "BTC->NDX" else "", dlab,
                       f"{n(a1['S'])} ({pv(a1['p'])})", f"{n(a5['S'])} ({pv(a5['p'])})",
                       f"{n(a10['S'])} ({pv(a10['p'])})", f"{n(a5['S_ex1'])} ({pv(a5['p_ex1'])})"])
T4 = table("Cheung–Ng tests of causality in variance, daily standardized residuals.", t4rows,
           [2.4, 3.8, 2.4, 2.4, 2.4, 2.6], size=9,
           note="*Note:* Exploratory *S* statistics with nominal *p*-values in parentheses. The chi-square "
                "reference uses *K* degrees of freedom (4 for lags 2–5). GJR-GARCH(1,1)-*t* "
                "models are re-estimated within each period.")
k1 = cn("2024-2026", "BTC->NDX", 1)
k5 = cn("2024-2026", "BTC->NDX", 5)
k5b = cn("2022-2023", "BTC->NDX", 5)
para(
    f"Table {T4} contains {n_cn_tests} tests. Only one has a nominal *p*-value below 0.05. For "
    f"Bitcoin to the NASDAQ-100 in 2024–2026, the one-lag statistic is {n(k1['S'])} "
    f"(*p* = {k1['p']:.4f}). For five lags *p* = {k5['p']:.4f}, and for lags 2–5 "
    f"*p* = {pv(k5['p_ex1'])}. Different observation times could contribute to the lag-one result. "
    f"No test meets a Bonferroni threshold of {0.05 / n_cn_tests:.5f} for this table. "
    "The evidence for a directional lead is weak even before accounting for the uncertain "
    "reference distribution.")

head("5.5 Spillover index", 2)


def sprow(lab, key, d=1, ci_key=None):
    out = [lab]
    for k in ["full"] + PER:
        v = SP[k][key]
        out.append(n(v, d) + (f" {ci(SP[k][ci_key], d)}" if ci_key else ""))
    return out


t5rows = [["", "Full sample", "2015–2019", "2020–2021", "2022–2023", "2024–2026"],
          ["VAR lag order *p*"] + [str(SP[k]["p"]) for k in ["full"] + PER],
          ["Weeks after lags"] + [str(SP[k]["n"]) for k in ["full"] + PER],
          sprow("Bitcoin → NASDAQ-100 (%)", "btc_to_ndx", ci_key="btc_to_ndx_ci"),
          sprow("NASDAQ-100 → Bitcoin (%)", "ndx_to_btc", ci_key="ndx_to_btc_ci"),
          sprow("Total spillover (%)", "total", ci_key="total_ci"),
          sprow("Net, Bitcoin (pp)", "net_btc", ci_key="net_btc_ci"),
          sprow("Benchmark at *H* = 1 (%)", "total_h1"),
          sprow("VAR residual correlation", "resid_corr", d=2),
          ["Granger, Bitcoin → NASDAQ-100: *W* (*p*)"] +
          [f"{n(SP[k]['granger_btc_to_ndx']['W'])} ({pv(SP[k]['granger_btc_to_ndx']['p'])})" for k in ["full"] + PER],
          ["Granger, NASDAQ-100 → Bitcoin: *W* (*p*)"] +
          [f"{n(SP[k]['granger_ndx_to_btc']['W'])} ({pv(SP[k]['granger_ndx_to_btc']['p'])})" for k in ["full"] + PER]]
T5 = table("Diebold–Yilmaz spillovers between weekly log realized variances (*H* = 10 weeks).", t5rows,
           [3.5, 2.5, 2.5, 2.5, 2.5, 2.5], size=8.5,
           note="*Note:* 95% residual-bootstrap intervals (999 replications) in brackets. Net is Bitcoin's "
                "spillover to the NASDAQ-100 minus its spillover from it, in percentage points (pp). The "
                "one-week benchmark is the index at *H* = 1, which reflects only the correlation of the "
                "VAR residuals. Granger statistics are HC3-robust Wald tests with *p* degrees of freedom. The "
                "VAR lag order is chosen by BIC within each sample.")
para(
    f"Table {T5} and Figure 3 report the spillover estimates. Over the full sample the spillovers are "
    f"small: {n(SP['full']['btc_to_ndx'], 1)}% of the NASDAQ-100's ten-week forecast-error variance is "
    f"attributed to Bitcoin and {n(SP['full']['ndx_to_btc'], 1)}% of Bitcoin's to the index. They were "
    f"smallest in 2015–2019 (total {n(SP['2015-2019']['total'], 1)}%), and largest in 2022–2023, when "
    f"the total index reached {n(SP['2022-2023']['total'], 1)}% {ci(SP['2022-2023']['total_ci'])}, an "
    f"interval that excludes the 2015–2019 estimate. In 2024–2026 the total was "
    f"{n(SP['2024-2026']['total'], 1)}% {ci(SP['2024-2026']['total_ci'])}.")
para(
    "The interval for net spillover includes zero in every period. None of the weekly Granger "
    f"tests rejects at 5% (smallest *p* = {min(gr_p):.3f}). These tests may have little power in "
    "short samples. The one-week benchmark rises with the correlation of the weekly innovations. "
    f"It reaches {n(SP['2022-2023']['total_h1'], 1)}% in 2022–2023 and "
    f"{n(SP['2024-2026']['total_h1'], 1)}% in 2024–2026. In 2020–2021 the one-week estimate "
    f"({n(SP['2020-2021']['total_h1'], 1)}%) actually exceeds the ten-week estimate "
    f"({n(SP['2020-2021']['total'], 1)}%). These comparisons suggest that contemporaneous "
    "dependence matters, but cannot quantify a share attributable to common shocks. Short samples "
    "also make percentile intervals for the nonnegative index vulnerable to upward bias.")
F3 = figure(ROOT / "figures" / "fig3_periods.png",
            "Directional spillovers by period with 95% bootstrap intervals (weekly log realized "
            "variance, *H* = 10 weeks).")

head("5.6 Rolling estimates", 2)
mx = ROLL["total"].idxmax()
para(
    f"Figure 4 traces the directional spillovers over {RO['baseline']['n_windows']} rolling two-year "
    f"windows, the first ending on {date(ROLL.index[0])}. The average total spillover rises from period "
    f"to period: {n(mbp['2015-2019']['total'], 1)}% for windows ending in 2015–2019, "
    f"{n(mbp['2020-2021']['total'], 1)}% in 2020–2021, {n(mbp['2022-2023']['total'], 1)}% in 2022–2023 "
    f"and {n(mbp['2024-2026']['total'], 1)}% in 2024–2026. Within the last period, the average for "
    f"windows ending in 2024 ({n(yr_tot[2024], 1)}%) is lower than in 2023 ({n(yr_tot[2023], 1)}%). The "
    "fall in early 2024 occurs as the window moves past the turbulent weeks of 2022, so it cannot be "
    "attributed to the ETF approval alone. The index then climbs to its highest values in the sample: "
    f"the average for windows ending in 2026 is {n(yr_tot[2026], 1)}%, and the peak is "
    f"{n(ROLL['total'].max(), 1)}% in the window ending {date(mx)}. The overlapping windows share "
    "most observations and should not be treated as independent replications. "
    f"In {share_n2b:.0f}% of windows the spillover from the NASDAQ-100 to Bitcoin exceeds the spillover "
    "in the other direction, mostly since 2020. Read with the subperiod intervals, this is at most a weak tendency for the index to be the "
    "larger transmitter, not a significant net direction.")
F4 = figure(ROOT / "figures" / "fig4_rolling.png",
            f"Directional spillovers over a rolling {RO['baseline']['window']}-week window (VAR({RO['baseline']['p']}), "
            "*H* = 10 weeks), plotted at the window's end date.", width=14.4)

head("5.7 Robustness", 2)
t6rows = [["Variant", "Correlation with baseline: total", "Correlation with baseline: net",
           "Mean total (%)", "Windows with NASDAQ-100 → Bitcoin larger (%)", "Full-sample total (%)"]]
names = {"window78": "78-week window", "window156": "156-week window", "H5": "*H* = 5 weeks",
         "H20": "*H* = 20 weeks", "p1": "VAR(1)", "p2": "VAR(2) (baseline lag)"}
t6rows.append(["Baseline (104 weeks, VAR(2), *H* = 10)", "1.00", "1.00",
               n(ROLL["total"].mean(), 1), f"{share_n2b:.0f}", n(SP["full"]["total"], 1)])
for v in ["window78", "window156", "H5", "H20", "p1"]:
    x = ROB[v]
    t6rows.append([names[v], n(x["corr_total"]), n(x["corr_net"]), n(x["mean_total"], 1),
                   f"{100 * (1 - x['share_net_btc_positive']):.0f}", n(x["full_total"], 1)])
T6 = table("Robustness of the rolling spillover estimates.", t6rows, [4.2, 2.4, 2.4, 2.0, 2.8, 2.2], size=9,
           note="*Note:* Correlations are computed over the window end dates common to each variant and the "
                "baseline. The last column re-estimates the full-sample index under each variant's lag "
                "order and horizon (window length does not apply to it).")

t7rows = [["Filter", "Period", "BTC → NDX, *K* = 1", "BTC → NDX, *K* = 5", "BTC → NDX, lags 2–5",
           "NDX → BTC, *K* = 5"]]
for spec, slab in [("garch", "GARCH(1,1)-*t*"), ("egarch", "EGARCH(1,1)-*t*")]:
    for k in ["full"] + PER:
        a1, a5, b5 = cnr(spec, k, "BTC->NDX", 1), cnr(spec, k, "BTC->NDX", 5), cnr(spec, k, "NDX->BTC", 5)
        t7rows.append([slab if k == "full" else "", PLAB[k], pv(a1["p"]), pv(a5["p"]), pv(a5["p_ex1"]), pv(b5["p"])])
T7 = table("Cheung–Ng tests under alternative univariate filters (*p*-values).", t7rows,
           [3.0, 2.4, 2.6, 2.6, 2.8, 2.6], size=9,
           note="*Note:* BTC = Bitcoin; NDX = NASDAQ-100. Each filter is re-estimated within each period.")
cg = cnr("garch", "2022-2023", "BTC->NDX", 5)
ce = cnr("egarch", "2022-2023", "BTC->NDX", 5)
cgf = cnr("garch", "full", "BTC->NDX", 5)
para(
    f"Table {T6} varies the rolling design. The horizon makes almost no difference (correlations with "
    f"the baseline path above {floor2(min(ROB['H5']['corr_total'], ROB['H20']['corr_total']))}), nor does a VAR(1) "
    f"({n(ROB['p1']['corr_total'])} for the total). Window length matters more, as expected: a "
    f"78-week window gives a noisier path and a 156-week window a smoother one, with correlations of "
    f"{n(ROB['window78']['corr_total'])} and {n(ROB['window156']['corr_total'])} for the total. In every "
    f"variant the spillover from the NASDAQ-100 to Bitcoin is the larger one in "
    f"{min(var_shares):.0f}–{max(var_shares):.0f}% of windows, so that tendency does not depend on the "
    "design.")
para(
    f"Table {T7} repeats the causality-in-variance tests with a symmetric GARCH(1,1) and an EGARCH(1,1) "
    "filter. The tests shown for the direction from the NASDAQ-100 to Bitcoin do not reject at 5%. "
    "The nominal lag-one result in the other direction for 2024–2026 also appears under both "
    "alternative filters and weakens when the first lag is dropped. In 2022–2023, with the "
    "symmetric GARCH and EGARCH filters, the test "
    f"from Bitcoin to the index at *K* = 5 rejects (*p* = {pv(cg['p'])} and {pv(ce['p'])}), and "
    f"remains significant without lag 1 (*p* = {pv(cg['p_ex1'])} and {pv(ce['p_ex1'])}); in the full "
    f"sample the symmetric filter gives *p* = {pv(cgf['p_ex1'])} over lags 2–5. Under the GJR filter, "
    "which allows for leverage in the index, these results are not significant. The apparent leads "
    "depend on the filter, period and selected lags. The 2022–2023 weekly Granger test also fails "
    f"to reject (*p* = {pv(SP['2022-2023']['granger_btc_to_ndx']['p'])}).")

# ================================================================== 6 DISCUSSION
head("6. Discussion")
para(
    "Bitcoin and the NASDAQ-100 moved together more strongly after 2019. A change in their "
    "correlation says little about which asset led the other. The daily lead is sensitive to the "
    "filter and lag choice. The weekly predictive tests and intervals for net spillover offer little "
    "evidence of a consistent direction. Common exposures to liquidity or interest-rate news could "
    "produce this pattern. So could transmission within a trading day. The data cannot distinguish "
    "these explanations.")
para(
    "The results agree with the literature on the timing of the change. The jump in 2020 matches the "
    "rise in correlation reported by Ghorbel and Jeribi (2021) and the turn to positive volatility links "
    "reported by Maghyereh and Abdoh (2022). The size of the spillover in 2022–2023, about 13% of "
    "forecast-error variance in each direction, is comparable to the 14–18% share of equity volatility "
    "that Iyer (2022) attributes to Bitcoin. On direction, the results are more cautious than some "
    "earlier work. Hung (2022) found the S&P 500 to be a net receiver of volatility from Bitcoin; here "
    "the point estimates more often point the other way, and in no period is the net spillover "
    "distinguishable from zero. Studies that read direction from DCC estimates go further than the "
    "method allows. The generalized spillover index can reflect contemporaneous correlation. A "
    "one-week benchmark alongside direct tests of lagged terms clarifies the distinction.")
para(
    "For the spot-ETF period the evidence is mixed in a way that may reconcile the two recent studies. "
    "Through 2025 the correlation and the rolling spillover index were lower than in 2022–2023, in line "
    "with the fall in short-horizon connectedness reported by Kang and Lee (2026) for data to October "
    "2025; as the rolling results show, part of the decline reflects the turbulent weeks of 2022 "
    "leaving the estimation window. In 2026 the rolling spillover index reached its highest values in "
    f"the sample and the conditional correlation rose again, to an annual mean of {n(yr_rho[2026])}, "
    f"though still below its 2022 level of {n(yr_rho[2022])}. This is closer to the stronger linkage "
    "reported by Lee and Lee (2026). These comparisons describe fluctuations around the introduction "
    "of spot ETFs. They do not establish how the markets would have behaved without approval.")
para(
    "For a research team monitoring these markets, a rise in connectedness warrants examining both "
    "the within-week correlation of innovations and how well past values predict the other series. "
    "Out-of-sample tests would be needed to assess forecast performance. Portfolio outcomes and "
    "hedging costs fall outside this study.")
para(
    "Weekly aggregation reduces the importance of asynchronous observations, but some timing "
    "differences remain. Weekly realized variance built "
    "from daily returns is a noisier volatility measure than one built from intraday data (Andersen and "
    "Bollerslev, 1998). Bitcoin prices come from a single exchange. The DCC standard errors ignore "
    "first-step estimation error, and the bootstrap resamples VAR residuals independently, which "
    "ignores any remaining volatility clustering in the weekly residuals. The two-year periods are "
    "short for a VAR, which is reflected in wide intervals. The block bootstrap assumes approximate "
    "stationarity within periods and treats periods as independent. Its intervals are pointwise. "
    "Estimates for 2026 end in December and may change if the data provider revises observations.")

# ================================================================== 7 CONCLUSION
head("7. Conclusion")
para(
    "Daily returns on Bitcoin and the NASDAQ-100 were weakly correlated before 2020. They moved "
    "together more closely during 2020–2023. The highest subperiod estimate of weekly connectedness "
    "was in 2022–2023, while the highest rolling estimate occurred in 2026. Neither the daily nor "
    "the weekly tests establish a consistent lead in either direction. Future research could use "
    "intraday prices observed simultaneously and study ETF flows directly.")

# ================================================================== DECLARATIONS
head("Declarations")
para("**Data availability.** Coinbase Bitcoin (CBBTCUSD, © 2018 Coinbase) and NASDAQ-100 "
     "(NASDAQ100, © 2016 NASDAQ OMX Group, Inc.) were accessed through FRED, Federal Reserve Bank "
     "of St. Louis, on 28 December 2026. Raw prices remain with the providers. The repository "
     "contains derived statistics and checksums for the sample rows. See the source notices and "
     "terms before obtaining or reusing the series.")
para("**Code and results.** https://github.com/AderoVick/bitcoin-nasdaq-spillover", align="left")
para("**Funding.** This study received no external funding.")
para("**Competing interests.** The author declares no competing interests.")
para("**Use of generative AI.** AI assistants helped develop the analysis code, draft the text, "
     "check the calculations and revise the interpretation. This version is a preprint and has "
     "not undergone journal peer review.")

# ================================================================== REFERENCES
head("References")
for key, ref in sorted(REFS, key=lambda kv: kv[1].replace("Ö", "O")):
    p = para(ref, align="left", spacing=1.15, size=11, after=4)
    p.paragraph_format.left_indent = Cm(1.0)
    p.paragraph_format.first_line_indent = Cm(-1.0)

# ------------------------------------------------------------------ checks
body = " ".join(BODY_TEXT[:BODY_TEXT.index("References")]).replace("&", "and")
missing = []
for key, _ in REFS:
    name, year = key.rsplit(" (", 1)[0], key[-5:-1]
    alt = [f"{name} ({year}", f"{name}, {year}", f"{name} (2009, {year}"]
    if not any(a in body for a in alt):
        missing.append(key)
if missing:
    raise SystemExit(f"references never cited: {missing}")
cited = set(re.findall(r"([A-ZÖ][A-Za-zÖöü\-]+(?: et al\.| and [A-Z][A-Za-z\-]+)?)(?:,| \()\s?((?:19|20)\d\d)", body))
keys = {(k.rsplit(' (', 1)[0], k[-5:-1]) for k, _ in REFS}
extra = {c for c in cited if c not in keys and not (c[0] == "Yilmaz" or c[0].startswith("Diebold"))}
extra -= {("Diebold and Yilmaz", "2009")}
if extra:
    raise SystemExit(f"citations without a reference: {sorted(extra)}")

doc.save(OUT)
words = len(" ".join(BODY_TEXT).split())
print(f"wrote {OUT} ({words:,} words incl. tables and references; {TABN[0]} tables, {FIGN[0]} figures)")
