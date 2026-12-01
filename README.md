# CloudPilot

CloudPilot is a Windows-first helper for reviewing supported jobs and choosing whether to run them on your laptop or, for a narrow set of eligible public repositories, GitHub Actions.

## What works

- The GitHub Pages site is a view-only preview. It can show the dashboard and provider links, but browsers cannot use it to control your laptop.
- The Windows local app runs a small Python companion on 127.0.0.1. It reports CPU thread count, sampled CPU load, installed and available RAM, power/battery information, and NVIDIA GPU details when nvidia-smi is installed.
- The dashboard detects these supported local tasks:
  - Node.js: npm run build and/or npm run test when scripts exist in the selected package.json.
  - Python: source compilation; tests when the project has pyproject.toml, a tests/ folder, and pytest available.
  - Go: go build -mod=readonly ./... and go test -mod=readonly ./... when Go is installed and both go.mod and go.sum exist. Go tasks are local-only.
- Before any task starts, the app shows its command and project and asks for approval. Jobs run in one local queue. Activity shows placement, reason, limits, status, and expandable output.
- CloudPilot blocks another identical task for the same project while it is waiting or running. It never retries automatically. After a task ends, starting it again requires a new review and approval. Build and test code can create or update files; CloudPilot does not undo those changes.
- A limited GitHub Actions integration supports the checked CloudPilot workflow on eligible public repositories. It uses ubuntu-latest, a 15-minute timeout, and read-only contents permission. The workflow checks out the selected pushed branch; uncommitted local files are not uploaded.
- Kaggle and Colab remain manual notebook links. CloudPilot does not prepare or upload files to them. Review files yourself before manually sharing anything.

## Start on Windows

1. On the repository page, choose Code → Download ZIP, then extract the downloaded folder.
2. Install Python 3.10 or later if it is not already installed: https://www.python.org/downloads/windows/
3. Double-click start_windows.bat. If Windows asks, allow it to open the command window. Keep that window open while using CloudPilot.
4. The dashboard opens at a local address. Check the top status says Companion connected, then choose a project folder.
5. Choose Review suggested run or Review local, inspect the command, project path, placement reason, and limits, then approve if you want it to run.

### If the companion is offline

- Make sure you opened the dashboard launched by start_windows.bat, not the GitHub Pages preview.
- Keep the black command window open. It shows startup errors and the local address.
- If Python is missing or too old, install Python 3.10+ and double-click start_windows.bat again.
- In the local dashboard, refresh the page after the companion starts.

The companion has no third-party Python dependencies. It keeps device readings and local output on this computer.

## Manual notebooks

Use the Kaggle or Colab buttons to open those services yourself. Their free access, GPU allocation, and session limits can change. CloudPilot does not automatically launch a notebook, select a GPU, package files, or upload code. Before you manually upload, inspect what you selected and remove secrets or private information.

## GitHub Actions setup and limits

For cloud build/test jobs, the selected project must be a public GitHub repository containing .github/workflows/cloudpilot.yml. Install GitHub CLI and sign in locally with Actions read/write and Contents read permissions. CloudPilot reads the CLI credential on this computer; it is not sent to the browser or written into job inputs.

The app dispatches only the checked workflow version. It supports the workflow’s Node/Python build and test paths, and the workflow may install project dependencies. Review project dependency files and workflow code before approving. Cloud jobs run code already pushed to the selected branch. CloudPilot does not upload your separate local folder.

If a cloud request returns an unclear error, check the Activity panel and GitHub Actions before trying again. The app blocks matching jobs after they are recorded as queued or running, but the GitHub dispatch API does not provide a full transactional retry guarantee.

## Limits and privacy

- Free service availability, queues, and quotas can change. Provider cards are research links, not reservations or integrations.
- The app does not combine multiple GPUs or provide cloud gaming.
- GPU memory and usage detection currently depends on NVIDIA nvidia-smi; browser WebGPU hints are not a reliable measure of dedicated GPU memory.
- Approved project scripts and tests can execute project code and change files. Review commands before approval. Python compileall may create __pycache__ files.
- Job records stay in memory and disappear when the companion closes. The app does not automatically retry or clean project files.
- GitHub Actions is the only integrated cloud workflow. Paid compute, trials, and overages are not enabled by CloudPilot.

See docs/PROVIDER_RESEARCH.md for official provider links, current notes, and limits.
