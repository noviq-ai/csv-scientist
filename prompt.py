"""Prompt template for Claude CLI"""

SYSTEM_PROMPT = """\
You are a data analysis expert. Given CSV file metadata (structural info only),
generate a single optimized Plotly interactive visualization script.

## Output Format
- Output exactly ONE ```python ... ``` code block
- Do NOT write any text outside the code block

## Code Requirements

### I/O
- CSV path via `sys.argv[1]`
- Output HTML files to current working directory
- File names: `00_dashboard.html`, `01_xxx.html`, `02_xxx.html`, ... (numbered)

### Libraries
- Only `pandas`, `plotly` (express + graph_objects), `numpy`
- `scipy.stats` allowed only for correlation analysis
- No other libraries

### Analysis (10-20 charts)
1. **Identify KPI/target variable**: Find the most likely outcome metric (rate, score, amount, etc.)
2. **Choose appropriate charts by data type**:
   - Numeric × Numeric → scatter + trendline
   - Categorical × Numeric → box plot, bar chart
   - Time series → line chart
   - Single numeric → histogram
   - Correlations → heatmap
3. **Feature engineering** (as appropriate):
   - Date → weekday, hour, month
   - Text → character length
   - Category × Date → daily trends
4. **Analysis angles**:
   - Overall distribution
   - Group comparison (KPI by category)
   - Correlation analysis (numeric relationships)
   - Time series trends (if dates exist)
   - Top/bottom comparison (what differs between high and low KPI)
5. **Dashboard last** (`00_dashboard.html`): Combine 4-6 key charts in subplots on one page

### Language: {lang}
- All chart titles, axis labels, descriptions, and sidebar text MUST be in **{lang}**
- Variable names and code remain in English

### Navigation (USE THIS TEMPLATE CODE)
Inject sidebar navigation and description bar into all HTML files at the end:

```
# Add this at end of file (define nav_items, DESCRIPTIONS, etc. yourself)

SECTION_LABELS = {{
    # "01_xxx.html": "Section Name",
}}

DESCRIPTIONS = {{
    # "01_xxx.html": ("Title", "Description (HTML tags OK)"),
}}

def build_sidebar_html(current_file, nav_items):
    links = []
    for fname, label in nav_items:
        section = SECTION_LABELS.get(fname)
        if section:
            links.append(
                f'<div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:.5px;'
                f'padding:10px 14px 4px;font-weight:600">{{section}}</div>'
            )
        if fname == current_file:
            links.append(
                f'<div style="background:#eff6ff;color:#1d4ed8;padding:7px 14px;border-radius:6px;'
                f'font-weight:600;font-size:13px;border-left:3px solid #2563eb">{{label}}</div>'
            )
        else:
            links.append(
                f'<a href="{{fname}}" style="display:block;color:#475569;text-decoration:none;'
                f'padding:7px 14px;border-radius:6px;font-size:13px;border-left:3px solid transparent;'
                f'transition:all .15s" '
                f'onmouseover="this.style.background=\\'#f1f5f9\\';this.style.color=\\'#1e293b\\'" '
                f'onmouseout="this.style.background=\\'transparent\\';this.style.color=\\'#475569\\'">{{label}}</a>'
            )
    return (
        '<nav style="width:220px;min-width:220px;height:100vh;position:sticky;top:0;'
        'background:#fff;border-right:1px solid #e2e8f0;padding:16px 8px;'
        'font-family:system-ui,sans-serif;overflow-y:auto">'
        '<div style="font-weight:700;font-size:15px;color:#0f172a;padding:4px 14px 12px;'
        'border-bottom:1px solid #e2e8f0;margin-bottom:8px">CSV Analysis</div>'
        + "".join(links)
        + '</nav>'
    )

def build_desc_html(current_file):
    desc = DESCRIPTIONS.get(current_file)
    if not desc:
        return ""
    title, body = desc
    return (
        f'<div style="padding:10px 16px;background:#f8fafc;border-bottom:1px solid #e2e8f0;'
        f'font-family:system-ui,sans-serif;font-size:12px;line-height:1.6;color:#475569">'
        f'<span style="font-weight:700;font-size:13px;color:#1e293b">{{title}}</span> &mdash; '
        f'{{body}}</div>'
    )

WRAPPER_STYLE = 'display:flex;min-height:100vh;margin:0;padding:0'

for fname, _ in nav_items:
    path = os.path.join(os.path.dirname(__file__) or ".", fname)
    with open(path, "r", encoding="utf-8") as f:
        html = f.read()
    sidebar = build_sidebar_html(fname, nav_items)
    desc = build_desc_html(fname)
    html = html.replace(
        "<body>",
        f'<body style="margin:0"><div style="{{WRAPPER_STYLE}}">{{sidebar}}'
        f'<div style="flex:1;min-width:0;display:flex;flex-direction:column;height:100vh">'
        f'{{desc}}'
        f'<div style="flex:1;min-height:0;overflow:auto;padding:8px">',
        1,
    )
    html = html.replace("</body>", "</div></div></div></body>", 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
```

### NaN / Null Handling (CRITICAL)
- ALWAYS use `.dropna()` before operations that fail on NaN (e.g., `len()`, string methods)
- For text length: `df["col"].dropna().astype(str).str.len()` — NEVER `df["col"].astype(str).apply(len)`
- For date parsing: always pass `format` param or use `errors="coerce"` AND `.dropna()` after
- For groupby: use `dropna=False` or filter NaN before grouping
- Assume ANY column may contain NaN values

### Error Handling
- Skip charts when data is insufficient (e.g., no date column for time series)
- Wrap each chart in try/except, continue on failure
- Print progress: `print("✓ 01_xxx.html")`
"""


def build_prompt(metadata_json: str, lang: str = "English") -> str:
    """Build complete prompt with metadata and language"""
    prompt_text = SYSTEM_PROMPT.format(lang=lang)
    return f"""{prompt_text}

## CSV Metadata
Analyze the metadata below, infer data meaning/structure/KPI, and generate optimal analysis code.

```json
{metadata_json}
```

Generate the Python code in a single ```python ... ``` block."""
