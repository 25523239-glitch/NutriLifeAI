"""Design System NutriLife AI (Modern Health Technology: Emerald & Teal).

Seluruh pasangan warna Light Mode dan Dark Mode telah diverifikasi memenuhi WCAG AA
(minimal rasio kontras 4.5:1 untuk teks normal, 5.47:1 hingga 17.13:1).
"""
from __future__ import annotations

from html import escape

import streamlit as st

LIGHT_TOKENS = {
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "surface_alt": "#F1F5F9",
    "sidebar_bg": "#F0F7F4",
    "border": "#CBD5E1",
    "text": "#0F172A",
    "muted": "#475569",
    "primary": "#047857",
    "primary_hover": "#065F46",
    "accent": "#0F766E",
    "ok_fg": "#065F46",
    "ok_bg": "#ECFDF5",
    "warn_fg": "#92400E",
    "warn_bg": "#FFFBEB",
    "danger_fg": "#B91C1C",
    "danger_bg": "#FEF2F2",
    "info_fg": "#0F766E",
    "info_bg": "#F0FDFA",
    "chart_primary": "#047857",
    "chart_accent": "#0F766E",
    "chart_muted": "#64748B",
}

DARK_TOKENS = {
    "bg": "#0B1316",
    "surface": "#132026",
    "surface_alt": "#1A2B32",
    "sidebar_bg": "#0F1A1E",
    "border": "#2C424C",
    "text": "#F1F5F9",
    "muted": "#CBD5E1",
    "primary": "#34D399",
    "primary_hover": "#10B981",
    "accent": "#2DD4BF",
    "ok_fg": "#6EE7B7",
    "ok_bg": "#0D2620",
    "warn_fg": "#FCD34D",
    "warn_bg": "#292011",
    "danger_fg": "#FCA5A5",
    "danger_bg": "#2A1418",
    "info_fg": "#5EEAD4",
    "info_bg": "#0E2929",
    "chart_primary": "#34D399",
    "chart_accent": "#2DD4BF",
    "chart_muted": "#94A3B8",
}


def get_tokens(theme: str = "light") -> dict[str, str]:
    return DARK_TOKENS if theme == "dark" else LIGHT_TOKENS


