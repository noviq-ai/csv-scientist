"""CSV Auto-Analyzer - Gradio UI with FastAPI custom routes"""

import json
import os

import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from analyzer import extract_metadata, generate_code_stream, execute_code, package_zip, fix_code_stream, CodeExecutionError

# State
_last_workdir = None
_last_html_files = []

# ---------------------------------------------------------------------------
# i18n
# ---------------------------------------------------------------------------
LANGS = {
    "English": {
        "title": "# CSV Auto-Analyzer",
        "desc": "Upload a CSV to automatically generate an interactive analysis dashboard.\nClaude Code CLI understands your data structure and creates optimized Plotly visualizations.",
        "csv_label": "CSV File",
        "lang_label": "Language",
        "btn_start": "Start Analysis",
        "btn_cancel": "Cancel",
        "log_label": "Progress",
        "log_placeholder": "Upload a CSV and click 'Start Analysis'...",
        "zip_label": "Download ZIP (for sharing)",
        "btn_dashboard": "Open Dashboard",
        "no_file": "Please upload a CSV file.",
    },
    "Japanese": {
        "title": "# CSV自動分析ツール",
        "desc": "CSVをアップロードするだけで、データに最適化されたインタラクティブ分析ダッシュボードを自動生成します。\nClaude Code CLIがデータの構造と意味を理解し、Plotlyグラフ群をHTMLで出力します。",
        "csv_label": "CSVファイル",
        "lang_label": "言語",
        "btn_start": "分析開始",
        "btn_cancel": "キャンセル",
        "log_label": "進捗ログ",
        "log_placeholder": "CSVをアップロードして「分析開始」を押してください...",
        "zip_label": "分析結果（ZIP）- 共有用",
        "btn_dashboard": "ダッシュボードを開く",
        "no_file": "CSVファイルをアップロードしてください。",
    },
}


# ---------------------------------------------------------------------------
# Analysis pipeline (same pattern as working test_app.py)
# ---------------------------------------------------------------------------

def analyze(csv_file, lang):
    global _last_workdir, _last_html_files
    _last_workdir = None
    _last_html_files = []
    L = LANGS.get(lang, LANGS["English"])

    if csv_file is None:
        yield L["no_file"], None, gr.update(visible=False)
        return

    log = ""

    try:
        # Step 1: Read CSV
        log += "📊 Reading CSV...\n" if lang == "English" else "📊 CSVを読み込み中...\n"
        yield log, None, gr.update(visible=False)

        metadata_json = extract_metadata(csv_file)
        meta = json.loads(metadata_json)
        rows, cols = meta["rows"], meta["columns"]
        if lang == "English":
            log += f"   → Detected {rows} rows × {cols} columns\n"
        else:
            log += f"   → {rows}行 × {cols}列 のデータを検出\n"
        yield log, None, gr.update(visible=False)

        # Step 2: Claude CLI streaming
        if lang == "English":
            log += "\n🤖 Generating analysis code with Claude Code CLI...\n"
        else:
            log += "\n🤖 Claude Code CLIで分析コードを生成中...\n"
        yield log, None, gr.update(visible=False)

        code = None
        for status, result_code in generate_code_stream(metadata_json, lang=lang):
            yield log + status + "\n", None, gr.update(visible=False)
            if result_code is not None:
                code = result_code

        if code is None:
            raise RuntimeError("No code was generated.")

        code_lines = code.count("\n") + 1
        if lang == "English":
            log += f"   → Generated {code_lines} lines of code\n"
        else:
            log += f"   → {code_lines}行のコードが生成されました\n"
        yield log, None, gr.update(visible=False)

        # Step 3: Execute (with auto-retry on failure)
        max_retries = 2
        for attempt in range(max_retries + 1):
            if lang == "English":
                log += "\n⚙️ Executing analysis code...\n"
            else:
                log += "\n⚙️ 分析コードを実行中...\n"
            yield log, None, gr.update(visible=False)

            try:
                workdir = execute_code(code, csv_file)
                break  # success
            except CodeExecutionError as exc:
                if attempt >= max_retries:
                    raise RuntimeError(f"Code execution failed after {max_retries + 1} attempts:\n{exc.stderr}")

                if lang == "English":
                    log += f"\n⚠️ Execution error (attempt {attempt + 1}/{max_retries + 1}). Auto-fixing...\n"
                else:
                    log += f"\n⚠️ 実行エラー（{attempt + 1}/{max_retries + 1}回目）。自動修正中...\n"
                yield log, None, gr.update(visible=False)

                fixed_code = None
                for status, result_code in fix_code_stream(exc.code, exc.stderr, lang=lang):
                    yield log + status + "\n", None, gr.update(visible=False)
                    if result_code is not None:
                        fixed_code = result_code

                if fixed_code is None:
                    raise RuntimeError("Auto-fix failed: no code returned.")

                code = fixed_code
                code_lines = code.count("\n") + 1
                if lang == "English":
                    log += f"   → Fixed code: {code_lines} lines\n"
                else:
                    log += f"   → 修正コード: {code_lines}行\n"
                yield log, None, gr.update(visible=False)

        html_files = sorted(f for f in os.listdir(workdir) if f.endswith(".html"))
        if lang == "English":
            log += f"   → Generated {len(html_files)} HTML files\n"
        else:
            log += f"   → {len(html_files)}個のHTMLファイルが生成されました\n"
        yield log, None, gr.update(visible=False)

        # Step 4: ZIP
        if lang == "English":
            log += "\n📦 Creating ZIP...\n"
        else:
            log += "\n📦 ZIPファイルを作成中...\n"
        yield log, None, gr.update(visible=False)

        zip_path = package_zip(workdir)
        zip_size_mb = os.path.getsize(zip_path) / (1024 * 1024)
        log += f"   → analysis.zip ({zip_size_mb:.1f}MB)\n"

        _last_workdir = workdir
        _last_html_files = html_files

        if lang == "English":
            log += "\n✅ Done! Open the dashboard or download the ZIP.\n"
        else:
            log += "\n✅ 完了！ダッシュボードを開くか、ZIPをダウンロードしてください。\n"
        log += "\n📊 http://127.0.0.1:7860/dashboard/"

        yield log, zip_path, gr.update(visible=True)

    except Exception as e:
        log += f"\n❌ Error: {e}"
        yield log, None, gr.update(visible=False)


