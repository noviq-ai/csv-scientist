# CSV Auto-Analyzer

Upload any CSV and get an interactive Plotly analysis dashboard — automatically.

Claude Code CLI reads your data structure, generates optimized analysis code, and produces a set of HTML visualizations with sidebar navigation.

## Features

- **Any CSV** — works with sales data, ad campaigns, surveys, IoT, HR data, etc.
- **AI-powered analysis** — Claude identifies KPIs, chooses chart types, engineers features
- **10-20 interactive charts** — scatter, box, heatmap, time series, correlation, and more
- **Sidebar navigation** — browse charts with one-click nav
- **Multi-language** — English (default) / Japanese UI and chart labels
- **Dashboard route** — view results at `http://localhost:7860/dashboard/`
- **ZIP export** — download all HTML files for sharing (no Python needed to view)

## Requirements

- Python 3.10+
- [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) installed and authenticated

## Setup

```bash
pip install -r requirements.txt
```

## Usage

```bash
python app.py
```

Open `http://localhost:7860` in your browser:

1. Upload a CSV file
2. Select language (English / Japanese)
3. Click **Start Analysis**
4. View dashboard at `http://localhost:7860/dashboard/` or download the ZIP

## How it works

```
CSV upload
  → Extract metadata (headers, dtypes, stats — no raw data sent)
  → Claude Code CLI generates a tailored Python analysis script
  → Script executes (pandas + plotly)
  → HTML files served at /dashboard/ + ZIP download
```

## Privacy

Only structural metadata is sent to the AI — column names, data types, basic statistics, and 5 sample rows. Raw data stays local.
