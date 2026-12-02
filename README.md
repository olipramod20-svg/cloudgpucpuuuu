# CloudPilot

CloudPilot is a Windows-first, local-first job helper. Its optional Automatic Day Plan can run one previously approved supported task on selected days, subject to saved laptop limits.

## What works

- The GitHub Pages site is a view-only preview. It cannot read device details or start jobs on your laptop.
- The Windows companion reports CPU threads and sampled load, RAM, battery/power, free space on the selected project drive, and NVIDIA GPU name/load/free memory when nvidia-smi is installed. NVIDIA GPU temperature is shown when reported. CPU temperature and non-NVIDIA GPU sensors are currently unavailable.
- Supported local tasks:
  - Node: npm build or test scripts detected in package.json.
  - Python: source compilation; tests when pyproject.toml, tests/, and pytest are present.
  - Go: build/test only when Go, go.mod, and go.sum are present. Go remains local-only.
- Each manual job shows the command, folder, placement, reason, limits, status, and output. It requires approval before it starts. Local jobs share one queue and can be stopped.
- The Automatic Day Plan stays off until you select a project and task, choose days/time and resource checks, and approve the exact recurring task. It can run at most once per selected day, only while the companion is open and the computer is awake. It checks current CPU load, available RAM, disk space, and optional plugged-in power before starting.
- The day plan is a start-condition check, not a hard CPU/RAM/GPU throttle. A build or test may use more resources once started. Tasks may create or update project files. CloudPilot never cleans those files or automatically retries a task.
- If you separately approve the exact public repository, branch, task, and workflow as a day-plan fallback, CloudPilot may dispatch the checked GitHub Actions workflow when local limits are exceeded. The workflow uses a standard ubuntu-latest runner, read-only contents permission, and a 15-minute timeout. It checks out code already pushed to the approved public branch; it does not upload this laptop’s uncommitted files.
- The first version schedules supported CPU build/test tasks only. It does not automatically run GPU/AI jobs. Kaggle and Colab remain manual notebook links, and CloudPilot does not package or upload files to them.

## Start on Windows

1. Choose Code → Download ZIP on the repository page and extract the ZIP.
2. Install Python 3.10 or later if needed: https://www.python.org/downloads/windows/
3. Double-click start_windows.bat and keep its command window open.
4. Use the local dashboard it opens. Choose a project folder and confirm the status says Companion connected.
5. To create a day plan, choose one detected task, select days and a local-time window, set the CPU/RAM/disk and power checks, check the one-time approval, then save the plan.

### If the companion is offline

Make sure you opened the local dashboard from start_windows.bat, not GitHub Pages. Keep the command window open. Read any startup error there, install Python 3.10+ if requested, restart the batch file, then refresh the local dashboard.

## Automatic Day Plan limits

- Plans are saved locally in the user’s CloudPilot settings folder. They contain the selected project path and schedule, not credentials.
- CloudPilot does not wake the laptop. If Windows sleeps or the companion closes during the selected window, no job starts.
- The app records a maximum of one automatic attempt per selected day. After an unclear GitHub request, it will not silently submit another one that day; check GitHub Actions first.
- GitHub Actions is CPU build/test only. It is available only when the GitHub CLI credential, public repository, selected branch, checked workflow, and task are eligible. CloudPilot does not treat it as a GPU provider or a general remote computer.
- The app currently does not read provider GPU quotas or reset times. Provider cards remain research/manual links, not a shared quota pool.
- Automatic GPU jobs, notebook submission, and cloud gaming are not available in this release. Free notebook allocation and queues are not guaranteed.

## Provider research and privacy

See docs/PROVIDER_RESEARCH.md for official links and the current provider comparison. Free offers and rules can change. CloudPilot does not rotate accounts/providers around queues or quotas and never starts paid compute, storage, trial usage, or overage.

Approved project scripts and tests can execute project code and change files. Review the task before enabling automatic runs. Before manually uploading anything to a notebook site, inspect the files yourself and remove secrets or private data.
