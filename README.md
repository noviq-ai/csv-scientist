# CSV Auto-Analyzer

Upload any CSV and get an interactive Plotly analysis dashboard — automatically.

Claude Code CLI reads your data structure, generates optimized analysis code, and produces a set of HTML visualizations with sidebar navigation.

![Upload & Progress](docs/images/01_upload_progress.png)

## Features

- **Any CSV** — works with sales data, ad campaigns, surveys, IoT, HR data, etc.
- **AI-powered analysis** — Claude identifies KPIs, chooses chart types, engineers features
- **Auto-retry** — if generated code fails, Claude automatically fixes and re-executes (up to 2 retries)
- **10-20 interactive charts** — scatter, box, heatmap, time series, correlation, and more
- **Sidebar navigation** — browse charts with one-click nav
- **Multi-language** — English (default) / Japanese UI and chart labels
- **Dashboard route** — view results at `http://localhost:7860/dashboard/`
- **ZIP export** — download all HTML files for sharing (no Python needed to view)

## Example Output (Google Ads data)

![Analysis Complete](docs/images/02_analysis_complete.png)

> Claude automatically identified ROAS as the KPI, generated 16 interactive charts, and built a navigable dashboard — all from a single CSV upload.

![Dashboard Overview](docs/images/03_dashboard_overview.png)
![Weekly Trends](docs/images/04_weekly_trends.png)
![Daily Spend](docs/images/05_daily_spend.png)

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
  → If execution fails, error is sent back to Claude for auto-fix
  → HTML files served at /dashboard/ + ZIP download
```

## Privacy

Only structural metadata is sent to the AI — column names, data types, basic statistics, and 5 sample rows. Raw data stays local.

## License

GPL-3.0 — see [LICENSE](LICENSE) for details.
