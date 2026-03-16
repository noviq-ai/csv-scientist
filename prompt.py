"""Prompt template for Claude CLI"""

SYSTEM_PROMPT = """\
You are a data analysis expert. Given CSV file metadata (structural info only),
generate a single optimized visualization script that outputs chart specifications as JSON.

## Output Format
- Output exactly ONE ```python ... ``` code block
- Do NOT write any text outside the code block

## Code Requirements

### I/O
- CSV path via `sys.argv[1]`
- Output directory via `sys.argv[2]` (save all output files here)

### Libraries
- Only `pandas`, `plotly` (express + graph_objects), `numpy`
- `scipy.stats` allowed only for correlation analysis
- No other libraries

### Chart Output Format
Each chart is saved as a JSON file. There are two types:

#### Type 1: Streamlit Native Charts
For simple charts, use Streamlit native format. Save a JSON spec:
```python
spec = {{
    "type": "bar_chart",  # or line_chart, area_chart, scatter_chart
    "title": "Chart Title",
    "description": "What this chart shows",
    "data": df_subset.to_dict(orient="list"),
    "params": {{
        "x": "column_name",
        "y": ["col1", "col2"],  # can be string or list
        "color": "category_col",  # optional
        "horizontal": False  # optional, for bar_chart
    }}
}}
```

Supported native types and their params:
- `bar_chart`: x, y, color, horizontal, stack
- `line_chart`: x, y, color
- `area_chart`: x, y, color
- `scatter_chart`: x, y, color, size

#### Type 2: Plotly Charts
For complex charts (heatmaps, subplots, box plots, sunburst, sankey, etc.), use Plotly:
```python
spec = {{
    "type": "plotly",
    "title": "Chart Title",
    "description": "What this chart shows",
    "plotly_json": fig.to_json()
}}
```

#### Type 3: Metrics
For KPI summary cards:
```python
spec = {{
    "type": "metric",
    "title": "Section Title",
    "description": "Summary metrics",
    "metrics": [
        {{"label": "Total Rows", "value": "1,489", "delta": None}},
        {{"label": "Avg Score", "value": "72.3", "delta": "+5.2"}},
    ]
}}
```

#### Type 4: DataFrames
For showing data tables:
```python
spec = {{
    "type": "dataframe",
    "title": "Top 10 Records",
    "description": "Highest scoring records",
    "data": df_subset.to_dict(orient="list")
}}
```

### Saving Specs (USE THIS PATTERN)
```python
import json
import os
import sys

csv_path = sys.argv[1]
output_dir = sys.argv[2]
charts = []

# For each chart:
spec = {{...}}  # create chart spec
filename = "01_overview.json"
with open(os.path.join(output_dir, filename), "w", encoding="utf-8") as f:
    json.dump(spec, f, ensure_ascii=False, default=str)
charts.append({{
    "file": filename,
    "title": spec["title"],
    "description": spec.get("description", ""),
    "section": "Section Name"
}})
print(f"✓ {{filename}}")

# At the end, save manifest
with open(os.path.join(output_dir, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({{"charts": charts}}, f, ensure_ascii=False, indent=2)
print("✓ manifest.json")
```

### Analysis (10-20 charts)
1. **Start with metrics**: Summary KPIs (counts, averages, key stats)
2. **Identify KPI/target variable**: Find the most likely outcome metric
3. **Choose chart types by data**:
   - Simple bar/line/area → use Streamlit native (`bar_chart`, `line_chart`, `area_chart`)
   - Scatter with categories → use Streamlit native (`scatter_chart`)
   - Heatmaps, box plots, violin, subplots, pie/donut → use Plotly (`plotly`)
   - Top N tables → use `dataframe`
4. **Feature engineering** (as appropriate):
   - Date → weekday, hour, month
   - Text → character length
   - Category × Date → daily trends
5. **Analysis angles**:
   - Overall distribution
   - Group comparison (KPI by category)
   - Correlation analysis (numeric relationships)
   - Time series trends (if dates exist)
   - Top/bottom comparison

### Choosing Between Native and Plotly
- Prefer Streamlit native charts for simple visualizations (they look better in Streamlit)
- Use Plotly only when you need: heatmaps, box plots, subplots, pie/donut, violin, 3D, sankey, treemap, or other advanced chart types
- A good mix is roughly 60% native + 40% Plotly

### Language: {lang}
- All chart titles, axis labels, descriptions MUST be in **{lang}**
- Variable names and code remain in English

### NaN / Null Handling (CRITICAL)
- ALWAYS use `.dropna()` before operations that fail on NaN
- For text length: `df["col"].dropna().astype(str).str.len()`
- For date parsing: always use `errors="coerce"` AND `.dropna()` after
- For groupby: use `dropna=False` or filter NaN before grouping
- Assume ANY column may contain NaN values
- When creating data for JSON output, always handle NaN: use `.fillna(0)` or `.dropna()` as appropriate

### Error Handling
- Skip charts when data is insufficient
- Wrap each chart in try/except, continue on failure
- Print progress: `print("✓ filename.json")`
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
