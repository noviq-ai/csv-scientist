# CSV Auto-Analyzer

CSVをアップロードするだけで、AIが最適なインタラクティブ分析ダッシュボードを自動生成します。

Claude Code CLIがデータの構造と意味を理解し、Streamlit上にチャート群を出力します。

## 特徴

- **あらゆるCSVに対応** — 売上、広告、アンケート、IoT、人事データなど
- **AI分析** — Claude がKPIを特定し、チャート種別を選び、特徴量を生成
- **自動リトライ** — 生成コードが失敗した場合、Claudeが自動修正して再実行（最大2回）
- **10-20チャート** — Streamlitネイティブ（棒・折れ線・散布図）+ Plotly（ヒートマップ・箱ひげ等）
- **マルチページ** — `st.navigation` でチャートごとにページ分割、セクション付きナビゲーション
- **多言語対応** — 英語 / 日本語 UI・チャートラベル
- **ZIP出力** — チャート仕様JSONをまとめてダウンロード

## 必要環境

- Python 3.10+
- [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) インストール・認証済み

## セットアップ

```bash
pip install .
```

## 使い方

```bash
streamlit run app.py
```

ブラウザで `http://localhost:8501` を開く:

1. サイドバーからCSVファイルをアップロード
2. 言語を選択（English / Japanese）
3. 「分析開始」をクリック
4. サイドバーのナビゲーションでチャートを閲覧、またはZIPをダウンロード

## 仕組み

```
CSV アップロード
  → メタデータ抽出（ヘッダー、型、統計情報 — 生データは送信しない）
  → Claude Code CLI が分析スクリプトを生成
  → スクリプト実行（pandas + plotly）→ チャート仕様JSONを出力
  → 失敗時はエラーをClaudeに送り自動修正
  → Streamlitがチャート仕様を解釈してネイティブ描画
```

## チャートの種類

生成コードは中間フォーマット（JSON）でチャート仕様を出力し、Streamlit側が適切なAPIで描画します:

| 種類 | 表示方法 | 用途 |
|------|----------|------|
| `bar_chart` | `st.bar_chart()` | 棒グラフ |
| `line_chart` | `st.line_chart()` | 折れ線グラフ |
| `area_chart` | `st.area_chart()` | エリアチャート |
| `scatter_chart` | `st.scatter_chart()` | 散布図 |
| `plotly` | `st.plotly_chart()` | ヒートマップ、箱ひげ図、サンキー等 |
| `metric` | `st.metric()` | KPIカード |
| `dataframe` | `st.dataframe()` | データテーブル |

## プライバシー

AIに送信されるのは構造メタデータのみ（カラム名、データ型、基本統計量、サンプル5行）です。生データはローカルに留まります。

## ライセンス

GPL-3.0 — 詳細は [LICENSE](LICENSE) を参照。
