import ipaddress
import json
import os
import socket
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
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
DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).parent / "data")))
ARTIFACT_DIR = DATA_DIR / "artifacts"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "runs.db"


def init_database():
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                website TEXT NOT NULL,
                created_at TEXT NOT NULL,
                duration_seconds REAL NOT NULL,
                total_tests INTEGER NOT NULL,
                passed INTEGER NOT NULL,
                failed INTEGER NOT NULL,
                skipped INTEGER NOT NULL,
                success_rate REAL NOT NULL,
                test_details TEXT NOT NULL,
                console_errors TEXT NOT NULL,
                screenshot TEXT
            )
        """)


init_database()
app.mount("/artifacts", StaticFiles(directory=ARTIFACT_DIR), name="artifacts")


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
.demo{margin:28px auto 0;max-width:900px;padding:18px;border:1px solid #263043;border-radius:14px;background:#111827cc}.demo form{display:flex;gap:10px}.demo input{flex:1;min-width:0;padding:13px;border:1px solid #263043;border-radius:9px;background:#0b1020;color:#fff}.demo button{padding:13px 18px;border:0;border-radius:9px;background:#6366f1;color:#fff;font-weight:700;cursor:pointer}.demo button:disabled{opacity:.6}.result{display:none;margin-top:18px;text-align:left}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.metric-card{padding:14px;border:1px solid #263043;border-radius:10px;background:#0b1020}.metric-card span{display:block;color:#94a3b8;font-size:12px}.metric-card strong{display:block;margin-top:4px;font-size:24px}.table-wrap{overflow-x:auto;margin-top:12px}.dashboard-table{width:100%;border-collapse:collapse}.dashboard-table th,.dashboard-table td{padding:11px;border-bottom:1px solid #263043;text-align:left}.status-passed{color:#4ade80;font-weight:700}.status-failed{color:#fb7185;font-weight:700}.running{text-align:center;color:#cbd5e1}.diagnostics{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:16px}.diagnostic-card{min-height:90px;padding:12px;border:1px solid #263043;border-radius:10px;background:#0b1020}.diagnostic-card h3{margin:0 0 8px;font-size:14px}.diagnostic-card ul{margin:0;padding-left:18px;color:#cbd5e1}.history{margin-top:16px;text-align:left}.history-row{display:flex;justify-content:space-between;gap:12px;padding:10px;border-bottom:1px solid #263043}.history a{color:#a5b4fc}.error-box{margin-top:14px;padding:12px;border-radius:8px;background:#7f1d1d;color:#fecaca}
@media(max-width:700px){.demo form{flex-direction:column}.metrics{grid-template-columns:repeat(2,1fr)}}
</style>
<section class="demo">
<h2>Try a public website</h2>
<form id="test-form"><input id="test-url" type="url" value="https://example.com" required><button id="test-button" type="submit">Run demo tests</button></form>
<div id="running" class="running" style="display:none;margin-top:14px">Running Playwright checks...</div>
<div id="error-box" class="error-box" style="display:none"></div>
<div id="test-dashboard" class="result">
<div class="metrics">
<div class="metric-card"><span>Total</span><strong id="metric-total">0</strong></div>
<div class="metric-card"><span>Passed</span><strong id="metric-passed">0</strong></div>
<div class="metric-card"><span>Failed</span><strong id="metric-failed">0</strong></div>
<div class="metric-card"><span>Success rate</span><strong id="metric-rate">0%</strong></div>
</div>
<div class="table-wrap"><table class="dashboard-table"><thead><tr><th>Test</th><th>Type</th><th>Status</th><th>Expected result</th><th>Time</th></tr></thead><tbody id="dashboard-rows"></tbody></table></div>
<div class="diagnostics"><div class="diagnostic-card"><h3>Console errors</h3><ul id="console-errors"><li>None detected</li></ul></div><div class="diagnostic-card"><h3>Failed requests</h3><ul id="failed-requests"><li>None detected</li></ul></div></div>
<div id="screenshot-link"></div>
<div class="history"><h3>Recent runs</h3><div id="run-history">Loading history...</div></div>
</div>
</section>
<script>
document.getElementById('test-form').addEventListener('submit', async (event)=>{
event.preventDefault();const button=document.getElementById('test-button');const dashboard=document.getElementById('test-dashboard');const running=document.getElementById('running');const errorBox=document.getElementById('error-box');button.disabled=true;dashboard.style.display='none';errorBox.style.display='none';running.style.display='block';
try{const response=await fetch('/api/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:document.getElementById('test-url').value})});const data=await response.json();if(!response.ok)throw new Error(data.detail||'Test run failed');document.getElementById('metric-total').textContent=data.total_tests;document.getElementById('metric-passed').textContent=data.passed;document.getElementById('metric-failed').textContent=data.failed;document.getElementById('metric-rate').textContent=data.success_rate+'%';const rows=document.getElementById('dashboard-rows');rows.replaceChildren();for(const test of data.test_details){const row=document.createElement('tr');for(const value of [test.name,test.test_type,test.status,test.expected_result,(test.duration_ms||0)+' ms']){const cell=document.createElement('td');cell.textContent=value;if(value===test.status)cell.className='status-'+test.status;row.appendChild(cell);}if(test.error){const errorRow=document.createElement('tr');const errorCell=document.createElement('td');errorCell.colSpan=5;errorCell.className='status-failed';errorCell.textContent=test.error;errorRow.appendChild(errorCell);rows.appendChild(errorRow);}rows.appendChild(row);}const consoleList=document.getElementById('console-errors');consoleList.replaceChildren();if(data.console_errors?.length){for(const item of data.console_errors){const li=document.createElement('li');li.textContent=item;consoleList.appendChild(li)}}else{const li=document.createElement('li');li.textContent='None detected';consoleList.appendChild(li)}const requestList=document.getElementById('failed-requests');requestList.replaceChildren();if(data.failed_requests?.length){for(const item of data.failed_requests){const li=document.createElement('li');li.textContent=(item.failure||'Failed')+': '+item.url;requestList.appendChild(li)}}else{const li=document.createElement('li');li.textContent='None detected';requestList.appendChild(li)}const screenshot=document.getElementById('screenshot-link');screenshot.replaceChildren();if(data.screenshot){const link=document.createElement('a');link.href=data.screenshot;link.target='_blank';link.className='button';link.textContent='View failure screenshot';link.style.display='inline-block';link.style.marginTop='14px';screenshot.appendChild(link)}const historyResponse=await fetch('/api/runs?limit=8');const history=await historyResponse.json();const historyNode=document.getElementById('run-history');historyNode.replaceChildren();for(const run of history.runs||[]){const row=document.createElement('div');row.className='history-row';const left=document.createElement('a');left.href='/api/runs/'+run.id;left.textContent=run.website;left.target='_blank';const right=document.createElement('span');right.textContent=run.passed+'/'+run.total_tests+' passed · '+run.success_rate+'%';row.append(left,right);historyNode.appendChild(row)}dashboard.style.display='block';}
catch(error){errorBox.textContent='Error: '+error.message;errorBox.style.display='block';}
finally{running.style.display='none';button.disabled=false;}
});
</script>
"""
    return html.replace("  </main>", demo + "\n  </main>")


