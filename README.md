# AI Software Testing Agent

An AI-assisted website testing agent built with Python, Playwright, and a local Ollama model.

The agent inspects a website, asks the model to write test cases based on what actually exists on the page, runs them in a real browser, asks the model to analyze the results, and produces an HTML dashboard.

## Features

- Website inspection with Playwright
- Grounded AI-generated test cases with built-in fallback
- Page, element, text, link, click, and form-input checks
- Browser screenshots and console errors for failed tests
- AI analysis of the results with recommendations
- HTML dashboard with success rate and per-test results
- JSON output and a non-zero exit code for CI
- Configurable timeout and report directory

## Supported test types

| Test type | What it checks |
|---|---|
| `page_title` | A non-empty title and optional title text |
| `page_load` | A successful HTTP navigation response |
| `https_security` | The page is served over HTTPS |
| `link_presence` | A named link or any link exists |
| `element_presence` | An element matching a CSS selector exists |
| `text_presence` | Visible text exists on the page |
| `click` | A matching element can be clicked |
| `fill_input` | A matching input or textarea can be filled |

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Install Ollama, then download the model:

```bash
ollama pull qwen2.5-coder:7b
ollama serve
```

## Usage

```bash
python main.py
python main.py --url https://your-site.com
python main.py --headed --pause
python main.py --url https://your-site.com --timeout 30000 --output reports
```

When navigation or Ollama fails, the agent continues with safe fallback behavior and records the reason.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `TEST_WEBSITE` | `https://example.com` | Default website |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Ollama model |
| `REPORTS_DIR` | `reports` | Default report directory |
| `PAGE_TIMEOUT_MS` | `60000` | Browser page timeout |

An example configuration is available in `.env.example`.

## Output

- `test_cases.json`: test cases that were run
- `test_results.json`: summary and per-test results
- `ai_analysis.md`: AI analysis
- `dashboard.html`: standalone HTML dashboard
- `screenshots/`: screenshots captured for failed tests

To rebuild the dashboard:

```bash
python -m agent.report_generator
```

## Testing

```bash
pytest -m "not network"
pytest
```

The test suite includes unit tests and an optional external-network test marked `network`.
