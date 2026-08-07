"""Shared visual system for the presentation dashboard.

This module contains presentation-only helpers. Analytical calculations remain in
the pipeline and database contracts.
"""

from __future__ import annotations

from html import escape

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

INK = "#17233C"
MUTED = "#697386"
MINT = "#12A97B"
CORAL = "#EC6B5E"
GOLD = "#E9A923"
PAPER = "#F5F7FB"
WHITE = "#FFFFFF"
GRID = "#E7EAF0"

CHART_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
    "responsive": True,
    "scrollZoom": False,
}


def apply_dashboard_theme() -> None:
    """Install the Plotly template and Streamlit presentation styling."""
    pio.templates["retail_signal"] = go.layout.Template(
        layout=go.Layout(
            font={"family": "Instrument Sans, Inter, sans-serif", "color": INK},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=[MINT, INK, CORAL, GOLD, "#6C72CB", "#62A8AC"],
            margin={"l": 16, "r": 16, "t": 28, "b": 16},
            hoverlabel={"bgcolor": INK, "font_color": WHITE, "bordercolor": INK},
            xaxis={
                "gridcolor": GRID,
                "linecolor": GRID,
                "zerolinecolor": GRID,
                "title_font": {"size": 12, "color": MUTED},
                "tickfont": {"size": 11, "color": MUTED},
            },
            yaxis={
                "gridcolor": GRID,
                "linecolor": GRID,
                "zerolinecolor": GRID,
                "title_font": {"size": 12, "color": MUTED},
                "tickfont": {"size": 11, "color": MUTED},
            },
            legend={
                "orientation": "h",
                "yanchor": "top",
                "y": -0.18,
                "xanchor": "left",
                "x": 0,
                "font": {"size": 11, "color": MUTED},
            },
        )
    )
    pio.templates.default = "retail_signal"

    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=Instrument+Sans:wght@400;500;600;700&display=swap');

        :root {
          --ink: #17233C; --muted: #697386; --mint: #12A97B;
          --coral: #EC6B5E; --gold: #E9A923; --paper: #F5F7FB;
          --line: #E7EAF0; --white: #FFFFFF;
        }
        html, body, [class*="css"], [data-testid="stAppViewContainer"] {
          font-family: "Instrument Sans", Inter, sans-serif;
          color: var(--ink);
        }
        [data-testid="stAppViewContainer"] {
          background:
            radial-gradient(circle at 95% 2%, rgba(18,169,123,.09), transparent 24rem),
            var(--paper);
        }
        [data-testid="stMainBlockContainer"] {
          max-width: 1480px;
          padding-top: 2rem;
          padding-bottom: 4rem;
        }
        [data-testid="stSidebar"] {
          background: var(--ink);
          border-right: 0;
        }
        [data-testid="stSidebar"] * { color: #E9EDF5; }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stSidebar"] label { color: #B9C2D0; }
        [data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.12); }
        [data-testid="stSidebarNav"] { display: none; }
        [data-testid="stSidebarNav"] a {
          border-radius: 10px; margin: 3px 8px; padding-block: 9px;
        }
        [data-testid="stSidebarNav"] a:hover { background: rgba(255,255,255,.08); }
        [data-testid="stSidebarNav"] a[aria-current="page"] {
          background: var(--mint);
        }
        h1, h2, h3 { color: var(--ink); letter-spacing: -.035em; }
        h1 { font-size: clamp(2rem, 4vw, 3.8rem); line-height: .98; }
        h2 { font-size: 1.45rem; }
        h3 { font-size: 1rem; letter-spacing: -.01em; }
        [data-testid="stPlotlyChart"], [data-testid="stDataFrame"],
        [data-testid="stMetric"], div[data-testid="stVerticalBlockBorderWrapper"] {
          background: rgba(255,255,255,.92);
          border: 1px solid var(--line);
          border-radius: 16px;
          box-shadow: 0 12px 30px rgba(23,35,60,.045);
        }
        [data-testid="stPlotlyChart"] { padding: 0; overflow: hidden; box-sizing: border-box; }
        [data-testid="stMetric"] { padding: 1rem 1.1rem; }
        [data-testid="stMetricLabel"] { color: var(--muted); }
        [data-testid="stMetricValue"] { color: var(--ink); letter-spacing: -.04em; }
        .stTabs [data-baseweb="tab-list"] { gap: .5rem; border-bottom: 1px solid var(--line); }
        .stTabs [data-baseweb="tab"] { border-radius: 9px 9px 0 0; padding-inline: 1rem; }
        .stTabs [aria-selected="true"] { color: var(--mint); }
        .stButton button, .stDownloadButton button { border-radius: 10px; font-weight: 600; }
        div[data-baseweb="select"] > div, .stMultiSelect [data-baseweb="select"] > div {
          border-color: rgba(255,255,255,.2); border-radius: 10px;
        }
        .signal-hero {
          position: relative; overflow: hidden; min-height: 220px;
          display: flex; flex-direction: column; justify-content: flex-end;
          padding: clamp(1.6rem, 4vw, 3.4rem); border-radius: 22px;
          background: var(--ink); color: white; margin-bottom: 1.4rem;
          box-shadow: 0 22px 50px rgba(23,35,60,.16);
        }
        .signal-hero:after {
          content: ""; position: absolute; right: -8%; top: -45%; width: 52%; aspect-ratio: 1;
          border: 54px solid rgba(18,169,123,.72); border-radius: 50%;
        }
        .signal-kicker, .section-kicker, .metric-label, .status-chip {
          font-family: "IBM Plex Mono", monospace; text-transform: uppercase;
          letter-spacing: .09em; font-size: .68rem; font-weight: 600;
        }
        .signal-kicker { color: #79E0C0; margin-bottom: .8rem; }
        .signal-title { position: relative; z-index: 1; max-width: 800px; color: white;
          font-size: clamp(2.4rem, 5vw, 4.8rem); line-height: .92; letter-spacing: -.06em;
          font-weight: 650; margin: 0; }
        .signal-subtitle { position: relative; z-index: 1; max-width: 720px; color: #C7D0DE;
          font-size: 1rem; line-height: 1.55; margin: 1.1rem 0 0; }
        .section-head { display:flex; align-items:end; justify-content:space-between;
          border-bottom: 1px solid var(--line); padding: .8rem 0 .7rem; margin: 1.2rem 0 .9rem; }
        .section-title { font-size: 1.35rem; font-weight: 650; letter-spacing: -.035em; }
        .section-kicker { color: var(--mint); margin-bottom: .25rem; }
        .section-note { color: var(--muted); font-size: .78rem; max-width: 460px; text-align:right; }
        .metric-grid { display:grid; grid-template-columns:repeat(5, minmax(0,1fr)); gap:.75rem; margin-bottom:1rem; }
        .signal-metric { min-width:0; background:rgba(255,255,255,.92); border:1px solid var(--line);
          border-radius:15px; padding:1rem 1.05rem; min-height:110px; }
        .metric-grid-2 { grid-template-columns:repeat(2, minmax(0,1fr)); }
        .metric-grid-2 .metric-value { font-size:clamp(1.2rem, 1.7vw, 1.6rem); }
        .metric-label { color:var(--muted); }
        .metric-value { font-size:clamp(1.4rem,2.5vw,2.2rem); font-weight:650;
          letter-spacing:-.05em; margin:.55rem 0 .2rem; }
        .metric-note { color:var(--muted); font-size:.75rem; }
        .metric-positive { color:var(--mint); } .metric-risk { color:var(--coral); }
        .status-chip { display:inline-block; padding:.35rem .55rem; border-radius:999px;
          background:#E8F7F2; color:#087C5A; }
        .decision-card { background:#E8F7F2; border:1px solid #C5EBDD; border-radius:16px;
          padding:1.1rem 1.2rem; margin:.5rem 0 1rem; }
        .decision-card strong { color:#087C5A; }
        @media (max-width: 900px) { .metric-grid { grid-template-columns:repeat(2,1fr); }
          .signal-hero:after { opacity:.35; } .section-note { display:none; } }
        @media (max-width: 520px) { .metric-grid { grid-template-columns:1fr; }
          [data-testid="stMainBlockContainer"] { padding-inline:1rem; } }
        @media (prefers-reduced-motion: no-preference) {
          .signal-hero { animation: signal-in .55s ease-out both; }
          @keyframes signal-in { from { opacity:0; transform:translateY(10px); } }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def hero(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""<section class="signal-hero">
        <div class="signal-kicker">{escape(kicker)}</div>
        <h1 class="signal-title">{escape(title)}</h1>
        <p class="signal-subtitle">{escape(subtitle)}</p>
        </section>""",
        unsafe_allow_html=True,
    )


def sidebar_navigation() -> None:
    """Render stable, presentation-friendly labels for Streamlit pages."""
    with st.sidebar:
        st.markdown("## RETAIL / SIGNAL")
        st.caption("Promotion intelligence • interview build")
        st.page_link("app.py", label="Executive overview")
        st.page_link("pages/01_top_products.py", label="Product leaders")
        st.page_link("pages/02_best_campaigns.py", label="Coupon campaigns")
        st.page_link("pages/03_media_episodes.py", label="Media episodes")
        st.page_link("pages/04_store_performance.py", label="Store performance")
        st.page_link("pages/05_category_hierarchy.py", label="Category map")
        st.page_link("pages/06_customer_demographics.py", label="Customer segments")
        st.divider()


def section_header(kicker: str, title: str, note: str = "") -> None:
    st.markdown(
        f"""<div class="section-head"><div><div class="section-kicker">{escape(kicker)}</div>
        <div class="section-title">{escape(title)}</div></div>
        <div class="section-note">{escape(note)}</div></div>""",
        unsafe_allow_html=True,
    )


def metric_grid(metrics: list[tuple[str, str, str, str]], *, columns: int = 5) -> None:
    """Render label/value/note/tone KPI cards."""
    cards = []
    for label, value, note, tone in metrics:
        tone_class = {"positive": "metric-positive", "risk": "metric-risk"}.get(
            tone, ""
        )
        cards.append(
            f'<div class="signal-metric"><div class="metric-label">{escape(label)}</div>'
            f'<div class="metric-value {tone_class}">{escape(value)}</div>'
            f'<div class="metric-note">{escape(note)}</div></div>'
        )
    st.markdown(
        f'<div class="metric-grid metric-grid-{columns}">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def polish_figure(
    fig: go.Figure,
    *,
    height: int = 380,
    left: int = 56,
    right: int = 24,
    top: int = 64,
    bottom: int = 68,
) -> go.Figure:
    fig.update_layout(
        template="retail_signal",
        height=height,
        margin={"l": left, "r": right, "t": top, "b": bottom},
        title={"x": 0.02, "xanchor": "left", "y": 0.97, "yanchor": "top"},
        modebar_remove=["lasso2d", "select2d"],
        hovermode="x unified",
    )
    return fig
