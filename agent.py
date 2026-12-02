from __future__ import annotations

import base64
import ctypes
import json
import hashlib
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
from datetime import datetime, timedelta

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 0
MAX_BODY = 64 * 1024
PROJECT: Path | None = None
PROJECT_CHOSEN = False
JOBS: list[dict] = []
LOCK = threading.RLock()
QUEUE: list[str] = []
PROCESSES: dict[str, subprocess.Popen] = {}
CPU_PREVIOUS = None
APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "CloudPilot"
PLAN_FILE = APP_DATA_DIR / "day-plan.json"
JOB_APPROVALS_FILE = APP_DATA_DIR / "job-approvals.json"
JOB_APPROVALS_LOCK = threading.RLock()
PLAN_LOCK = threading.RLock()
DAY_PLAN: dict = {}
PLAN_RUNTIME = {"status": "off", "message": "Automatic plan is off.", "last_cloud_check": 0.0}
GPU_CAPACITY_LOCK = threading.Lock()
GPU_CAPACITY_CACHE = {"checked_at": 0.0, "data": None}
GPU_DEVICE_CACHE = {"checked_at": 0.0, "names": []}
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

def parse_windows_gpu_names(output):
    """Parse names returned by PowerShell's Win32_VideoController query."""
    try:
        value = json.loads(output)
    except (TypeError, json.JSONDecodeError):
        value = output
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    names = []
    for item in value:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = str(item.get("Name") or "").strip()
        else:
            name = ""
        if name and name not in names:
            names.append(name)
    return names

