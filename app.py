"""CSV Auto-Analyzer - Streamlit UI"""

import json
import os
import tempfile
from collections import defaultdict
from functools import partial

import pandas as pd
import plotly.io as pio
import streamlit as st
from analyzer import (
    extract_metadata,
    generate_code_stream,
    execute_code,
    package_zip,
    load_manifest,
    fix_code_stream,
    CodeExecutionError,
)

st.set_page_config(
    page_title="CSV Auto-Analyzer",
    page_icon="📊",
    layout="wide",
)

# ---------------------------------------------------------------------------
# i18n
# ---------------------------------------------------------------------------
LANGS = {
    "English": {
        "title": "CSV Auto-Analyzer",
        "desc": "Upload a CSV to automatically generate an interactive analysis dashboard powered by Claude Code CLI.",
        "csv_label": "CSV File",
        "lang_label": "Language",
        "btn_start": "🚀 Start Analysis",
        "zip_label": "📦 Download ZIP",
        "no_file": "Please upload a CSV file.",
        "step_read": "Reading CSV...",
        "step_generate": "Generating analysis code with Claude Code CLI...",
        "step_execute": "Executing analysis code...",
        "step_zip": "Creating ZIP...",
        "step_fix": "Auto-fixing code...",
        "done": "Done!",
        "home": "Home",
        "charts": "Charts",
    },
    "Japanese": {
        "title": "CSV自動分析ツール",
        "desc": "CSVをアップロードするだけで、Claude Code CLIがデータ構造を理解し、最適なダッシュボードを自動生成します。",
        "csv_label": "CSVファイル",
        "lang_label": "言語",
        "btn_start": "🚀 分析開始",
        "zip_label": "📦 ZIPダウンロード",
        "no_file": "CSVファイルをアップロードしてください。",
        "step_read": "CSVを読み込み中...",
        "step_generate": "Claude Code CLIで分析コードを生成中...",
        "step_execute": "分析コードを実行中...",
        "step_zip": "ZIPファイルを作成中...",
        "step_fix": "コードを自動修正中...",
        "done": "完了！",
        "home": "ホーム",
        "charts": "チャート",
    },
}


def get_lang():
    return LANGS.get(st.session_state.get("lang", "English"), LANGS["English"])


# ---------------------------------------------------------------------------
# Chart renderer
# ---------------------------------------------------------------------------

def render_chart_spec(spec: dict):
    """Render a chart specification using the appropriate Streamlit API."""
    chart_type = spec.get("type", "plotly")

    if chart_type == "metric":
        _render_metrics(spec)
    elif chart_type == "dataframe":
        _render_dataframe(spec)
    elif chart_type == "plotly":
        _render_plotly(spec)
    elif chart_type in ("bar_chart", "line_chart", "area_chart", "scatter_chart"):
        _render_native(spec)
    else:
        st.warning(f"Unknown chart type: {chart_type}")


def _render_metrics(spec: dict):
    """Render metric cards."""
    metrics = spec.get("metrics", [])
    if not metrics:
        return
    cols = st.columns(min(len(metrics), 4))
    for i, m in enumerate(metrics):
        with cols[i % len(cols)]:
            st.metric(
                label=m.get("label", ""),
                value=m.get("value", ""),
                delta=m.get("delta"),
            )


def _render_dataframe(spec: dict):
    """Render a data table."""
    data = spec.get("data")
    if data:
        df = pd.DataFrame(data)
        st.dataframe(df, use_container_width=True)


def _render_plotly(spec: dict):
    """Render a Plotly chart from JSON."""
    plotly_json = spec.get("plotly_json")
    if not plotly_json:
        return
    if isinstance(plotly_json, str):
        fig = pio.from_json(plotly_json)
    else:
        fig = pio.from_json(json.dumps(plotly_json))
    st.plotly_chart(fig, use_container_width=True)


def _render_native(spec: dict):
    """Render a Streamlit native chart."""
    data = spec.get("data")
    if not data:
        return
    df = pd.DataFrame(data)
    params = spec.get("params", {})

    chart_type = spec["type"]
    kwargs = {}

    if params.get("x"):
        kwargs["x"] = params["x"]
    if params.get("y"):
        kwargs["y"] = params["y"]
    if params.get("color"):
        kwargs["color"] = params["color"]

    if chart_type == "bar_chart":
        if params.get("horizontal"):
            kwargs["horizontal"] = True
        if params.get("stack"):
            kwargs["stack"] = params["stack"]
        st.bar_chart(df, **kwargs)
    elif chart_type == "line_chart":
        st.line_chart(df, **kwargs)
    elif chart_type == "area_chart":
        st.area_chart(df, **kwargs)
    elif chart_type == "scatter_chart":
        if params.get("size"):
            kwargs["size"] = params["size"]
        st.scatter_chart(df, **kwargs)


# ---------------------------------------------------------------------------
# Chart page (renders a single chart spec from file)
# ---------------------------------------------------------------------------

