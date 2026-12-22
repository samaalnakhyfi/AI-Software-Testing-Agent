import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from agent.result_analyzer import summarize_results
from agent.test_executor import run_test_case
from agent.test_generator import generate_test_cases

from playwright.sync_api import sync_playwright

app = FastAPI(title="AI Software Testing Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

PUBLIC_DIR = Path(__file__).parent / "public"


class TestRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


def validate_public_url(raw_url: str) -> str:
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="URLs containing credentials are not allowed")

    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, parsed.port)}
    except socket.gaierror:
        raise HTTPException(status_code=400, detail="Could not resolve the website hostname")

    blocked_networks = (
        ipaddress.ip_network("0.0.0.0/8"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("100.64.0.0/10"),
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("169.254.0.0/16"),
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
        ipaddress.ip_network("224.0.0.0/4"),
        ipaddress.ip_network("240.0.0.0/4"),
        ipaddress.ip_network("::1/128"),
        ipaddress.ip_network("fc00::/7"),
        ipaddress.ip_network("fe80::/10"),
        ipaddress.ip_network("ff00::/8"),
    )

    for address in addresses:
        ip = ipaddress.ip_address(address)
        if any(ip.version == network.version and ip in network for network in blocked_networks):
            raise HTTPException(status_code=400, detail="Private, local, and reserved addresses are not allowed")
    return url


@app.get("/", response_class=HTMLResponse)
def landing():
    index = PUBLIC_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="Landing page not found")
    html = index.read_text(encoding="utf-8")
    demo = """
<style>
.demo{margin:28px auto 0;max-width:900px;padding:18px;border:1px solid #263043;border-radius:14px;background:#111827cc}
.demo form{display:flex;gap:10px}.demo input{flex:1;min-width:0;padding:13px;border:1px solid #263043;border-radius:9px;background:#0b1020;color:#fff}.demo button{padding:13px 18px;border:0;border-radius:9px;background:#6366f1;color:#fff;font-weight:700;cursor:pointer}.demo button:disabled{opacity:.6}.demo pre{max-height:260px;overflow:auto;text-align:left;color:#cbd5e1;white-space:pre-wrap}
@media(max-width:700px){.demo form{flex-direction:column}}
</style>
<section class="demo">
<h2>Try a public website</h2>
<form id="test-form"><input id="test-url" type="url" value="https://example.com" required><button id="test-button" type="submit">Run demo tests</button></form>
<pre id="test-output">Only public websites are supported. Results use built-in tests; no local AI is required.</pre>
</section>
<script>
document.getElementById('test-form').addEventListener('submit', async (event)=>{event.preventDefault();const button=document.getElementById('test-button');const output=document.getElementById('test-output');button.disabled=true;output.textContent='Running Playwright checks...';try{const response=await fetch('/api/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:document.getElementById('test-url').value})});const data=await response.json();if(!response.ok)throw new Error(data.detail||'Test run failed');output.textContent=JSON.stringify(data,null,2);}catch(error){output.textContent='Error: '+error.message;}finally{button.disabled=false;}});
</script>
"""
    return html.replace("  </main>", demo + "\n  </main>")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/test")
def run_demo(request: TestRequest):
    url = validate_public_url(request.url)

    cases = generate_test_cases(url)
    results = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception as error:
                response = None
                navigation_error = f"{type(error).__name__}: {error}"
            else:
                navigation_error = None

            for case in cases:
                result = run_test_case(page, case, response)
                if navigation_error and case["test_type"] == "page_load":
                    result["status"] = "failed"
                    result["error"] = navigation_error
                results.append(result)
        finally:
            browser.close()

    summary = summarize_results(results)
    return {
        "website": url,
        "test_source": "built-in demo",
        "limits": {"timeout_seconds": 30, "private_urls": False},
        **summary,
        "test_details": results,
    }
