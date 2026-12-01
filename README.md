# Free compute, routed honestly

A beginner-friendly dashboard for checking local hardware and comparing free CPU/GPU compute options.

## Current status

This repository started as an empty project. The first version is a browser dashboard prototype:

- Detects browser-reported CPU threads, approximate RAM, WebGPU availability/name when exposed, and battery status when supported.
- Shows a current provider research snapshot with source links, restrictions, and integration fit.
- Demonstrates placement advice for a sample workload.

It does **not** submit jobs to cloud providers yet. Browser-only apps cannot safely inspect all hardware or run arbitrary native programs. Provider automation needs a local companion app plus provider-specific supported APIs. Notebook providers are not interchangeable with general-purpose cloud VMs.

## Run locally

Open `index.html` in a modern browser, or serve this folder with any static web server. No build step or third-party package is needed.

## Free provider findings (checked 2026-12-01)

Recommended first integrations:

1. **Local companion runtime** — run builds, tests, data jobs, or AI locally when the machine has capacity. This is the only realistic always-available compute and works offline.
2. **GitHub Actions** — good fit for queued builds/tests. Standard runner minutes are free for public repositories; private repositories have plan quotas. It is not interactive GPU or gaming compute.
3. **Oracle Cloud Always Free** — a general-purpose CPU VM (up to 2 Arm OCPUs and 12 GB RAM) and object/block storage are listed as Always Free, subject to region, account, and idle-resource rules. Manual cloud account setup; not GPU.
4. **Kaggle, Colab, Paperspace, Lightning AI, Hugging Face ZeroGPU** — useful opt-in GPU choices for supported notebook or model workloads. They have session, quota, capacity, account, privacy, or workload constraints. They cannot be combined into one GPU and are not reliable game-streaming machines.

Other options are recorded in the provider directory, including candidates that are credits/trials or not open to new users. No provider is silently launched or allowed to charge money.

## Security and scope

- Cloud execution is off until a later implementation adds provider-specific integrations.
- Never paste provider tokens into the browser page or commit them to this repository.
- Do not send private code or files to a provider without showing the transfer and getting the user’s choice.
- Do not rotate providers to bypass quotas, queues, account rules, or session limits.
- This prototype does not provide cloud gaming. Free notebook GPUs do not guarantee low-latency streaming or always-on access.

See [provider research](docs/PROVIDER_RESEARCH.md) for official sources and fit notes.
