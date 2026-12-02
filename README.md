# CloudPilot

CloudPilot is a Windows-first, local-first job helper. Its optional Automatic Day Plan can run one previously approved supported task on selected days, subject to saved laptop limits.

## What works

- The GitHub Pages site is a view-only preview. It cannot read device details or start jobs on your laptop.
- The Windows companion reports CPU threads and sampled load, RAM, battery/power, free space on the selected project drive, and display-adapter names from Windows. If NVIDIA nvidia-smi is installed, it also reports NVIDIA load, free memory, and temperature when available. Other vendors’ live GPU memory, load, temperature, and compute-runtime status are unavailable. CPU temperature is unavailable.
- Supported local tasks:
  - Node: npm build or test scripts detected in package.json.
  - Python: source compilation; tests when pyproject.toml, tests/, and pytest are present.
  - Go: build/test only when Go, go.mod, and go.sum are present. Go remains local-only.
- Each manual job shows the command, folder, placement, reason, limits, status, and output. It requires approval before it starts. Local jobs share one queue and can be stopped.
- During review, you may optionally remember approval for that exact project, supported task, and destination. The saved approval is stored locally, contains no credentials, and can be forgotten from the task row. Later, clicking Run starts that exact job without another approval dialog. It does not start jobs by itself; use the Automatic Day Plan for scheduled runs.
- The Automatic Day Plan stays off until you select a project and task, choose days/time and resource checks, and approve the exact recurring task. If the task, project, or provider changes, approval is cleared and must be given again. It can run at most once per selected day, only while the companion is open and the computer is awake. It checks current CPU load, available RAM, disk space, and optional plugged-in power before starting.
- The day plan previews each weekday in local time and shows the task, destination, start checks, estimated minutes, and queue priority. Runtime is an estimate, not a timeout. Priority only reorders waiting local jobs and never interrupts work; GitHub Actions does not honor it. CPU/RAM/disk values are start checks, not hard limits. Tasks may create or update writable project files. CloudPilot never cleans those files or automatically retries a task.
- If you separately approve the exact public repository, branch, task, and workflow as a day-plan fallback, CloudPilot may dispatch the checked GitHub Actions workflow when local limits are exceeded. The workflow uses a standard ubuntu-latest runner, read-only contents permission, and a 15-minute timeout. It checks out code already pushed to the approved public branch; it does not upload this laptop’s uncommitted files.
- The first version schedules supported CPU build/test tasks only. It does not automatically run GPU/AI jobs. Kaggle and Colab remain manual notebook links, and CloudPilot does not package or upload files to them.

## Start on Windows

1. Choose Code → Download ZIP on the repository page and extract the ZIP.
2. Install Python 3.10 or later if needed: https://www.python.org/downloads/windows/
3. Double-click start_windows.bat and keep its command window open.
4. Use the local dashboard it opens. Choose a project folder and confirm the status says Companion connected.
5. To create a day plan, choose one detected task, select days and a local-time window, set the CPU/RAM/disk and power checks, choose whether a busy laptop should wait, skip, or use an approved eligible GitHub Actions CPU workflow, then check the approval boxes and save. The weekly preview shows what CloudPilot will try.

### Optional: open CloudPilot when you sign in\n\nAfter confirming `start_windows.bat` works, press Windows + R, enter `shell:startup`, and press Enter. Create a shortcut to `start_windows.bat` in that Startup folder. CloudPilot will open at your next sign-in; keep its console window open and the laptop awake for scheduled jobs. To disable this, remove the CloudPilot shortcut from the Startup folder. This is optional and manual: CloudPilot does not create a Windows startup task or change startup settings.\n\n### If the companion is offline

Make sure you opened the local dashboard from start_windows.bat, not GitHub Pages. Keep the command window open. Read any startup error there, install Python 3.10+ if requested, restart the batch file, then refresh the local dashboard.

## Automatic Day Plan limits

- Plans are saved locally in the user’s CloudPilot settings folder. They contain the selected project path and schedule, not credentials.
- CloudPilot does not wake the laptop. If Windows sleeps or the companion closes during the selected window, no job starts.
- The app records a maximum of one automatic attempt per selected day. After an unclear GitHub request, it will not silently submit another one that day; check GitHub Actions first.
- GitHub Actions is CPU build/test only. It is available only when the GitHub CLI credential, public repository, selected branch, checked workflow, and task are eligible. CloudPilot does not treat it as a GPU provider or a general remote computer.
- The Day Plan now shows a GPU time outlook. Kaggle guidance says up to 30 GPU hours/week; CloudPilot labels its ~4 h 17 min/day even-share math as an estimate, not guaranteed daily time. Actual Kaggle quota remains visible only in your Kaggle account.
- If the official Hugging Face hf CLI is already installed and signed in, CloudPilot can read your ZeroGPU remaining GPU seconds and reset time. A fine-grained Hugging Face token needs the provider’s billing-usage read permission. CloudPilot does not receive or store your token; this check does not start a job or use GPU time.
- Automatic GPU jobs and notebook submission are still unavailable. Kaggle’s official MCP docs now describe notebook submit, status, logs, outputs, and cancellation tools, but the documented submit response does not provide the session ID required by cancellation and no official free-quota query is documented; ZeroGPU supports hosted Gradio Space requests, not arbitrary project code; Colab’s free capacity and limits are variable. Games remain local because no verified free cloud gaming path is integrated.

## GPU quota outlook

The Day Plan compares published provider limits instead of treating them as guaranteed hours each day. Kaggle’s up to 30 GPU hours/week averages to about 4 h 17 min/day only if spread evenly; the real weekly balance and queue must be checked in Kaggle. For Hugging Face ZeroGPU, the local app can query the signed-in official CLI for exact remaining quota and reset time. If the hf command is not installed and signed in, CloudPilot shows that quota as unknown. The check uses hf spaces zero-gpu quota --format json, runs locally, and does not upload your project or start a GPU job. A fine-grained HF token needs billing-usage read permission.

CloudPilot does not yet automatically dispatch GPU work. Build/test tasks are not interchangeable with notebook jobs. Kaggle requires notebook code/files to be submitted. Its official MCP now provides status and cancellation tools, but the documented submit response does not expose the session ID required by cancellation, and no official account-quota query is documented; ZeroGPU supports compatible hosted Gradio Space requests only; Colab’s free GPU availability is not guaranteed and its managed free runtime restricts unattended use. The GPU outlook is planning information, not a promise of capacity.

## Provider research and privacy

See docs/PROVIDER_RESEARCH.md for official links and the current provider comparison. Free offers and rules can change. CloudPilot does not rotate accounts/providers around queues or quotas and never starts paid compute, storage, trial usage, or overage.

Approved project scripts and tests can execute project code and change files. Review the task before enabling automatic runs. Before manually uploading anything to a notebook site, inspect the files yourself and remove secrets or private data.