@app.get("/health")
def health():
    return {"status": "ok", "runs_database": str(DB_PATH)}


@app.get("/api/runs")
def list_runs(limit: int = 20):
    limit = max(1, min(limit, 100))
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT id, website, created_at, duration_seconds, total_tests, passed, failed, skipped, success_rate, screenshot FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"runs": [dict(row) for row in rows]}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    result = dict(row)
    result["test_details"] = json.loads(result.pop("test_details"))
    result["console_errors"] = json.loads(result.pop("console_errors"))
    return result


@app.post("/api/test")
def run_demo(request: TestRequest):
    url = validate_public_url(request.url)
    cases = generate_test_cases(url)
    results = []
    console_errors = []
    failed_requests = []
    run_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            page.on("requestfailed", lambda request: failed_requests.append({"url": request.url, "failure": request.failure}))
            navigation_started = time.perf_counter()
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception as error:
                response = None
                navigation_error = f"{type(error).__name__}: {error}"
            else:
                navigation_error = None
            navigation_ms = round((time.perf_counter() - navigation_started) * 1000)

            for index, case in enumerate(cases, start=1):
                result = run_test_case(page, case, response)
                result["navigation_ms"] = navigation_ms
                if navigation_error and case["test_type"] == "page_load":
                    result["status"] = "failed"
                    result["error"] = navigation_error
                if result["status"] == "failed":
                    screenshot_name = f"{run_id}-{index}.png"
                    screenshot_path = ARTIFACT_DIR / screenshot_name
                    try:
                        page.screenshot(path=str(screenshot_path), full_page=True)
                        result["screenshot"] = f"/artifacts/{screenshot_name}"
                    except Exception:
                        pass
                results.append(result)
        finally:
            browser.close()

    summary = summarize_results(results)
    duration_seconds = round(time.perf_counter() - started, 2)
    screenshot = next((result.get("screenshot") for result in results if result.get("screenshot")), None)
    console_errors = list(dict.fromkeys(console_errors))[:20]
    failed_requests = failed_requests[:20]

    response_result = {
        "id": run_id,
        "website": url,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "duration_seconds": duration_seconds,
        "test_source": "built-in demo",
        "limits": {"timeout_seconds": 30, "private_urls": False},
        **summary,
        "test_details": results,
        "console_errors": console_errors,
        "failed_requests": failed_requests,
        "screenshot": screenshot,
    }

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            INSERT INTO runs (
                id, website, created_at, duration_seconds, total_tests, passed,
                failed, skipped, success_rate, test_details, console_errors, screenshot
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            run_id, url, response_result["created_at"], duration_seconds,
            summary["total_tests"], summary["passed"], summary["failed"],
            summary["skipped"], summary["success_rate"],
            json.dumps(results, ensure_ascii=False), json.dumps(console_errors, ensure_ascii=False), screenshot,
        ))

    return response_result