def windows_gpu_names():
    """Get Windows display adapter names; this does not report live GPU load or VRAM."""
    if os.name != "nt":
        return []
    now = time.time()
    cached = GPU_DEVICE_CACHE
    if now - cached.get("checked_at", 0) < 300:
        return list(cached.get("names") or [])
    executable = shutil.which("powershell.exe") or shutil.which("powershell")
    if not executable:
        names = []
    else:
        command = ("$ErrorActionPreference='SilentlyContinue'; "
                   "Get-CimInstance -ClassName Win32_VideoController | "
                   "Select-Object -ExpandProperty Name | ConvertTo-Json -Compress")
        try:
            result = subprocess.run([executable, "-NoProfile", "-NonInteractive", "-Command", command],
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    timeout=5, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
            names = parse_windows_gpu_names(result.stdout) if result.returncode == 0 else []
        except (OSError, subprocess.TimeoutExpired):
            names = []
    GPU_DEVICE_CACHE.update({"checked_at": now, "names": names})
    return list(names)

def gpu_info():
    exe = shutil.which("nvidia-smi")
    if not exe:
        names = windows_gpu_names()
        if names:
            return {"available": True, "devices": [{"name": name} for name in names],
                    "note": "Windows detected the display adapter name. GPU memory, load, temperature, and compute runtime are unavailable without a supported vendor tool."}
        return {"available": False, "devices": [],
                "note": "No supported GPU details are available. Windows adapter detection or NVIDIA nvidia-smi may be unavailable."}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        result = subprocess.run([exe, "--query-gpu=name,memory.total,memory.free,utilization.gpu,temperature.gpu",
                                 "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                timeout=3, creationflags=flags, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            names = windows_gpu_names()
            if names:
                return {"available": True, "devices": [{"name": name} for name in names],
                        "note": "Windows detected the display adapter name, but nvidia-smi could not report live NVIDIA details."}
            return {"available": False, "devices": [], "note": "nvidia-smi could not read a GPU."}
        devices = []
        for row in result.stdout.strip().splitlines():
            parts = [item.strip() for item in row.split(",")]
            if len(parts) >= 4:
                device = {"name": parts[0], "memory_total_mb": int(parts[1]),
                          "memory_free_mb": int(parts[2]), "utilization_percent": int(parts[3])}
                if len(parts) >= 5 and parts[4].isdigit():
                    device["temperature_c"] = int(parts[4])
                devices.append(device)
        return {"available": bool(devices), "devices": devices,
                "note": "NVIDIA details from nvidia-smi; other vendors may not be shown. nvidia-smi is the detected NVIDIA telemetry tool, not proof that a particular AI runtime is installed."}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        names = windows_gpu_names()
        if names:
            return {"available": True, "devices": [{"name": name} for name in names],
                    "note": "Windows detected the display adapter name, but NVIDIA telemetry timed out or was unsupported."}
        return {"available": False, "devices": [], "note": "GPU probe timed out or returned an unsupported response."}

def parse_hf_zero_gpu_quota(output):
    """Parse the official `hf spaces zero-gpu quota --format json` output."""
    try:
        start, end = output.find("{"), output.rfind("}")
        if start < 0 or end < start:
            return None
        payload = json.loads(output[start:end + 1])
        remaining = float(payload.get("remaining"))
        base = float(payload.get("base"))
        if remaining < 0 or base <= 0:
            return None
        reset = payload.get("resets_at")
        return {"remaining_seconds": int(remaining), "base_seconds": int(base),
                "resets_at": str(reset) if reset else None}
    except (TypeError, ValueError, json.JSONDecodeError):
        return None

def published_gpu_capacity(hf):
    return [
        {"id": "kaggle", "name": "Kaggle Notebooks", "status": "manual",
         "published_weekly_gpu_hours": 30, "average_daily_gpu_hours": round(30 / 7, 2),
         "session_gpu_hours": 9, "remaining_gpu_hours": None,
         "reset": "Weekly, Saturday 00:00 UTC per official GPU tips; availability and floating quota can vary.",
         "message": "Planning estimate only: up to 30 GPU hours/week is not a guaranteed daily allowance. Check actual quota and queue in your Kaggle account. No automatic CloudPilot dispatch."},
        {"id": "huggingface", "name": "Hugging Face ZeroGPU", "status": hf["status"],
         "published_daily_gpu_minutes": 5, "remaining_seconds": hf.get("remaining_seconds"),
         "base_seconds": hf.get("base_seconds", 300), "resets_at": hf.get("resets_at"),
         "message": hf["label"] + " Free-account allowance is 5 GPU minutes per rolling 24 hours; only compatible hosted Gradio Spaces can use it, not arbitrary project code."},
        {"id": "colab", "name": "Google Colab", "status": "manual",
         "remaining_gpu_hours": None, "session_max_hours": 12,
         "reset": "No fixed free GPU quota or daily reset is guaranteed; capacity and limits vary.",
         "message": "Manual notebook only. No supported free-tier general job-dispatch API."}
    ]

def gpu_capacity_snapshot(force=False):
    now = time.time()
    with GPU_CAPACITY_LOCK:
        cached = GPU_CAPACITY_CACHE.get("data")
        if cached and not force and now - GPU_CAPACITY_CACHE.get("checked_at", 0) < 300:
            return cached
    hf = {"status": "not_configured", "label": "Sign in with the official Hugging Face CLI to read your account quota.",
          "remaining_seconds": None, "base_seconds": 300, "resets_at": None}
    executable = shutil.which("hf")
    if executable:
        try:
            result = subprocess.run([executable, "spaces", "zero-gpu", "quota", "--format", "json"],
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, check=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            quota = parse_hf_zero_gpu_quota(result.stdout) if result.returncode == 0 else None
            if quota:
                hf = {"status": "connected", "label": "Live remaining quota from your signed-in Hugging Face account.",
                      **quota}
            else:
                hf = {"status": "needs_setup", "label": "The hf CLI is installed, but the quota could not be read. Sign in and grant the required quota-read permission if you want this check."}
        except (OSError, subprocess.TimeoutExpired):
            hf = {"status": "error", "label": "The Hugging Face quota check timed out or could not start."}
    result = {"checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
              "providers": published_gpu_capacity(hf),
              "execution": {"automatic_gpu_jobs": False,
                            "reason": "No currently verified provider supports CloudPilot's general project jobs with reliable quota checks, safe file controls, and remote stop for an active run."}}
    with GPU_CAPACITY_LOCK:
        GPU_CAPACITY_CACHE.update({"checked_at": now, "data": result})
    return result

def device_status(project_path=None):
    ram = windows_memory()
    usage, usage_note = cpu_percent()
    target = Path(project_path) if project_path else PROJECT or ROOT
    try:
        disk_free_gb = round(shutil.disk_usage(target).free / (1024 ** 3), 1)
        disk_note = "Free space on the selected project drive"
    except OSError:
        disk_free_gb = None
        disk_note = "Free disk space unavailable"
    return {"platform": platform.platform(), "processor": platform.processor() or platform.machine(),
            "logical_threads": os.cpu_count(), "ram": ram, "cpu_usage": usage,
            "cpu_usage_note": usage_note, "gpu": gpu_info(), "battery": windows_battery(),
            "disk_available_gb": disk_free_gb, "disk_note": disk_note,
            "cpu_temperature_c": None, "cpu_temperature_note": "CPU temperature is not exposed by the current supported Windows sensor method.",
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
    if not PROJECT_CHOSEN or not path or not path.exists():
        return {"selected": False, "message": "Choose a project folder to begin. The companion will not use the app folder as your project automatically."}
    repo = find_repo(path)
    tasks = []
    branch = (repo or {}).get("branch") or ""
    repository = (repo or {}).get("repo") or ""
    for task in task_catalog(path):
        supported = cloud_task_support(path, task)
        local_scope = job_approval_scope(path, task, "local")
        reconcile_job_approval_scope(local_scope)
        saved = {"local": has_job_approval(local_scope)}
        if repository:
            cloud_scope = job_approval_scope(path, task, "github-actions", repository, branch)
            reconcile_job_approval_scope(cloud_scope)
            saved["github-actions"] = has_job_approval(cloud_scope)
        else:
            forget_job_approvals(path, task["id"], mode="github-actions")
        tasks.append({"id": task["id"], "label": task["label"], "command": task["command"],
                      "explanation": task["explanation"], "cloud_supported": supported,
                      "saved_approval_modes": saved,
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

def github_project(project_path=None):
    path = Path(project_path).resolve() if project_path else PROJECT
    if not path or (project_path is None and not PROJECT_CHOSEN):
        raise RuntimeError("Choose a GitHub project folder first.")
    repo_info = find_repo(path)
    if not repo_info or not repo_info.get("repo"):
        raise RuntimeError("The selected folder must have a GitHub origin remote.")
    repo = github_request("GET", "/repos/" + repo_info["repo"])
    if repo.get("private"):
        raise RuntimeError("Cloud dispatch is disabled for private repositories in free-only mode. This app cannot guarantee that their runner use stays within a free allowance.")
    return repo_info, repo

def cloud_info(project_path=None):
    path = Path(project_path).resolve() if project_path else PROJECT
    if not path:
        return {"available": False, "message": "Choose a project folder first."}
    try:
        repo_info, repo = github_project(path)
        token = github_token()
        if not token:
            return {"available": False, "message": "Install GitHub CLI and sign in to use cloud jobs."}
        workflow_path = ".github/workflows/cloudpilot.yml"
        branch = repo_info.get("branch") or repo.get("default_branch")
        ref_query = urllib.parse.urlencode({"ref": branch})
        file = github_request("GET", f"/repos/{repo['full_name']}/contents/{workflow_path}?{ref_query}")
        workflow_text = base64.b64decode(file.get("content", "")).decode("utf-8", "replace")
        safe = (file.get("sha") == EXPECTED_WORKFLOW_BLOB_SHA and "name: CloudPilot free jobs" in workflow_text
                and "workflow_dispatch:" in workflow_text and "runs-on: ubuntu-latest" in workflow_text
                and "contents: read" in workflow_text)
        if not safe:
            return {"available": False, "message": "The repository workflow does not match CloudPilot's standard-runner workflow. Review the workflow before enabling cloud runs."}
        return {"available": True, "repo": repo["full_name"], "branch": branch,
                "visibility": "public", "workflow": workflow_path,
                "message": "Public repository on a standard GitHub-hosted runner. The current branch's code will be checked out by the workflow."}
    except Exception as error:
        return {"available": False, "message": str(error)}

def dispatch_cloud(task, approved, reason=None, project_path=None, expected_repo=None, expected_branch=None, remember=False, saved_approval=False):
    if not approved:
        raise RuntimeError("Cloud dispatch requires your confirmation for this run.")
    if task not in ("build", "test"):
        raise RuntimeError("Only the build and test workflow choices are allowed.")
    if project_path is None and not PROJECT_CHOSEN:
        raise RuntimeError("Choose a project folder first.")
    path = Path(project_path).resolve() if project_path else PROJECT
    if not path or not path.is_dir():
        raise RuntimeError("Choose a project folder first.")
    record = next((item for item in task_catalog(path) if item["id"] == task), None)
    if not record or not cloud_task_support(path, record):
        raise RuntimeError("This task is not supported by the current CloudPilot cloud workflow. Run it locally or use the manual provider links.")
    repo_info, repo = github_project(path)
    workflow_path = ".github/workflows/cloudpilot.yml"
    branch = repo_info.get("branch") or repo.get("default_branch")
    if expected_repo and repo["full_name"] != expected_repo:
        raise RuntimeError("The public repository changed since this automatic plan was approved.")
    if expected_branch and branch != expected_branch:
        raise RuntimeError("The selected branch changed since this automatic plan was approved.")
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
    cloud_scope = job_approval_scope(path, record, "github-actions", repo["full_name"], branch)
    if saved_approval and not has_job_approval(cloud_scope):
        raise RuntimeError("The saved approval no longer matches this repository, branch, or workflow. Review it again before running.")
    if remember:
        remember_job_approval(job_approval_scope(path, record, "github-actions", repo["full_name"], branch))
    github_request("POST", f"/repos/{repo['full_name']}/actions/workflows/cloudpilot.yml/dispatches",
                   {"ref": branch, "inputs": {"task": task}})
    reason = reason[:300] if isinstance(reason, str) else "You chose GitHub Actions after reviewing the public workflow."
    job = {"id": uuid.uuid4().hex[:10], "task": task, "task_label": record["label"],
           "mode": "github-actions", "status": "queued", "project_path": str(path),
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
def load_day_plan():
    try:
        data = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") not in (1, 2):
            return {}
        if data.get("version") == 1:
            # Old approvals did not bind consent to the task/project/provider. Require
            # the owner to review and approve the migrated plan again.
            data.update({"version": 2, "enabled": False, "auto_approved": False,
                         "cloud_approved": False, "approval_scope": None,
                         "cloud_approval_scope": None, "priority": "normal",
                         "estimated_minutes": 30, "fallback": "wait"})
        return data
    except (OSError, json.JSONDecodeError):
        return {}

def write_day_plan(plan):
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp = PLAN_FILE.with_name("day-plan.tmp")
    temp.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    os.replace(temp, PLAN_FILE)

def plan_approval_scope(project_path, task, provider, repo="", branch=""):
    return [str(Path(project_path).resolve()), str(task or ""), str(provider or "local"),
            str(repo or ""), str(branch or "")]

def plan_provider(fallback):
    return "github-actions" if fallback == "github-actions" else "local"

def job_approval_scope(project_path, record, mode, repository="", branch=""):
    if mode not in ("local", "github-actions"):
        raise ValueError("Unsupported job approval destination.")
    cloud = mode == "github-actions"
    path = Path(project_path).resolve()
    config_files = {
        "node": ("package.json", "package-lock.json"),
        "python-build": ("pyproject.toml", "requirements.txt"),
        "python-test": ("pyproject.toml", "requirements.txt", "pytest.ini"),
        "go": ("go.mod", "go.sum"),
    }.get(record.get("kind"), ())
    fingerprint = hashlib.sha256()
    for name in config_files:
        fingerprint.update(name.encode("utf-8") + b"\\0")
        try:
            config_path = path / name
            stat = config_path.stat()
            fingerprint.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode("ascii"))
            if name != "package-lock.json" and name != "go.sum":
                with config_path.open("rb") as source:
                    for chunk in iter(lambda: source.read(65536), b""):
                        fingerprint.update(chunk)
        except FileNotFoundError:
            fingerprint.update(b"<missing>")
        except OSError:
            fingerprint.update(b"<unreadable>")
    return [str(path), str(record.get("id") or ""),
            str(record.get("kind") or ""), str(record.get("command") or ""),
            fingerprint.hexdigest(), mode, str(repository or "") if cloud else "",
            str(branch or "") if cloud else "", EXPECTED_WORKFLOW_BLOB_SHA if cloud else ""]

def read_job_approval_scopes(file_path=None):
    target = Path(file_path or JOB_APPROVALS_FILE)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        scopes = data.get("scopes") if isinstance(data, dict) and data.get("version") == 1 else []
        return [scope for scope in scopes if isinstance(scope, list) and len(scope) == 9]
    except (OSError, json.JSONDecodeError):
        return []

def has_job_approval(scope, file_path=None):
    with JOB_APPROVALS_LOCK:
        return scope in read_job_approval_scopes(file_path)

def remember_job_approval(scope, file_path=None):
    target = Path(file_path or JOB_APPROVALS_FILE)
    with JOB_APPROVALS_LOCK:
        scopes = read_job_approval_scopes(target)
        if scope not in scopes:
            scopes.append(scope)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + ".tmp")
        temp.write_text(json.dumps({"version": 1, "scopes": scopes}, indent=2), encoding="utf-8")
        os.replace(temp, target)

def forget_job_approvals(project_path, task_id, file_path=None, mode=None):
    target = Path(file_path or JOB_APPROVALS_FILE)
    project = str(Path(project_path).resolve())
    with JOB_APPROVALS_LOCK:
        scopes = read_job_approval_scopes(target)
        kept = [scope for scope in scopes if not (scope[0] == project and scope[1] == str(task_id)
                                              and (mode is None or scope[5] == mode))]
        if kept != scopes:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".tmp")
            temp.write_text(json.dumps({"version": 1, "scopes": kept}, indent=2), encoding="utf-8")
            os.replace(temp, target)
        return len(scopes) - len(kept)

def reconcile_job_approval_scope(scope, file_path=None):
    """Revoke an old approval for the same task and destination when its scope changed."""
    target = Path(file_path or JOB_APPROVALS_FILE)
    with JOB_APPROVALS_LOCK:
        scopes = read_job_approval_scopes(target)
        kept = [saved for saved in scopes
                if not (saved[0] == scope[0] and saved[1] == scope[1]
                        and saved[5] == scope[5] and saved != scope)]
        if kept != scopes:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".tmp")
            temp.write_text(json.dumps({"version": 1, "scopes": kept}, indent=2), encoding="utf-8")
            os.replace(temp, target)
        return len(scopes) - len(kept)


def priority_rank(priority):
    return {"high": 0, "normal": 1, "low": 2}.get(priority, 1)

def priority_insertion_index(priority, waiting_priorities):
    rank = priority_rank(priority)
    for index, queued_priority in enumerate(waiting_priorities):
        if rank < priority_rank(queued_priority):
            return index
    return len(waiting_priorities)

def queue_local_job(job_id):
    job = next((item for item in JOBS if item.get("id") == job_id), None)
    if not job:
        return
    waiting = [next((item for item in JOBS if item.get("id") == queued_id), {})
               for queued_id in QUEUE]
    index = priority_insertion_index(job.get("priority", "normal"),
                                     [item.get("priority", "normal") for item in waiting])
    QUEUE.insert(index, job_id)

def valid_hhmm(value):
    return isinstance(value, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) is not None

def plan_window_open(plan, now):
    if not plan.get("enabled") or now.weekday() not in plan.get("days", []):
        return False
    current = now.strftime("%H:%M")
    return plan.get("start_time", "") <= current < plan.get("end_time", "")

def local_plan_readiness(plan, status):
    cpu = status.get("cpu_usage")
    ram = status.get("ram") or {}
    disk = status.get("disk_available_gb")
    battery = status.get("battery") or {}
    if cpu is None:
        return False, "Waiting for a reliable CPU sample."
    if cpu > plan["max_cpu_pct"]:
        return False, f"CPU load is {cpu}%, above your {plan['max_cpu_pct']}% limit."
    available_ram = ram.get("available_gb")
    if available_ram is None:
        return False, "Available RAM could not be measured."
    if available_ram < plan["min_ram_gb"]:
        return False, f"Only {available_ram} GB RAM is available; your plan requires {plan['min_ram_gb']} GB."
    if disk is None:
        return False, "Free space on the selected drive could not be measured."
    if disk < plan["min_disk_gb"]:
        return False, f"Only {disk} GB is free on the project drive; your plan requires {plan['min_disk_gb']} GB."
    if plan.get("require_ac") and not battery.get("charging"):
        return False, "Waiting for the laptop to be plugged into power."
    return True, "Laptop is within your saved CPU, RAM, disk, and power limits."

def next_plan_time(plan, now=None):
    now = now or datetime.now().astimezone()
    if not plan or not plan.get("enabled"):
        return None
    days = set(plan.get("days", []))
    for offset in range(8):
        candidate = now + timedelta(days=offset)
        if candidate.weekday() not in days:
            continue
        scheduled = candidate.replace(hour=int(plan["start_time"][:2]),
                                      minute=int(plan["start_time"][3:]), second=0, microsecond=0)
        if scheduled > now:
            return scheduled.isoformat()
    return None

def plan_snapshot():
    with PLAN_LOCK:
        plan = dict(DAY_PLAN)
        runtime = dict(PLAN_RUNTIME)
    runtime["next_run"] = next_plan_time(plan)
    runtime["enabled"] = bool(plan.get("enabled"))
    if plan.get("last_attempt_date") == datetime.now().astimezone().date().isoformat():
        job = next((item for item in job_snapshot() if item.get("id") == plan.get("last_job_id")), None)
        if job:
            runtime["message"] = "Today’s scheduled run is " + str(job.get("status", "in progress")) + ". Check Activity for details."
            runtime["status"] = job.get("status", "running")
        elif plan.get("last_error"):
            runtime["message"] = "The automatic cloud request had an unclear result. Check GitHub Actions before retrying; no automatic retry will run today."
            runtime["status"] = "needs_attention"
        elif plan.get("last_attempt_status") in ("skipped", "missed"):
            runtime["message"] = plan.get("last_attempt_message") or "Today's automatic run was skipped."
            runtime["status"] = plan.get("last_attempt_status")
        else:
            runtime["message"] = "A scheduled run was already attempted today. No automatic duplicate will start; check Activity or GitHub Actions."
            runtime["status"] = "already_attempted"
    runtime["task_label"] = plan.get("task_label")
    runtime["start_time"] = plan.get("start_time")
    runtime["end_time"] = plan.get("end_time")
    return {"plan": plan, "runtime": runtime,
            "storage": "Saved only on this computer; no credentials are stored in the plan file."}

def save_day_plan(payload):
    if not PROJECT_CHOSEN or not PROJECT or not PROJECT.is_dir():
        raise RuntimeError("Choose a project folder before saving a day plan.")
    project_path = str(PROJECT.resolve())
    task_id = payload.get("task")
    record = next((item for item in task_catalog(PROJECT) if item["id"] == task_id), None)
    if not record:
        raise RuntimeError("Choose a supported task for the selected project.")
    start_time, end_time = payload.get("start_time"), payload.get("end_time")
    if not valid_hhmm(start_time) or not valid_hhmm(end_time) or start_time >= end_time:
        raise RuntimeError("Choose a valid daily time window; the end must be later than the start.")
    try:
        days = sorted({int(day) for day in payload.get("days", [])})
        max_cpu = int(payload.get("max_cpu_pct", 75))
        min_ram = float(payload.get("min_ram_gb", 1.5))
        min_disk = float(payload.get("min_disk_gb", 1.0))
        estimated_minutes = int(payload.get("estimated_minutes", 30))
    except (TypeError, ValueError):
        raise RuntimeError("Enter valid resource limits, a runtime estimate, and at least one day.")
    if not days or any(day < 0 or day > 6 for day in days):
        raise RuntimeError("Select at least one valid day of the week.")
    if not 10 <= max_cpu <= 95 or not 0.5 <= min_ram <= 256 or not 0.5 <= min_disk <= 1024:
        raise RuntimeError("Resource limits are outside the supported range.")
    if not 1 <= estimated_minutes <= 1440:
        raise RuntimeError("Enter a runtime estimate from 1 to 1,440 minutes.")
    priority = payload.get("priority", "normal")
    if priority not in ("low", "normal", "high"):
        raise RuntimeError("Choose low, normal, or high priority.")
    fallback = payload.get("fallback", "wait")
    if fallback not in ("wait", "skip", "github-actions"):
        raise RuntimeError("Choose wait, skip, or the supported GitHub Actions fallback.")
    enabled = payload.get("enabled") is True
    cloud = None
    if enabled and fallback == "github-actions":
        if not cloud_task_support(PROJECT, record):
            raise RuntimeError("This task is not supported by the current GitHub Actions workflow.")
        cloud = cloud_info(PROJECT)
        if not cloud.get("available"):
            raise RuntimeError(cloud.get("message", "GitHub Actions is not available for this project."))
    scope = plan_approval_scope(project_path, task_id,
                                plan_provider(fallback),
                                cloud.get("repo") if cloud else "",
                                cloud.get("branch") if cloud else "")
    if enabled and payload.get("approved") is not True:
        raise RuntimeError("Enable the plan only after checking the one-time automatic-run approval.")
    if enabled and payload.get("approval_scope") != scope:
        raise RuntimeError("The task, project, or provider changed. Review the task again and check its approval box before saving.")
    cloud_scope = scope if fallback == "github-actions" else None
    if enabled and fallback == "github-actions":
        if payload.get("cloud_approved") is not True:
            raise RuntimeError("Approve the exact public repository workflow before enabling automatic cloud fallback.")
        if payload.get("cloud_approval_scope") != cloud_scope:
            raise RuntimeError("The cloud destination changed. Review and approve this exact repository and branch again.")
    with PLAN_LOCK:
        previous = dict(DAY_PLAN)
        plan = {"version": 2, "enabled": enabled, "project_path": project_path,
                "task": task_id, "task_label": record["label"], "command": record["command"],
                "days": days, "start_time": start_time, "end_time": end_time,
                "max_cpu_pct": max_cpu, "min_ram_gb": min_ram, "min_disk_gb": min_disk,
                "estimated_minutes": estimated_minutes, "priority": priority,
                "require_ac": payload.get("require_ac") is True,
                "fallback": fallback if enabled else "wait",
                "cloud_repo": cloud.get("repo") if cloud else None,
                "cloud_branch": cloud.get("branch") if cloud else None,
                "auto_approved": enabled and payload.get("approved") is True,
                "approval_scope": scope if enabled else None,
                "cloud_approved": bool(cloud and payload.get("cloud_approved") is True),
                "cloud_approval_scope": cloud_scope if cloud else None,
                "last_attempt_date": previous.get("last_attempt_date"),
                "last_attempt_status": previous.get("last_attempt_status"),
                "last_attempt_message": previous.get("last_attempt_message"),
                "last_job_id": previous.get("last_job_id"),
                "last_error": None}
        write_day_plan(plan)
        DAY_PLAN.clear()
        DAY_PLAN.update(plan)
        PLAN_RUNTIME.update({"status": "scheduled" if enabled else "off",
                             "message": "Plan saved. It uses local device time; the companion must stay open and the laptop must be awake." if enabled else "Automatic plan is off."})
    return plan_snapshot()

def update_plan_attempt(day, status, message, job_id=None, error=None):
    with PLAN_LOCK:
        plan = dict(DAY_PLAN)
        plan["last_attempt_date"] = day
        plan["last_attempt_status"] = status
        plan["last_attempt_message"] = message
        plan["last_job_id"] = job_id
        plan["last_error"] = error
        write_day_plan(plan)
        DAY_PLAN.clear()
        DAY_PLAN.update(plan)
        PLAN_RUNTIME.update({"status": status, "message": message})

def run_day_plan_tick(now=None, status=None):
    now = now or datetime.now().astimezone()
    with PLAN_LOCK:
        plan = dict(DAY_PLAN)
    if not plan.get("enabled") or not plan.get("auto_approved"):
        PLAN_RUNTIME.update({"status": "off", "message": "Automatic plan is off."})
        return
    day = now.date().isoformat()
    if plan.get("last_attempt_date") == day:
        return
    if now.weekday() not in plan.get("days", []):
        PLAN_RUNTIME.update({"status": "scheduled", "message": "Not scheduled for today."})
        return
    if now.strftime("%H:%M") < plan["start_time"]:
        PLAN_RUNTIME.update({"status": "scheduled", "message": "Waiting for today's plan window."})
        return
    if now.strftime("%H:%M") >= plan["end_time"]:
        update_plan_attempt(day, "missed", "Today's time window ended while CloudPilot was unavailable. No job ran; the plan will wait until the next selected day.")
        return
    path = Path(plan.get("project_path", ""))
    if not path.is_dir():
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "The planned project folder is unavailable. No job was started."})
        return
    record = next((item for item in task_catalog(path) if item["id"] == plan.get("task")), None)
    if not record:
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "The planned task is no longer detected in this project. Review the plan before it can run."})
        return
    expected_scope = plan_approval_scope(path, plan["task"],
        plan_provider(plan.get("fallback")),
        plan.get("cloud_repo"), plan.get("cloud_branch"))
    if plan.get("approval_scope") != expected_scope:
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "The saved task, project, or provider no longer matches its approval. Reopen the plan and approve it again."})
        return
    status = status or device_status(path)
    ready, reason = local_plan_readiness(plan, status)
    if ready:
        job = {"id": uuid.uuid4().hex[:10], "task": plan["task"], "task_label": record["label"],
               "mode": "local", "status": "waiting", "project_path": str(path),
               "command": record["command"], "priority": plan.get("priority", "normal"),
               "estimated_minutes": plan.get("estimated_minutes", 30),
               "placement_reason": "Automatic day plan: " + reason,
               "job_limits": "Local Windows companion · one scheduled run per selected day · priority applies only among waiting local jobs and never interrupts a running task · " + str(plan.get("estimated_minutes", 30)) + " minute estimate (not a timeout) · approved project task may modify any writable project file; CloudPilot does not clean outputs.",
               "output": "Started by your saved day plan. No automatic retry is enabled.",
               "created_at": time.time(), "automatic_plan": True}
        with LOCK:
            duplicate = next((item for item in JOBS if item.get("mode") == "local" and item.get("task") == plan["task"]
                              and item.get("project_path") == str(path)
                              and item.get("status") in ("waiting", "running")), None)
            if duplicate:
                update_plan_attempt(day, "already_running", "This task is already queued or running. The plan will not start a duplicate.", duplicate["id"])
                return
            if payload.get("remember") is True:
                remember_job_approval(job_approval_scope(PROJECT, record, "local"))
            JOBS.insert(0, job)
            queue_local_job(job["id"])
        update_plan_attempt(day, "running", "Started the approved local task. Check Activity for output.", job["id"])
        return
    if plan.get("fallback") == "skip":
        update_plan_attempt(day, "skipped", "Skipped today's run because local limits were not met: " + reason)
        return
    PLAN_RUNTIME.update({"status": "waiting_resources", "message": reason})
    if plan.get("fallback") != "github-actions" or not plan.get("cloud_approved"):
        return
    if plan.get("cloud_approval_scope") != expected_scope:
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "The cloud destination no longer matches its approval. Review the repository and branch again."})
        return
    now_seconds = time.time()
    with PLAN_LOCK:
        last_check = PLAN_RUNTIME.get("last_cloud_check", 0)
        if now_seconds - last_check < 60:
            return
        PLAN_RUNTIME["last_cloud_check"] = now_seconds
    info = cloud_info(path)
    if not info.get("available"):
        PLAN_RUNTIME.update({"status": "waiting_cloud", "message": reason + " GitHub Actions is not currently available: " + info.get("message", "availability unknown")})
        return
    if info.get("repo") != plan.get("cloud_repo") or info.get("branch") != plan.get("cloud_branch"):
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "The public repo or branch changed since cloud fallback was approved. Review the plan again."})
        return
    if not cloud_task_support(path, record):
        PLAN_RUNTIME.update({"status": "needs_attention", "message": "This task is no longer eligible for the checked GitHub workflow."})
        return
    update_plan_attempt(day, "cloud_starting", "Sending the approved workflow once. If status is unclear, check GitHub Actions before trying again.")
    try:
        job = dispatch_cloud(plan["task"], True, "Automatic day plan: local resources exceeded your saved limits. " + reason,
                             path, plan.get("cloud_repo"), plan.get("cloud_branch"))
        with LOCK:
            stored = next((item for item in JOBS if item.get("id") == job.get("id")), None)
            if stored:
                stored["priority"] = plan.get("priority", "normal")
                stored["estimated_minutes"] = plan.get("estimated_minutes", 30)
                stored["automatic_plan"] = True
        update_plan_attempt(day, "cloud_queued", "Approved GitHub Actions job queued. Estimated runtime is " +
                            str(plan.get("estimated_minutes", 30)) + " minutes; this is not a timeout. Check Activity or GitHub Actions.", job["id"])
    except Exception as error:
        update_plan_attempt(day, "needs_attention", "Cloud request did not return a clear result. Check GitHub Actions before retrying; the plan will not submit again today.", error=str(error))