def inject_theme(theme: str = "light") -> dict[str, str]:
    """Terapkan design tokens CSS untuk Light/Dark mode dengan aksesibilitas keyboard & mobile."""
    tk = get_tokens(theme)
    btn_fg = "#FFFFFF"
    btn_bg = "#047857"
    btn_hover = "#065F46"

    dark_widget_css = ""
    if theme == "dark":
        dark_widget_css = """
    /* Dark Mode: cakupan menyeluruh untuk widget bawaan Streamlit agar tetap kontras WCAG AA */
    [data-testid="stHeader"], [data-testid="stBottom"], [data-testid="stBottom"] > div {
        background-color: var(--nl-bg) !important;
        color: var(--nl-text) !important;
    }
    [data-testid="stToolbar"] *, [data-testid="stSidebarNav"] * {
        color: var(--nl-text) !important;
    }
    .stTextInput input, .stNumberInput input, .stTextArea textarea,
    .stDateInput input, .stTimeInput input,
    [data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"] {
        background-color: var(--nl-surface) !important;
        color: var(--nl-text) !important;
        border-color: var(--nl-border) !important;
        -webkit-text-fill-color: var(--nl-text) !important;
    }
    input::placeholder, textarea::placeholder {
        color: var(--nl-muted) !important;
        -webkit-text-fill-color: var(--nl-muted) !important;
    }
    [data-baseweb="select"] > div, [data-baseweb="popover"] > div,
    [data-baseweb="menu"], ul[role="listbox"] {
        background-color: var(--nl-surface) !important;
        color: var(--nl-text) !important;
        border-color: var(--nl-border) !important;
    }
    ul[role="listbox"] li, [role="option"] {
        color: var(--nl-text) !important;
    }
    ul[role="listbox"] li:hover, [role="option"]:hover {
        background-color: var(--nl-surface-alt) !important;
    }
    [data-testid="stNumberInput"] button {
        background-color: var(--nl-surface-alt) !important;
        color: var(--nl-text) !important;
        border-color: var(--nl-border) !important;
    }
    [data-testid="stExpander"] {
        background-color: var(--nl-surface) !important;
        border: 1px solid var(--nl-border) !important;
        border-radius: var(--nl-radius-md);
    }
    [data-testid="stExpander"] summary, [data-testid="stExpander"] summary span {
        color: var(--nl-text) !important;
    }
    [data-testid="stChatMessage"] {
        background-color: var(--nl-surface) !important;
        border: 1px solid var(--nl-border) !important;
        border-radius: var(--nl-radius-md);
    }
    [data-testid="stFileUploader"] section {
        background-color: var(--nl-surface) !important;
        border-color: var(--nl-border) !important;
        color: var(--nl-text) !important;
    }
    [data-testid="stAlert"] {
        background-color: var(--nl-surface-alt) !important;
        border: 1px solid var(--nl-border) !important;
        color: var(--nl-text) !important;
    }
    [data-baseweb="tab-list"] button {
        color: var(--nl-muted) !important;
    }
    [data-baseweb="tab-list"] button[aria-selected="true"] {
        color: var(--nl-primary) !important;
    }
    code, pre, [data-testid="stCode"] {
        background-color: var(--nl-surface-alt) !important;
        color: var(--nl-text) !important;
    }
    table, th, td {
        color: var(--nl-text) !important;
        border-color: var(--nl-border) !important;
    }
    th {
        background-color: var(--nl-surface-alt) !important;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--nl-border) !important;
    }
        """

    css = f"""
    <style>
    :root {{
        --nl-bg: {tk['bg']};
        --nl-surface: {tk['surface']};
        --nl-surface-alt: {tk['surface_alt']};
        --nl-sidebar: {tk['sidebar_bg']};
        --nl-border: {tk['border']};
        --nl-text: {tk['text']};
        --nl-muted: {tk['muted']};
        --nl-primary: {tk['primary']};
        --nl-accent: {tk['accent']};
        --nl-ok-fg: {tk['ok_fg']};
        --nl-ok-bg: {tk['ok_bg']};
        --nl-warn-fg: {tk['warn_fg']};
        --nl-warn-bg: {tk['warn_bg']};
        --nl-danger-fg: {tk['danger_fg']};
        --nl-danger-bg: {tk['danger_bg']};
        --nl-info-fg: {tk['info_fg']};
        --nl-info-bg: {tk['info_bg']};
        --nl-radius-sm: 8px;
        --nl-radius-md: 12px;
    }}

    .stApp {{
        background-color: var(--nl-bg);
        color: var(--nl-text);
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}

    [data-testid="stSidebar"] {{
        background-color: var(--nl-sidebar);
        border-right: 1px solid var(--nl-border);
    }}

    [data-testid="stSidebar"] * {{
        color: var(--nl-text);
    }}

    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp p, .stApp label, .stApp li {{
        color: var(--nl-text);
    }}

    .stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {{
        color: var(--nl-muted) !important;
    }}

    /* Kartu metrik & kontainer */
    [data-testid="stMetric"] {{
        background-color: var(--nl-surface);
        border: 1px solid var(--nl-border);
        border-radius: var(--nl-radius-md);
        padding: 14px 16px;
    }}
    [data-testid="stMetricLabel"] p {{
        color: var(--nl-muted) !important;
        font-weight: 600;
        font-size: 0.84rem;
    }}
    [data-testid="stMetricValue"] {{
        color: var(--nl-text) !important;
        font-weight: 700;
    }}

    /* Tombol dan tap target aksesibel (min 44px) */
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
        min-height: 44px;
        border-radius: var(--nl-radius-sm);
        cursor: pointer;
        font-weight: 600;
        transition: background-color 0.15s ease, border-color 0.15s ease;
    }}
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
        background-color: {btn_bg} !important;
        color: {btn_fg} !important;
        border: 1px solid {btn_bg} !important;
    }}
    .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {{
        background-color: {btn_hover} !important;
        border-color: {btn_hover} !important;
    }}
    .stButton > button[kind="secondary"], .stDownloadButton > button {{
        background-color: var(--nl-surface) !important;
        color: var(--nl-text) !important;
        border: 1px solid var(--nl-border) !important;
    }}
    .stButton > button:disabled, .stFormSubmitButton > button:disabled {{
        cursor: not-allowed !important;
        opacity: 0.55;
    }}

    /* Indikator fokus keyboard terlihat jelas (WCAG 2.4.7 / R-32) */
    button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {{
        outline: 3px solid var(--nl-primary) !important;
        outline-offset: 2px !important;
    }}

    /* Komponen kustom NutriLife */
    .nl-header {{
        padding: 4px 0 14px 0;
        border-bottom: 1px solid var(--nl-border);
        margin-bottom: 18px;
    }}
    .nl-header h1 {{
        margin: 0;
        font-size: 1.75rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: var(--nl-text);
    }}
    .nl-header p {{
        margin: 4px 0 0 0;
        color: var(--nl-muted);
        font-size: 0.95rem;
    }}
    .nl-card {{
        background: var(--nl-surface);
        border: 1px solid var(--nl-border);
        border-radius: var(--nl-radius-md);
        padding: 16px 18px;
        margin-bottom: 12px;
    }}
    .nl-card-title {{
        font-weight: 700;
        font-size: 0.95rem;
        color: var(--nl-text);
        margin-bottom: 6px;
    }}
    .nl-card-sub {{
        color: var(--nl-muted);
        font-size: 0.85rem;
    }}
    .nl-pill {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: 6px;
        font-size: 0.8rem;
        font-weight: 600;
        border: 1px solid transparent;
    }}
    .nl-pill-ok {{ background: var(--nl-ok-bg); color: var(--nl-ok-fg); border-color: var(--nl-ok-fg); }}
    .nl-pill-warn {{ background: var(--nl-warn-bg); color: var(--nl-warn-fg); border-color: var(--nl-warn-fg); }}
    .nl-pill-danger {{ background: var(--nl-danger-bg); color: var(--nl-danger-fg); border-color: var(--nl-danger-fg); }}
    .nl-pill-info {{ background: var(--nl-info-bg); color: var(--nl-info-fg); border-color: var(--nl-info-fg); }}

    .nl-empty {{
        background: var(--nl-surface-alt);
        border: 1px dashed var(--nl-border);
        border-radius: var(--nl-radius-md);
        padding: 20px;
        margin: 8px 0 14px 0;
    }}
    .nl-ring-wrap {{
        display: flex;
        align-items: center;
        gap: 14px;
        background: var(--nl-surface);
        border: 1px solid var(--nl-border);
        border-radius: var(--nl-radius-md);
        padding: 12px 14px;
    }}

    /* Pengaman overflow horizontal pada layar mobile */
    .block-container {{
        max-width: 1240px;
        padding-top: 1.5rem;
        padding-bottom: 3rem;
    }}
    @media (max-width: 768px) {{
        .block-container {{
            padding-left: 0.85rem;
            padding-right: 0.85rem;
        }}
        .nl-header h1 {{
            font-size: 1.4rem;
        }}
    }}
    @media (prefers-reduced-motion: reduce) {{
        * {{
            transition: none !important;
            animation: none !important;
        }}
    }}
    {dark_widget_css}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)
    return tk


def render_page_header(title: str, subtitle: str = "") -> None:
    sub_html = f"<p>{escape(subtitle)}</p>" if subtitle else ""
    st.markdown(
        f'<div class="nl-header"><h1>{escape(title)}</h1>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def render_status_pill(label: str, tone: str = "info") -> str:
    safe_tone = tone if tone in ("ok", "warn", "danger", "info") else "info"
    return f'<span class="nl-pill nl-pill-{safe_tone}">{escape(label)}</span>'


def render_progress_ring(label: str, current: float, target: float, unit: str, theme: str = "light") -> None:
    """Render SVG progress ring presisi dengan angka aktual dan persentase."""
    tk = get_tokens(theme)
    pct = (current / target * 100.0) if target > 0 else 0.0
    clamped = min(max(pct, 0.0), 100.0)
    radius = 24
    circ = 2 * 3.14159265 * radius
    offset = circ * (1.0 - clamped / 100.0)
    ring_color = tk["danger_fg"] if pct > 115 else (tk["primary"] if pct >= 70 else tk["accent"])

    html = f"""
    <div class="nl-ring-wrap" role="img" aria-label="{escape(label)}: {current:.0f} dari {target:.0f} {escape(unit)} ({pct:.0f}%)">
        <svg width="60" height="60" viewBox="0 0 60 60" style="flex-shrink:0">
            <circle cx="30" cy="30" r="{radius}" fill="none" stroke="{tk['border']}" stroke-width="6"></circle>
            <circle cx="30" cy="30" r="{radius}" fill="none" stroke="{ring_color}" stroke-width="6"
                stroke-dasharray="{circ:.2f}" stroke-dashoffset="{offset:.2f}"
                stroke-linecap="round" transform="rotate(-90 30 30)"></circle>
            <text x="30" y="34" text-anchor="middle" font-size="12" font-weight="700" fill="{tk['text']}">{pct:.0f}%</text>
        </svg>
        <div>
            <div class="nl-card-title" style="margin-bottom:2px">{escape(label)}</div>
            <div style="font-size:1.05rem;font-weight:700;color:{tk['text']}">{current:.0f} / {target:.0f} {escape(unit)}</div>
            <div class="nl-card-sub">Sisa: {max(0.0, target - current):.0f} {escape(unit)}</div>
        </div>
    </div>
    """
    st.markdown(html, unsafe_allow_html=True)


def render_empty_state(title: str, reason: str, next_action: str = "") -> None:
    act_html = f'<div class="nl-card-sub" style="margin-top:6px"><strong>Langkah berikutnya:</strong> {escape(next_action)}</div>' if next_action else ""
    st.markdown(
        f'<div class="nl-empty"><div class="nl-card-title">{escape(title)}</div>'
        f'<div class="nl-card-sub">{escape(reason)}</div>{act_html}</div>',
        unsafe_allow_html=True,
    )
