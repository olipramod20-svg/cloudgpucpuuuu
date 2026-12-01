from __future__ import annotations

import base64
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 0
MAX_BODY = 64 * 1024
PROJECT: Path | None = None
JOBS: list[dict] = []
LOCK = threading.RLock()
QUEUE: list[str] = []
PROCESSES: dict[str, subprocess.Popen] = {}
CPU_PREVIOUS = None
GITHUB_API = "https://api.github.com"
EXPECTED_WORKFLOW_BLOB_SHA = "c005dd998e10dd27cbf935d7e57754bd55fb9855"

def json_bytes(value):
    return json.dumps(value).encode("utf-8")

def windows_memory():
    if os.name != "nt":
        return None
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    state = MEMORYSTATUSEX()
    state.dwLength = ctypes.sizeof(state)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        mib = 1024 * 1024
        return {"total_gb": round(state.ullTotalPhys / (1024 ** 3), 1),
                "available_gb": round(state.ullAvailPhys / (1024 ** 3), 1),
                "used_percent": int(state.dwMemoryLoad)}
    return None

def windows_battery():
    if os.name != "nt":
        return None
    class POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    value = POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(value)):
        return None
    if value.BatteryLifePercent == 255:
        return {"available": False}
    return {"available": True, "percent": int(value.BatteryLifePercent),
            "charging": value.ACLineStatus == 1}

def cpu_percent():
    global CPU_PREVIOUS
    if os.name != "nt":
        try:
            return None, "live CPU percentage sampling is Windows-only"
        except (AttributeError, OSError):
            return None, "not exposed"
    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]
    idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None, "not exposed"
    def ticks(item):
        return (item.dwHighDateTime << 32) + item.dwLowDateTime
    current = (ticks(idle), ticks(kernel), ticks(user))
    previous = CPU_PREVIOUS
    CPU_PREVIOUS = current
    if previous is None:
        return None, "sampling; refresh in a moment"
    total = (current[1] - previous[1]) + (current[2] - previous[2])
    idle_delta = current[0] - previous[0]
    if total <= 0:
        return None, "not available"
    return round(max(0, min(100, 100 * (total - idle_delta) / total))), "sampled over refresh interval"

