"""CSV analysis + Claude Code CLI invocation + code execution"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from typing import Generator

import pandas as pd

from prompt import build_prompt


# ---------------------------------------------------------------------------
# 1. Metadata extraction
# ---------------------------------------------------------------------------

def extract_metadata(csv_path: str) -> str:
    """Read CSV and return structural metadata JSON (no raw data sent to API)"""
    df = pd.read_csv(csv_path, encoding="utf-8")

    meta: dict = {
        "rows": len(df),
        "columns": len(df.columns),
        "column_details": [],
        "sample_rows": [],
    }

    # --- Auto-detect date columns ---
    import warnings
    date_cols: set[str] = set()
    for col in df.columns:
        if df[col].dtype == "object":
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    parsed = pd.to_datetime(df[col], errors="coerce", format="mixed")
                if parsed.notna().sum() > len(df) * 0.5:
                    date_cols.add(col)
            except Exception:
                pass

    # --- Column details ---
    for col in df.columns:
        info: dict = {
            "name": col,
            "dtype": str(df[col].dtype),
            "null_count": int(df[col].isna().sum()),
        }

        if col in date_cols:
            info["detected_type"] = "datetime"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                parsed = pd.to_datetime(df[col], errors="coerce", format="mixed")
            info["min"] = str(parsed.min())
            info["max"] = str(parsed.max())

        elif pd.api.types.is_numeric_dtype(df[col]):
            info["detected_type"] = "numeric"
            valid = df[col].dropna()
            if len(valid) > 0:
                info["min"] = float(valid.min())
                info["max"] = float(valid.max())
                info["mean"] = round(float(valid.mean()), 4)
                info["median"] = round(float(valid.median()), 4)
                info["std"] = round(float(valid.std()), 4)

        elif df[col].dtype == "object":
            nunique = df[col].nunique()
            if nunique <= 30:
                info["detected_type"] = "categorical"
                info["unique_count"] = nunique
                info["top_values"] = df[col].value_counts().head(5).to_dict()
            else:
                avg_len = df[col].astype(str).str.len().mean()
                if avg_len > 20:
                    info["detected_type"] = "text"
                    info["avg_length"] = round(avg_len, 1)
                    samples = df[col].dropna().head(3).tolist()
                    info["samples"] = [s[:80] for s in samples]
                else:
                    info["detected_type"] = "high_cardinality_categorical"
                    info["unique_count"] = nunique

        meta["column_details"].append(info)

    # --- Sample rows (first 5) ---
    sample = df.head(5).fillna("").astype(str).to_dict(orient="records")
    meta["sample_rows"] = sample

    return json.dumps(meta, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# 2. Code generation via Claude Code CLI (streaming)
# ---------------------------------------------------------------------------

_SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]


def generate_code_stream(
    metadata_json: str, lang: str = "English"
) -> Generator[tuple[str, str | None], None, None]:
    """
    Stream code generation from Claude CLI.
    Yields (status_message, None) during generation,
    then (final_status, code_string) at the end.
    Uses a background thread for stdout so the main loop can yield spinner updates.
    """
    prompt = build_prompt(metadata_json, lang=lang)

    proc = subprocess.Popen(
        ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    # Shared state between reader thread and main generator
    state = {"full_text": "", "char_count": 0, "done": False, "error": None}
    lock = threading.Lock()

    def _read_stdout():
        """Background thread: read stdout line by line and update shared state."""
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue

                etype = event.get("type", "")

                if etype == "assistant":
                    msg = event.get("message", {})
                    for block in msg.get("content", []):
                        if block.get("type") == "text":
                            with lock:
                                state["full_text"] = block["text"]
                                state["char_count"] = len(block["text"])

                elif etype == "result":
                    with lock:
                        state["full_text"] = event.get("result", state["full_text"])

            proc.wait(timeout=10)

            if proc.returncode != 0:
                stderr = proc.stderr.read()
                with lock:
                    state["error"] = f"Claude CLI error (rc={proc.returncode}):\n{stderr}"

        except subprocess.TimeoutExpired:
            proc.kill()
            with lock:
                state["error"] = "Claude CLI timed out"
        except Exception as e:
            with lock:
                state["error"] = str(e)
        finally:
            with lock:
                state["done"] = True

    reader = threading.Thread(target=_read_stdout, daemon=True)
    reader.start()

    # Main loop: yield spinner updates every 0.5s
    spinner_idx = 0
    prev_chars = 0
    elapsed = 0

    while True:
        time.sleep(0.5)
        elapsed += 0.5

        with lock:
            done = state["done"]
            error = state["error"]
            char_count = state["char_count"]

        spinner = _SPINNER[spinner_idx % len(_SPINNER)]
        spinner_idx += 1

        if char_count > 0 and char_count != prev_chars:
            yield (f"   {spinner} generating ({char_count} chars)", None)
            prev_chars = char_count
        else:
            mins = int(elapsed) // 60
            secs = int(elapsed) % 60
            time_str = f"{mins}:{secs:02d}" if mins > 0 else f"{secs}s"
            yield (f"   {spinner} thinking... ({time_str})", None)

        if done:
            break

    reader.join(timeout=5)

    if error:
        raise RuntimeError(error)

    full_text = state["full_text"]

    # Extract Python code block
    match = re.search(r"```python\s*\n(.*?)```", full_text, re.DOTALL)
    if not match:
        match = re.search(r"```\s*\n(.*?)```", full_text, re.DOTALL)

    if not match:
        raise RuntimeError(
            "Failed to extract Python code from Claude CLI output.\n"
            f"First 500 chars:\n{full_text[:500]}"
        )

    code = match.group(1)
    yield (f"   → Generated {code.count(chr(10)) + 1} lines of code", code)


# ---------------------------------------------------------------------------
# 3. Code execution
# ---------------------------------------------------------------------------

def execute_code(code: str, csv_path: str) -> str:
    """Execute generated Python code in temp directory, return workdir path"""
    workdir = tempfile.mkdtemp(prefix="csv_analyzer_")

    csv_dest = os.path.join(workdir, "data.csv")
    shutil.copy2(csv_path, csv_dest)

    script_path = os.path.join(workdir, "generated.py")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(code)

    output_dir = os.path.join(workdir, "output")
    os.makedirs(output_dir, exist_ok=True)

    result = subprocess.run(
        ["python3", script_path, csv_dest, output_dir],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=180,
    )

    if result.returncode != 0:
        stderr = result.stderr or ""
        raise CodeExecutionError(code, stderr, workdir)

    return workdir


class CodeExecutionError(Exception):
    """Raised when generated code fails. Carries info for auto-retry."""

    def __init__(self, code: str, stderr: str, workdir: str):
        self.code = code
        self.stderr = stderr
        self.workdir = workdir
        super().__init__(f"Code execution error:\n{stderr}")


# ---------------------------------------------------------------------------
# 3b. Auto-fix: send error back to Claude CLI for a corrected version
# ---------------------------------------------------------------------------

def fix_code_stream(
    code: str, stderr: str, lang: str = "English"
) -> Generator[tuple[str, str | None], None, None]:
    """
    Send the broken code + error to Claude CLI and get a fixed version.
    Same streaming/spinner pattern as generate_code_stream.
    """
    prompt = (
        "The following Python code failed with the error below. "
        "Fix the code and return the COMPLETE corrected script in a single ```python ... ``` block. "
        "Do NOT write any text outside the code block.\n\n"
        f"## Error\n```\n{stderr[-2000:]}\n```\n\n"
        f"## Code\n```python\n{code}\n```"
    )

    proc = subprocess.Popen(
        ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    state = {"full_text": "", "char_count": 0, "done": False, "error": None}
    lock = threading.Lock()

    def _read_stdout():
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                etype = event.get("type", "")
                if etype == "assistant":
                    msg = event.get("message", {})
                    for block in msg.get("content", []):
                        if block.get("type") == "text":
                            with lock:
                                state["full_text"] = block["text"]
                                state["char_count"] = len(block["text"])
                elif etype == "result":
                    with lock:
                        state["full_text"] = event.get("result", state["full_text"])
            proc.wait(timeout=10)
            if proc.returncode != 0:
                err = proc.stderr.read()
                with lock:
                    state["error"] = f"Claude CLI error (rc={proc.returncode}):\n{err}"
        except subprocess.TimeoutExpired:
            proc.kill()
            with lock:
                state["error"] = "Claude CLI timed out"
        except Exception as e:
            with lock:
                state["error"] = str(e)
        finally:
            with lock:
                state["done"] = True

    reader = threading.Thread(target=_read_stdout, daemon=True)
    reader.start()

    spinner_idx = 0
    prev_chars = 0
    elapsed = 0

    while True:
        time.sleep(0.5)
        elapsed += 0.5
        with lock:
            done = state["done"]
            error = state["error"]
            char_count = state["char_count"]
        spinner = _SPINNER[spinner_idx % len(_SPINNER)]
        spinner_idx += 1
        if char_count > 0 and char_count != prev_chars:
            yield (f"   {spinner} fixing ({char_count} chars)", None)
            prev_chars = char_count
        else:
            mins = int(elapsed) // 60
            secs = int(elapsed) % 60
            time_str = f"{mins}:{secs:02d}" if mins > 0 else f"{secs}s"
            yield (f"   {spinner} fixing code... ({time_str})", None)
        if done:
            break

    reader.join(timeout=5)
    if error:
        raise RuntimeError(error)

    full_text = state["full_text"]
    match = re.search(r"```python\s*\n(.*?)```", full_text, re.DOTALL)
    if not match:
        match = re.search(r"```\s*\n(.*?)```", full_text, re.DOTALL)
    if not match:
        raise RuntimeError("Failed to extract fixed code from Claude CLI output.")

    fixed_code = match.group(1)
    yield (f"   → Fixed code: {fixed_code.count(chr(10)) + 1} lines", fixed_code)


# ---------------------------------------------------------------------------
# 4. ZIP packaging
# ---------------------------------------------------------------------------

def load_manifest(workdir: str) -> list[dict]:
    """Load manifest.json from the output directory and return chart list."""
    output_dir = os.path.join(workdir, "output")
    manifest_path = os.path.join(output_dir, "manifest.json")

    if not os.path.exists(manifest_path):
        # Fallback: build manifest from JSON files
        json_files = sorted(f for f in os.listdir(output_dir) if f.endswith(".json"))
        if not json_files:
            raise RuntimeError("No JSON chart files were generated.")
        return [{"file": f, "title": f.replace(".json", ""), "description": "", "section": ""} for f in json_files]

    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data.get("charts", [])


def package_zip(workdir: str) -> str:
    """ZIP all JSON chart files in workdir/output"""
    output_dir = os.path.join(workdir, "output")
    json_files = sorted(
        f for f in os.listdir(output_dir) if f.endswith(".json")
    )

    if not json_files:
        raise RuntimeError("No JSON chart files were generated.")

    zip_path = os.path.join(workdir, "analysis.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in json_files:
            zf.write(os.path.join(output_dir, fname), fname)

    return zip_path