def render_chart_page(chart_info: dict, workdir: str):
    """Load and render a chart spec file."""
    output_dir = os.path.join(workdir, "output")
    filepath = os.path.join(output_dir, chart_info["file"])

    if not os.path.exists(filepath):
        st.error(f"File not found: {chart_info['file']}")
        return

    st.header(chart_info.get("title", chart_info["file"]))
    if chart_info.get("description"):
        st.caption(chart_info["description"])

    with open(filepath, "r", encoding="utf-8") as f:
        spec = json.load(f)

    render_chart_spec(spec)


# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------

def page_home():
    L = get_lang()

    with st.sidebar:
        csv_file = st.file_uploader(L["csv_label"], type=["csv"])
        st.selectbox(L["lang_label"], list(LANGS.keys()), key="lang")
        start = st.button(L["btn_start"], type="primary", use_container_width=True)

        if "zip_path" in st.session_state and st.session_state.zip_path:
            st.divider()
            with open(st.session_state.zip_path, "rb") as f:
                st.download_button(
                    L["zip_label"],
                    f.read(),
                    file_name="analysis.zip",
                    mime="application/zip",
                    use_container_width=True,
                )

    st.title(L["title"])
    st.markdown(L["desc"])

    if not start:
        return

    if csv_file is None:
        st.warning(L["no_file"])
        return

    lang = st.session_state.get("lang", "English")

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv")
    tmp.write(csv_file.getvalue())
    tmp.close()
    csv_path = tmp.name

    try:
        _run_analysis(csv_path, lang, L)
        st.rerun()
    except Exception as e:
        st.error(f"❌ {e}")
    finally:
        os.unlink(csv_path)


def _run_analysis(csv_path: str, lang: str, L: dict):
    """Run the full analysis pipeline."""

    with st.status(L["step_read"], expanded=True) as status:
        st.write(f"📊 {L['step_read']}")
        metadata_json = extract_metadata(csv_path)
        meta = json.loads(metadata_json)

        c1, c2 = st.columns(2)
        c1.metric("Rows", f"{meta['rows']:,}")
        c2.metric("Columns", meta["columns"])

        status.update(label=L["step_generate"])
        st.write(f"🤖 {L['step_generate']}")
        progress = st.empty()
        code = None
        for stat, result_code in generate_code_stream(metadata_json, lang=lang):
            progress.text(stat)
            if result_code is not None:
                code = result_code
        progress.empty()

        if code is None:
            raise RuntimeError("No code was generated.")

        st.write(f"   → {code.count(chr(10)) + 1} lines of code generated")

        max_retries = 2
        for attempt in range(max_retries + 1):
            status.update(label=L["step_execute"])
            st.write(f"⚙️ {L['step_execute']}")

            try:
                workdir = execute_code(code, csv_path)
                break
            except CodeExecutionError as exc:
                if attempt >= max_retries:
                    raise RuntimeError(
                        f"Code execution failed after {max_retries + 1} attempts:\n{exc.stderr}"
                    )

                st.warning(f"Attempt {attempt + 1}/{max_retries + 1} failed. {L['step_fix']}")
                fix_progress = st.empty()
                fixed_code = None
                for stat, result_code in fix_code_stream(exc.code, exc.stderr, lang=lang):
                    fix_progress.text(stat)
                    if result_code is not None:
                        fixed_code = result_code
                fix_progress.empty()

                if fixed_code is None:
                    raise RuntimeError("Auto-fix failed: no code returned.")
                code = fixed_code

        manifest = load_manifest(workdir)
        st.write(f"   → {len(manifest)} charts generated")

        status.update(label=L["step_zip"])
        zip_path = package_zip(workdir)
        zip_size_mb = os.path.getsize(zip_path) / (1024 * 1024)
        st.write(f"📦 analysis.zip ({zip_size_mb:.1f}MB)")

        st.session_state.workdir = workdir
        st.session_state.manifest = manifest
        st.session_state.zip_path = zip_path

        status.update(label=f"✅ {L['done']}", state="complete", expanded=False)


# ---------------------------------------------------------------------------
# Build navigation dynamically
# ---------------------------------------------------------------------------

def build_pages():
    """Build page list based on current session state."""
    L = get_lang()

    home = st.Page(page_home, title=L["home"], icon="🏠", default=True)

    manifest = st.session_state.get("manifest")
    workdir = st.session_state.get("workdir")

    if not manifest or not workdir:
        return [home]

    sections = defaultdict(list)
    for chart in manifest:
        section = chart.get("section", L["charts"]) or L["charts"]
        page = st.Page(
            partial(render_chart_page, chart, workdir),
            title=chart.get("title", chart["file"]),
            url_path=chart["file"].replace(".json", ""),
        )
        sections[section].append(page)

    nav = {"": [home]}
    for section, pages in sections.items():
        nav[section] = pages

    return nav


pages = build_pages()
pg = st.navigation(pages, position="sidebar")
pg.run()
