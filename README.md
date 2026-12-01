# CloudPilot

CloudPilot is a Windows-first, local-first helper for choosing where supported build and test jobs should run.

## What works now

- A local companion reads Windows CPU thread count, sampled CPU use, installed/available RAM, battery/power state, and NVIDIA GPU name, use, and free memory when `nvidia-smi` is installed.
- The browser dashboard shows these details, keeps the provider directory searchable, and recommends local or eligible GitHub Actions based on current CPU and available memory.
- Choose a project folder, review the exact supported command and path, then approve it before it runs. Local jobs use a single queue and can be stopped. Output and status appear in the dashboard.
- A narrow GitHub Actions integration can dispatch this repository’s CloudPilot workflow for public repositories only. The workflow uses a standard `ubuntu-latest` runner, a 15-minute timeout, and read-only contents permission. Review and approve each cloud run. GitHub checks out the current repository branch; CloudPilot does not upload a separate local folder.
- Other cloud options remain research cards/manual links. Free notebook GPUs are not a reliable always-on compute pool, and this app does not provide cloud gaming.

## Start on Windows

1. Install Python 3.10 or later. Git is only needed for selecting a project that uses GitHub Actions.
2. On GitHub, choose **Code → Download ZIP**, then extract the ZIP folder.
3. Double-click `start_windows.bat`. It starts the local companion and opens the dashboard at a local address shown in the console. CloudPilot opens that address in your browser. Keep the console window open while using the app.
4. Choose a project folder. CloudPilot detects only supported tasks:
   - Node: `npm run build` or `npm run test` when the corresponding script exists in `package.json`.
   - Python: source compilation for build; Python tests only when a `tests` folder, `pyproject.toml`, and an available project `pytest` are found.
5. Select **Review suggested run**. Check the exact command and folder, then approve that run. CloudPilot does not install dependencies automatically for local jobs.

The local companion has no third-party Python dependencies. It listens only on a temporary local address on `127.0.0.1`; device data and local output stay on this computer.

## Opening the GitHub Pages preview

A GitHub Pages URL can show the dashboard, but the hosted page cannot control your laptop or run local jobs. For those features, download the repository ZIP, extract it, and double-click `start_windows.bat`. Use the local browser page that opens.

## Optional GitHub Actions

For cloud build/test jobs, the selected project must be a **public GitHub repository** containing `.github/workflows/cloudpilot.yml`. CloudPilot blocks private repositories in free-only mode because it cannot guarantee their included minutes will not run out.

Install GitHub CLI and sign in locally with a token restricted to the selected public repository and the minimum permissions needed: Actions read/write and Contents read. CloudPilot reads the credential from GitHub CLI on the local machine; it is never sent to the browser or included in job inputs. The browser shows the repository, branch, workflow, and code checkout before asking for approval. Only code already pushed to that public branch runs; uncommitted local edits are not uploaded. No private files, account creation, billing setup, or paid resource is used by CloudPilot.

The included workflow supports:
- **Build:** Node projects with a lockfile and build script, or Python projects with source files.
- **Test:** Node projects with a lockfile and test script, or Python projects with a `tests/` directory.

The workflow may install project dependencies on the GitHub runner for Node/Python tests. Review dependency files and workflow code before approving. CloudPilot dispatches only the reviewed workflow file matching the version shipped with this app. If that workflow file is edited, cloud dispatch is blocked until the app is updated to review the new version.

## Limits

- Browser and local hardware readings have gaps. NVIDIA GPU details require `nvidia-smi`; AMD/Intel GPU memory and utilization are not detected yet.
- CPU load is a point-in-time estimate. Local build/test commands are selected from known project metadata, but the project’s own script may execute its code.
- The GitHub Actions path is limited to public repositories and this workflow. It is not a general GPU cloud integration.
- No provider rotates around a queue or quota. No free tier is represented as guaranteed or unlimited.
- Jobs and recent activity are kept in memory and disappear when the companion stops.

See [provider research](docs/PROVIDER_RESEARCH.md) for official links and limits.