def scheduler_worker():
    while True:
        try:
            run_day_plan_tick()
        except Exception as error:
            PLAN_RUNTIME.update({"status": "error", "message": "The day planner paused after an error: " + str(error)[:300]})
        time.sleep(10)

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
        elif route.path == "/api/day-plan":
            self.send_json(plan_snapshot())
        elif route.path == "/api/gpu-capacity":
            self.send_json(gpu_capacity_snapshot(force=urllib.parse.parse_qs(route.query).get("refresh") == ["1"]))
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
            if route == "/api/day-plan":
                self.send_json(save_day_plan(payload))
            elif route == "/api/select-project":
                selected = choose_project()
                if selected:
                    global PROJECT, PROJECT_CHOSEN
                    PROJECT = selected
                    PROJECT_CHOSEN = True
                self.send_json(project_info())
            elif route == "/api/job-approvals/forget":
                task_id = payload.get("task")
                if not PROJECT_CHOSEN or not PROJECT or not any(item["id"] == task_id for item in task_catalog(PROJECT)):
                    self.send_json({"error": "Choose a current supported task first."}, 400)
                    return
                forget_job_approvals(PROJECT, task_id)
                self.send_json(project_info())
            elif route == "/api/jobs":
                if payload.get("mode") == "local":
                    self.start_local(payload)
                elif payload.get("mode") == "github-actions":
                    job = dispatch_cloud(payload.get("task"), payload.get("approved") is True, payload.get("reason"), remember=payload.get("remember") is True, saved_approval=payload.get("saved_approval") is True)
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
        if not PROJECT_CHOSEN or not PROJECT or not PROJECT.is_dir():
            self.send_json({"error": "Choose a project folder first."}, 400)
            return
        command = command_for(task, PROJECT)
        if not command:
            self.send_json({"error": "That task is not in the supported task list for this project."}, 400)
            return
        record = next(item for item in task_catalog(PROJECT) if item["id"] == task)
        if payload.get("saved_approval") is True and not has_job_approval(
                job_approval_scope(PROJECT, record, "local")):
            self.send_json({"error": "The saved approval no longer matches this project task. Review it again before running."}, 403)
            return
        reason = payload.get("reason") if isinstance(payload.get("reason"), str) else "You chose to run this task on your laptop."
        reason = reason[:300]
        job = {"id": uuid.uuid4().hex[:10], "task": task, "task_label": record["label"],
               "mode": "local", "status": "waiting", "project_path": str(PROJECT),
               "command": record["command"], "priority": "normal", "estimated_minutes": None, "placement_reason": reason,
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
            queue_local_job(job["id"])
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
            info = cloud_info(job.get("project_path"))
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
    DAY_PLAN = load_day_plan()
    threading.Thread(target=scheduler_worker, daemon=True).start()
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
        PORT = server.server_address[1]
        print(f"CloudPilot is starting at http://{HOST}:{PORT}")
        print("Local-only control server. Keep this window open while using the app.")
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}/")).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCloudPilot stopped.")