def gpu_info():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"available": False, "note": "NVIDIA GPU details unavailable (nvidia-smi not found); other GPU types are not yet detected."}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        result = subprocess.run([exe, "--query-gpu=name,memory.total,memory.free,utilization.gpu",
                                 "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                timeout=3, creationflags=flags, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            return {"available": False, "note": "nvidia-smi could not read a GPU."}
        devices = []
        for row in result.stdout.strip().splitlines():
            parts = [item.strip() for item in row.split(",")]
            if len(parts) >= 4:
                devices.append({"name": parts[0], "memory_total_mb": int(parts[1]),
                                "memory_free_mb": int(parts[2]), "utilization_percent": int(parts[3])})
        return {"available": bool(devices), "devices": devices,
                "note": "NVIDIA details from nvidia-smi; other vendors may not be shown."}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {"available": False, "note": "GPU probe timed out or returned an unsupported response."}

def device_status():
    ram = windows_memory()
    usage, usage_note = cpu_percent()
    return {"platform": platform.platform(), "processor": platform.processor() or platform.machine(),
            "logical_threads": os.cpu_count(), "ram": ram, "cpu_usage": usage,
            "cpu_usage_note": usage_note, "gpu": gpu_info(), "battery": windows_battery(),
            "checked_at": time.strftime("%Y-%m-%d %H:%M:%S")}

def git_value(path, *args):
    git = shutil.which("git")
    if not git:
        return None
    try:
        result = subprocess.run([git, "-C", str(path), *args], capture_output=True, text=True,
                                timeout=4, check=False, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None

def find_repo(path):
    root = git_value(path, "rev-parse", "--show-toplevel")
    if not root:
        return None
    remote = git_value(Path(root), "remote", "get-url", "origin")
    if not remote:
        return {"root": root, "remote": None, "branch": git_value(Path(root), "branch", "--show-current")}
    match = re.search(r"github\.com[:/]([^/:\s]+/[^/:\s]+?)(?:\.git)?$", remote)
    return {"root": root, "remote": remote, "repo": match.group(1) if match else None,
            "branch": git_value(Path(root), "branch", "--show-current")}

def choose_project():
    try:
        import tkinter as tk
        from tkinter import filedialog
        window = tk.Tk()
        window.withdraw()
        window.attributes("-topmost", True)
        selected = filedialog.askdirectory(title="Choose a project folder")
        window.destroy()
        return Path(selected).resolve() if selected else None
    except Exception:
        return None

def python_executable(path):
    candidates = [path / ".venv" / "Scripts" / "python.exe", path / "venv" / "Scripts" / "python.exe",
                  path / ".venv" / "bin" / "python", path / "venv" / "bin" / "python"]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return sys.executable

def task_catalog(path):
    tasks = []
    package = path / "package.json"
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if package.exists() and npm:
        try:
            scripts = json.loads(package.read_text(encoding="utf-8")).get("scripts", {})
        except (OSError, json.JSONDecodeError):
            scripts = {}
        for task in ("build", "test"):
            if task in scripts:
                cmd = f"npm run {task}"
                tasks.append({"id": task, "label": task.capitalize(), "command": cmd,
                              "kind": "node", "npm": npm, "explanation": f"Runs the {task!r} script defined in package.json. The project script may change generated files."})
    py = python_executable(path)
    if any(path.glob("*.py")) or (path / "pyproject.toml").exists():
        tasks.append({"id": "build", "label": "Compile Python files", "command": "python -m compileall -q .",
                      "kind": "python-build", "python": py, "explanation": "Checks Python syntax; compileall may create __pycache__ files."})
    if (path / "tests").is_dir() and (path / "pyproject.toml").exists():
        try:
            probe = subprocess.run([py, "-m", "pytest", "--version"], capture_output=True, text=True,
                                   timeout=4, check=False,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if probe.returncode == 0:
                tasks.append({"id": "test", "label": "Run Python tests", "command": "python -m pytest",
                              "kind": "python-test", "python": py, "explanation": "Runs tests in the selected project's tests folder; test code may change files."})
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not tasks and (path / "go.mod").is_file() and (path / "go.sum").is_file():
        go = shutil.which("go")
        if go:
            for task in ("build", "test"):
                label = "Go build" if task == "build" else "Go tests"
                cmd = f"go {task} -mod=readonly ./..."
                note = "Uses the checked-in go.mod and go.sum without updating them."
                if task == "test":
                    note += " Test code will execute and can change project files."
                tasks.append({"id": task, "label": label, "command": cmd, "kind": "go",
                              "go": go, "explanation": note})
    unique = {}
    for task in tasks:
        unique.setdefault(task["id"], task)
    return list(unique.values())

def cloud_task_support(path, task):
    if task["kind"] == "node":
        return (path / "package-lock.json").is_file()
    if task["kind"] == "python-build":
        return any((path / name).is_file() for name in ("pyproject.toml", "requirements.txt", "agent.py"))
    if task["kind"] == "python-test":
        return (path / "tests").is_dir()
    return False

def project_info():
    path = PROJECT
    if not path or not path.exists():
        return {"selected": False, "message": "Choose a folder to see supported tasks."}
    repo = find_repo(path)
    tasks = []
    for task in task_catalog(path):
        supported = cloud_task_support(path, task)
        tasks.append({"id": task["id"], "label": task["label"], "command": task["command"],
                      "explanation": task["explanation"], "cloud_supported": supported,
                      "cloud_note": "" if supported else "This task is local-only in the current CloudPilot workflow."})
    return {"selected": True, "path": str(path), "repo": repo, "tasks": tasks}

def job_snapshot():
    with LOCK:
        return [{k: v for k, v in job.items() if k != "_command"} for job in JOBS]

def command_for(task, path):
    record = next((item for item in task_catalog(path) if item["id"] == task), None)
    if not record:
        return None
    if record["kind"] == "node":
        if os.name == "nt" and record["npm"].lower().endswith((".cmd", ".bat")):
            return ["cmd.exe", "/d", "/s", "/c", f'""{record["npm"]}" run {task}"']
        return [record["npm"], "run", task]
    if record["kind"] == "python-build":
        return [record["python"], "-m", "compileall", "-q", "."]
    if record["kind"] == "python-test":
        return [record["python"], "-m", "pytest"]
    if record["kind"] == "go":
        return [record["go"], task, "-mod=readonly", "./..."]
    return None

def queue_worker():
    while True:
        with LOCK:
            job_id = QUEUE.pop(0) if QUEUE else None
            job = next((item for item in JOBS if item["id"] == job_id), None) if job_id else None
            if job:
                job["status"] = "running"
                job["started_at"] = time.time()
                path = Path(job["project_path"])
                command = command_for(job["task"], path)
        if not job:
            time.sleep(0.2)
            continue
        if not command:
            with LOCK:
                job["status"] = "failed"
                job["output"] = "This task is no longer available for the selected project."
            continue
        try:
            process = subprocess.Popen(command, cwd=str(path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, bufsize=1, shell=False,
                                       creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
            with LOCK:
                PROCESSES[job_id] = process
                job["pid"] = process.pid
            for line in iter(process.stdout.readline, ""):
                with LOCK:
                    job["output"] = (job.get("output", "") + line)[-16000:]
            code = process.wait()
            with LOCK:
                if job.get("status") != "stopped":
                    job["status"] = "finished" if code == 0 else "failed"
                job["exit_code"] = code
                job["finished_at"] = time.time()
                PROCESSES.pop(job_id, None)
        except OSError as error:
            with LOCK:
                job["status"] = "failed"
                job["output"] = str(error)
                job["finished_at"] = time.time()

threading.Thread(target=queue_worker, daemon=True).start()

def github_token():
    token = os.environ.get("CLOUDPILOT_GITHUB_TOKEN")
    if token:
        return token.strip()
    gh = shutil.which("gh")
    if gh:
        try:
            result = subprocess.run([gh, "auth", "token", "--hostname", "github.com"],
                                    capture_output=True, text=True, timeout=5, check=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if result.returncode == 0:
                return result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None

def github_request(method, path, payload=None):
    token = github_token()
    if not token:
        raise RuntimeError("GitHub CLI sign-in was not found. Install GitHub CLI and sign in locally, or set CLOUDPILOT_GITHUB_TOKEN in your environment.")
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(GITHUB_API + path, data=body, method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CloudPilot"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"GitHub returned {error.code}: {detail or error.reason}") from error
    except urllib.error.URLError as error:
        raise RuntimeError("Could not reach GitHub: " + str(error.reason)) from error

def github_project():
    if not PROJECT:
        raise RuntimeError("Choose a GitHub project folder first.")
    repo_info = find_repo(PROJECT)
    if not repo_info or not repo_info.get("repo"):
        raise RuntimeError("The selected folder must have a GitHub origin remote.")
    repo = github_request("GET", "/repos/" + repo_info["repo"])
    if repo.get("private"):
        raise RuntimeError("Cloud dispatch is disabled for private repositories in free-only mode. This app cannot guarantee that their runner use stays within a free allowance.")
    return repo_info, repo

def cloud_info():
    if not PROJECT:
        return {"available": False, "message": "Choose a project folder first."}
    try:
        repo_info, repo = github_project()
        token = github_token()
        if not token:
            return {"available": False, "message": "Install GitHub CLI and sign in to use cloud jobs."}
        path = ".github/workflows/cloudpilot.yml"
        branch = repo_info.get("branch") or repo.get("default_branch")
        ref_query = urllib.parse.urlencode({"ref": branch})
        file = github_request("GET", f"/repos/{repo['full_name']}/contents/{path}?{ref_query}")
        workflow_text = base64.b64decode(file.get("content", "")).decode("utf-8", "replace")
        safe = (file.get("sha") == EXPECTED_WORKFLOW_BLOB_SHA and "name: CloudPilot free jobs" in workflow_text
                and "workflow_dispatch:" in workflow_text and "runs-on: ubuntu-latest" in workflow_text
                and "contents: read" in workflow_text)
        if not safe:
            return {"available": False, "message": "The repository workflow does not match CloudPilot's standard-runner workflow. Review the workflow before enabling cloud runs."}
        return {"available": True, "repo": repo["full_name"], "branch": branch,
                "visibility": "public", "workflow": path,
                "message": "Public repository on a standard GitHub-hosted runner. The current branch's code will be checked out by the workflow."}
    except Exception as error:
        return {"available": False, "message": str(error)}

def dispatch_cloud(task, approved, reason=None):
    if not approved:
        raise RuntimeError("Cloud dispatch requires your confirmation for this run.")
    if task not in ("build", "test"):
        raise RuntimeError("Only the build and test workflow choices are allowed.")
    if not PROJECT or not PROJECT.is_dir():
        raise RuntimeError("Choose a project folder first.")
    record = next((item for item in task_catalog(PROJECT) if item["id"] == task), None)
    if not record or not cloud_task_support(PROJECT, record):
        raise RuntimeError("This task is not supported by the current CloudPilot cloud workflow. Run it locally or use the manual provider links.")
    repo_info, repo = github_project()
    workflow_path = ".github/workflows/cloudpilot.yml"
    branch = repo_info.get("branch") or repo.get("default_branch")
    with LOCK:
        duplicate = next((item for item in JOBS if item.get("mode") == "github-actions"
                          and item.get("repository") == repo["full_name"] and item.get("branch") == branch
                          and item.get("task") == task and item.get("status") in ("queued", "requested", "in_progress")), None)
    if duplicate:
        raise RuntimeError("This same cloud task is already queued or running. Check Activity or GitHub Actions before trying again.")
    ref_query = urllib.parse.urlencode({"ref": branch})
    file = github_request("GET", f"/repos/{repo['full_name']}/contents/{workflow_path}?{ref_query}")
    workflow_text = base64.b64decode(file.get("content", "")).decode("utf-8", "replace")
    if not (file.get("sha") == EXPECTED_WORKFLOW_BLOB_SHA and "name: CloudPilot free jobs" in workflow_text
            and "workflow_dispatch:" in workflow_text and "runs-on: ubuntu-latest" in workflow_text
            and "contents: read" in workflow_text):
        raise RuntimeError("CloudPilot's reviewed workflow is missing or changed; refusing to dispatch.")
    github_request("POST", f"/repos/{repo['full_name']}/actions/workflows/cloudpilot.yml/dispatches",
                   {"ref": branch, "inputs": {"task": task}})
    reason = reason[:300] if isinstance(reason, str) else "You chose GitHub Actions after reviewing the public workflow."
    job = {"id": uuid.uuid4().hex[:10], "task": task, "task_label": record["label"],
           "mode": "github-actions", "status": "queued", "project_path": str(PROJECT),
           "repository": repo["full_name"], "branch": branch,
           "workflow": "CloudPilot free jobs",
           "command": "GitHub Actions workflow: .github/workflows/cloudpilot.yml",
           "placement_reason": reason,
           "job_limits": "Public repository only · standard ubuntu-latest runner · 15-minute timeout · checks out the selected pushed branch only; uncommitted local files are not uploaded.",
           "output": "Dispatched to GitHub Actions. Check Activity or GitHub Actions before retrying if status takes time to appear.",
           "created_at": time.time()}
    with LOCK:
        JOBS.insert(0, job)
    return {k: v for k, v in job.items() if k != "_command"}
class Handler(BaseHTTPRequestHandler):
    server_version = "CloudPilotLocal/1.0"

    def log_message(self, fmt, *args):
        print("CloudPilot:", fmt % args)

    def valid_origin(self):
        host = self.headers.get("Host", "")
        if host not in (f"{HOST}:{PORT}", f"localhost:{PORT}"):
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")

    def send_json(self, value, status=200):
        data = json_bytes(value)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.valid_origin():
            self.send_error(403)
            return
        route = urllib.parse.urlparse(self.path)
        if route.path == "/api/status":
            self.send_json(device_status())
        elif route.path == "/api/project":
            self.send_json(project_info())
        elif route.path == "/api/jobs":
            self.send_json({"jobs": job_snapshot()})
        elif route.path == "/api/github":
            self.send_json(cloud_info())
        elif route.path.startswith("/api/github/runs/"):
            self.github_runs(urllib.parse.unquote(route.path.rsplit("/", 1)[-1]))
        else:
            self.serve_static(route.path)

    def do_POST(self):
        if not self.valid_origin():
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > MAX_BODY:
                self.send_json({"error": "Request too large."}, 413)
                return
            payload = json.loads(self.rfile.read(size) or b"{}")
            route = urllib.parse.urlparse(self.path).path
            if route == "/api/select-project":
                selected = choose_project()
                if selected:
                    global PROJECT
                    PROJECT = selected
                self.send_json(project_info())
            elif route == "/api/jobs":
                if payload.get("mode") == "local":
                    self.start_local(payload)
                elif payload.get("mode") == "github-actions":
                    job = dispatch_cloud(payload.get("task"), payload.get("approved") is True, payload.get("reason"))
                    self.send_json({"job": job}, 202)
                else:
                    self.send_json({"error": "Unknown job mode."}, 400)
            elif route.startswith("/api/jobs/") and route.endswith("/stop"):
                self.stop_job(route.split("/")[-2])
            else:
                self.send_json({"error": "Unknown endpoint."}, 404)
        except Exception as error:
            self.send_json({"error": str(error)}, 400)

    def start_local(self, payload):
        if payload.get("approved") is not True:
            self.send_json({"error": "Starting a local job requires your confirmation."}, 400)
            return
        task = payload.get("task")
        if not PROJECT or not PROJECT.is_dir():
            self.send_json({"error": "Choose a project folder first."}, 400)
            return
        command = command_for(task, PROJECT)
        if not command:
            self.send_json({"error": "That task is not in the supported task list for this project."}, 400)
            return
        record = next(item for item in task_catalog(PROJECT) if item["id"] == task)
        reason = payload.get("reason") if isinstance(payload.get("reason"), str) else "You chose to run this task on your laptop."
        reason = reason[:300]
        job = {"id": uuid.uuid4().hex[:10], "task": task, "task_label": record["label"],
               "mode": "local", "status": "waiting", "project_path": str(PROJECT),
               "command": record["command"], "placement_reason": reason,
               "job_limits": "Runs on this laptop. The approved project task may create or update build/test outputs; CloudPilot does not clean up project files.",
               "output": "", "created_at": time.time()}
        with LOCK:
            duplicate = next((item for item in JOBS if item.get("mode") == "local" and item.get("task") == task
                              and item.get("project_path") == str(PROJECT)
                              and item.get("status") in ("waiting", "running")), None)
            if duplicate:
                self.send_json({"error": "This same task is already waiting or running for the selected project. Check Activity before starting another copy."}, 409)
                return
            JOBS.insert(0, job)
            QUEUE.append(job["id"])
        self.send_json({"job": {k: v for k, v in job.items() if k != "_command"}}, 202)

    def stop_job(self, job_id):
        with LOCK:
            job = next((item for item in JOBS if item["id"] == job_id), None)
            if not job:
                self.send_json({"error": "Job not found."}, 404)
                return
            if job["status"] == "waiting":
                job["status"] = "stopped"
                if job_id in QUEUE:
                    QUEUE.remove(job_id)
                self.send_json({"job": job_snapshot()[0]})
                return
            if job.get("mode") == "github-actions":
                if not job.get("run_id"):
                    self.send_json({"error": "GitHub has not returned a run ID yet. Refresh in a few seconds and try again."}, 400)
                    return
                remote = job.get("repository", "")
                run_id = job["run_id"]
                job["status"] = "cancel_requested"
                process = None
            else:
                process = PROCESSES.get(job_id)
                if not process:
                    self.send_json({"error": "This job is not running locally."}, 400)
                    return
                job["status"] = "stopped"
        try:
            if job.get("mode") == "github-actions":
                github_request("POST", f"/repos/{remote}/actions/runs/{run_id}/cancel")
                with LOCK:
                    job["status"] = "cancel_requested"
                self.send_json({"job": next((j for j in job_snapshot() if j["id"] == job_id), {})})
                return
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, timeout=5, check=False,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                process.terminate()
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
        self.send_json({"job": next((j for j in job_snapshot() if j["id"] == job_id), {})})

    def github_runs(self, job_id):
        try:
            job = next((item for item in job_snapshot() if item["id"] == job_id and item["mode"] == "github-actions"), None)
            if not job:
                self.send_json({"error": "Cloud job not found."}, 404)
                return
            info = cloud_info()
            if not info.get("available"):
                self.send_json({"error": info.get("message")}, 400)
                return
            repo = urllib.parse.quote(job["repository"], safe="/")
            data = github_request("GET", f"/repos/{repo}/actions/workflows/cloudpilot.yml/runs?per_page=10")
            run = next((item for item in data.get("workflow_runs", [])
                        if item.get("event") == "workflow_dispatch" and item.get("head_branch") == job["branch"]
                        and item.get("created_at", "") >= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job["created_at"] - 30))), None)
            if run:
                with LOCK:
                    target = next((item for item in JOBS if item["id"] == job_id), None)
                    if target:
                        target["status"] = run.get("status") if run.get("status") != "completed" else run.get("conclusion", "completed")
                        target["run_url"] = run.get("html_url")
                        target["run_id"] = run.get("id")
                        target["output"] = "GitHub Actions status: " + str(target["status"])
                self.send_json({"job": next(item for item in job_snapshot() if item["id"] == job_id)})
            else:
                self.send_json({"job": job})
        except Exception as error:
            self.send_json({"error": str(error)}, 400)

    def serve_static(self, route):
        rel = "index.html" if route in ("", "/") else route.lstrip("/")
        allowed = {"index.html", "app.js", "styles.css", "docs/PROVIDER_RESEARCH.md"}
        if rel not in allowed:
            self.send_error(404)
            return
        file = (ROOT / rel).resolve()
        if ROOT not in file.parents or not file.is_file():
            self.send_error(404)
            return
        data = file.read_bytes()
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".md": "text/markdown; charset=utf-8"}
        self.send_response(200)
        self.send_header("Content-Type", types.get(file.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

if __name__ == "__main__":
    PROJECT = ROOT
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
        PORT = server.server_address[1]
        print(f"CloudPilot is starting at http://{HOST}:{PORT}")
        print("Local-only control server. Keep this window open while using the app.")
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}/")).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCloudPilot stopped.")
