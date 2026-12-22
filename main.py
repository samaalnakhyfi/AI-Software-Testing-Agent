import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from agent.config import PAGE_TIMEOUT_MS, REPORTS_DIR, WEBSITE_URL
from agent.report_generator import generate_report
from agent.result_analyzer import analyze_results, summarize_results
from agent.test_executor import run_test_case
from agent.test_generator import generate_ai_test_cases, generate_test_cases


def parse_args():
    parser = argparse.ArgumentParser(description="AI-assisted website testing agent")
    parser.add_argument("--url", default=WEBSITE_URL, help=f"website to test (default: {WEBSITE_URL})")
    parser.add_argument("--headed", action="store_true", help="show the browser window while testing")
    parser.add_argument("--pause", action="store_true", help="wait for Enter before closing the browser")
    parser.add_argument("--timeout", type=int, default=PAGE_TIMEOUT_MS, help="page timeout in milliseconds")
    parser.add_argument("--output", type=Path, default=REPORTS_DIR, help="directory for JSON and HTML reports")
    return parser.parse_args()


def validate_url(url):
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must start with http:// or https:// and include a host")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed")
    if re.search(r"\s", url):
        raise ValueError("URL must not contain whitespace")


def load_test_cases(website):
    """Ask the AI for test cases, falling back to the built-in ones if that fails."""
    try:
        return generate_ai_test_cases(website), "ai"
    except Exception as error:
        print(f"Could not generate AI test cases: {error}")
        print("Falling back to the built-in test cases.")
        return generate_test_cases(website), "fallback"


def run_tests(website, test_cases, headed=False, pause=False, timeout=PAGE_TIMEOUT_MS, output_dir=REPORTS_DIR):
    test_results = []
    console_errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        try:
            page = browser.new_page()
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            try:
                response = page.goto(website, wait_until="domcontentloaded", timeout=timeout)
            except Exception as error:
                print(f"Could not open {website}: {error}")
                response = None

            print("\n=== RUNNING TESTS ===")
            screenshot_dir = Path(output_dir) / "screenshots"
            screenshot_dir.mkdir(parents=True, exist_ok=True)

            for index, test_case in enumerate(test_cases, start=1):
                result = run_test_case(page, test_case, response)
                test_results.append(result)
                line = f"[{result['status'].upper():^7}] {result['name']}"
                if result["error"]:
                    line += f" -> {result['error']}"
                print(line)

                if result["status"] == "failed":
                    try:
                        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", result["name"]).strip("-") or "test"
                        result["screenshot"] = str(
                            screenshot_dir / f"{index:02d}-{safe_name}.png"
                        )
                        page.screenshot(path=result["screenshot"], full_page=True)
                    except Exception:
                        result.pop("screenshot", None)

            if console_errors:
                for result in test_results:
                    if result["status"] == "failed":
                        result["console_errors"] = console_errors[:20]

            if pause:
                input("\nPress Enter to close the browser...")
        finally:
            browser.close()

    return test_results


def main():
    args = parse_args()
    try:
        validate_url(args.url)
    except ValueError as error:
        print(f"Invalid URL: {error}", file=sys.stderr)
        return 2
    if args.timeout <= 0:
        print("Invalid timeout: --timeout must be a positive integer", file=sys.stderr)
        return 2

    output_dir = args.output
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now()

    test_cases, source = load_test_cases(args.url)
    print("\n=== TEST CASES ===")
    print(json.dumps(test_cases, indent=2, ensure_ascii=False))
    (output_dir / "test_cases.json").write_text(
        json.dumps(test_cases, indent=4, ensure_ascii=False), encoding="utf-8"
    )

    timer = time.perf_counter()
    test_results = run_tests(
        args.url,
        test_cases,
        headed=args.headed,
        pause=args.pause,
        timeout=args.timeout,
        output_dir=output_dir,
    )

    results = {
        "website": args.url,
        "generated_at": started_at.isoformat(timespec="seconds"),
        "duration_seconds": round(time.perf_counter() - timer, 2),
        "test_source": source,
        **summarize_results(test_results),
        "test_details": test_results,
    }
    (output_dir / "test_results.json").write_text(
        json.dumps(results, indent=4, ensure_ascii=False), encoding="utf-8"
    )

    analysis = analyze_results(results, output_dir / "ai_analysis.md")
    report_path = generate_report(results, analysis, output_dir / "dashboard.html")
    print(f"\nOpen the dashboard: {report_path.resolve()}")

    return 1 if results["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