# ---------------------------------------------------------------------------
# FastAPI app + dashboard routes
# ---------------------------------------------------------------------------

fastapi_app = FastAPI()


@fastapi_app.get("/dashboard/")
@fastapi_app.get("/dashboard/{filename}")
async def serve_dashboard(filename: str = None):
    if not _last_workdir or not _last_html_files:
        return HTMLResponse(
            "<h2>Analysis not yet complete.</h2><p><a href='/'>Upload a CSV to start.</a></p>",
            status_code=404,
        )

    if not filename:
        filename = "00_dashboard.html" if "00_dashboard.html" in _last_html_files else _last_html_files[0]

    path = os.path.join(_last_workdir, filename)
    if not os.path.exists(path):
        return HTMLResponse(f"<h2>{filename} not found.</h2>", status_code=404)

    with open(path, "r", encoding="utf-8") as f:
        html = f.read()

    for hf in _last_html_files:
        html = html.replace(f'href="{hf}"', f'href="/dashboard/{hf}"')

    return HTMLResponse(html)


# ---------------------------------------------------------------------------
# Gradio UI
# ---------------------------------------------------------------------------

with gr.Blocks(title="CSV Auto-Analyzer") as gr_app:
    md_title = gr.Markdown(LANGS["English"]["title"])
    md_desc = gr.Markdown(LANGS["English"]["desc"])

    with gr.Row():
        with gr.Column(scale=1):
            csv_input = gr.File(
                label="CSV File",
                file_types=[".csv"],
                type="filepath",
            )
            lang_input = gr.Dropdown(
                label="Language",
                choices=list(LANGS.keys()),
                value="English",
            )
            with gr.Row():
                analyze_btn = gr.Button("Start Analysis", variant="primary", size="lg")
                cancel_btn = gr.Button("Cancel", variant="stop", size="lg")

        with gr.Column(scale=2):
            log_output = gr.Textbox(
                label="Progress",
                lines=14,
                interactive=False,
                placeholder="Upload a CSV and click 'Start Analysis'...",
            )
            with gr.Row(visible=False) as result_row:
                open_link = gr.HTML(
                    '<a href="/dashboard/" target="_blank" '
                    'style="display:inline-block;padding:10px 24px;background:#2563eb;color:#fff;'
                    'border-radius:8px;text-decoration:none;font-weight:600;font-size:14px">'
                    '📊 Open Dashboard</a>'
                )
            zip_output = gr.File(label="Download ZIP (for sharing)", interactive=False)

    # Update UI language
    def update_ui_lang(lang):
        L = LANGS.get(lang, LANGS["English"])
        btn_html = (
            f'<a href="/dashboard/" target="_blank" '
            f'style="display:inline-block;padding:10px 24px;background:#2563eb;color:#fff;'
            f'border-radius:8px;text-decoration:none;font-weight:600;font-size:14px">'
            f'📊 {L["btn_dashboard"]}</a>'
        )
        return (
            gr.update(value=L["title"]),
            gr.update(value=L["desc"]),
            gr.update(label=L["csv_label"]),
            gr.update(label=L["lang_label"]),
            gr.update(value=L["btn_start"]),
            gr.update(value=L["btn_cancel"]),
            gr.update(label=L["log_label"], placeholder=L["log_placeholder"]),
            gr.update(label=L["zip_label"]),
            gr.update(value=btn_html),
        )

    lang_input.change(
        fn=update_ui_lang,
        inputs=[lang_input],
        outputs=[md_title, md_desc, csv_input, lang_input, analyze_btn, cancel_btn, log_output, zip_output, open_link],
    )

    # Start analysis
    analyze_event = analyze_btn.click(
        fn=analyze,
        inputs=[csv_input, lang_input],
        outputs=[log_output, zip_output, result_row],
        show_progress="full",
        show_progress_on=[log_output],
    )

    # Cancel
    cancel_btn.click(fn=None, cancels=[analyze_event])


# Mount Gradio onto FastAPI
app = gr.mount_gradio_app(fastapi_app, gr_app, path="/")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=7860)
