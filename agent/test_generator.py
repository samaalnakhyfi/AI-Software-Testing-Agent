import json

from playwright.sync_api import sync_playwright

from agent.ai_client import ask_model
from agent.config import PAGE_TIMEOUT_MS

SUPPORTED_TEST_TYPES = (
    "page_title",
    "page_load",
    "https_security",
    "link_presence",
    "element_presence",
    "text_presence",
    "click",
    "fill_input",
)


def generate_test_cases(website_url):
    """Generate basic test cases for a website."""
    return [
        {"name": "Page Title Test", "test_type": "page_title", "expected_result": "The page has a non-empty title", "url": website_url},
        {"name": "Page Load Test", "test_type": "page_load", "expected_result": "The website responds with a successful HTTP status", "url": website_url},
        {"name": "HTTPS Security Test", "test_type": "https_security", "expected_result": "The website is served over HTTPS", "url": website_url},
        {"name": "Link Presence Test", "test_type": "link_presence", "expected_result": "The page contains at least one link", "url": website_url},
    ]


def inspect_website(website_url):
    """Collect visible facts that the AI may build tests on."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(website_url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            return {
                "url": page.url,
                "title": page.title(),
                "headings": _clean_texts(page.locator("h1, h2").all_text_contents()),
                "links": _clean_texts(page.locator("a").all_text_contents()),
                "buttons": _clean_texts(page.locator("button").all_text_contents()),
                "inputs": _clean_inputs(page),
            }
        finally:
            browser.close()


def _clean_inputs(page):
    values = []
    for locator in page.locator("input, textarea").all():
        info = {
            "name": locator.get_attribute("name") or "",
            "placeholder": locator.get_attribute("placeholder") or "",
            "type": locator.get_attribute("type") or "text",
        }
        if any(info.values()) and info not in values:
            values.append(info)
    return values[:30]


def _clean_texts(texts, limit=30):
    cleaned = []
    for text in texts:
        text = " ".join(text.split())
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned[:limit]


def generate_ai_test_cases(website_url, count=3):
    website_info = inspect_website(website_url)
    prompt = f"""
Generate exactly {count} software test cases for {website_url}.

Actual website information (JSON):
{json.dumps(website_info, indent=2, ensure_ascii=False)}

Rules:
- Only use features that exist in the website information above.
- Do not invent login, search, or registration features.
- Return ONLY a valid JSON array, with no markdown.

Supported test types:
- page_title: may include expected_title
- page_load
- https_security
- link_presence: link_text must be an exact link from links
- element_presence: selector must be a CSS selector
- text_presence: text must be copied from the website information
- click: selector must identify an existing button or link
- fill_input: selector and value must target an existing input

Each object requires name, test_type, and expected_result. Steps are optional.
"""
    cases = parse_test_cases(ask_model(prompt))
    if len(cases) > count:
        cases = cases[:count]
    return cases


def parse_test_cases(content):
    """Extract and validate a JSON array returned by a model."""
    start = content.find("[")
    end = content.rfind("]")
    if start == -1 or end < start:
        raise ValueError(f"AI did not return a JSON array: {content[:300]!r}")

    try:
        test_cases = json.loads(content[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"AI returned invalid JSON: {error}") from error

    if not isinstance(test_cases, list):
        raise ValueError("AI test cases must be a list")

    valid_cases = []
    for test_case in test_cases:
        if not isinstance(test_case, dict) or not test_case.get("name"):
            continue
        if test_case.get("test_type") not in SUPPORTED_TEST_TYPES:
            continue
        if not test_case.get("expected_result"):
            continue
        valid_cases.append(test_case)

    if not valid_cases:
        raise ValueError("AI did not return any usable test cases")
    return valid_cases


if __name__ == "__main__":
    for test in generate_test_cases("https://example.com"):
        print(test)
