# Provider research snapshot

Checked **December 1, 2026** against provider documentation. Free quotas and product terms can change; confirm before account setup or use.

## GPU candidates

| Provider | Current free offer | Limits and hardware | Workload fit | Automation status |
|---|---|---|---|---|
| Kaggle Notebooks | Free notebook GPU | Official docs list T4×2 (16 GB each), 4 CPU cores, 29 GB RAM, 12-hour sessions, 20 GB saved output. GPU availability/quotas can vary; a 30-hour weekly quota is shown in Kaggle guidance and may float with demand. | Notebook/script batch jobs and ML experiments; not a general always-on VM or game-streaming service. | Notebook editor and supported notebook/server workflows exist. No safe, provider-neutral arbitrary-job API. Manual launch recommended for MVP. [Docs](https://www.kaggle.com/docs/notebooks) · [GPU announcement](https://www.kaggle.com/product-announcements/735239) |
| Google Colab | Free CPU/GPU/TPU notebooks | GPU model and usage quotas vary; free sessions can run up to 12 hours, subject to activity and availability. | Interactive notebooks and ML learning. | No supported free-tier general job dispatch API; manual notebook launch. [FAQ](https://research.google.com/colaboratory/faq.html) |
| Hugging Face ZeroGPU | Free shared GPU quota | Free account gets 5 GPU minutes/day, reset 24 hours after first use. | Call an eligible hosted Space/model endpoint; not arbitrary user code or general GPU server. | Official Space API can call endpoints. Good narrow integration only for compatible Space APIs. [ZeroGPU docs](https://huggingface.co/docs/hub/spaces-zerogpu) · [API/quota docs](https://huggingface.co/docs/hub/spaces-api-endpoints) |
| Paperspace Gradient | Free CPU/GPU notebook machines | Official docs list free C4 CPU and M4000 GPU machine types; free session max 6 hours, one notebook at a time, capacity dependent, free machines are public. | Learning and non-sensitive notebook work. | Console/CLI workflows; public notebook constraints make private project upload unsafe by default. Manual only unless data-sharing controls are proven. [Pricing](https://docs.digitalocean.com/products/paperspace/pricing/) · [limits](https://docs.digitalocean.com/products/paperspace/machines/details/features/) |
| Lightning AI | Free CPU Studio; limited starter GPU credits | One active CPU Studio with 4-hour restarts. Starter GPU compute is credit-based/limited; some credits require phone verification and a card. | AI development; GPU jobs may be supported by SDK, but the free GPU amount is not an ongoing guaranteed allowance. | Official SDK exists. Exclude from automatic free-only routing until account-level spend guards are verified. [Pricing](https://studio.lightning.ai/pricing/) |
| Amazon SageMaker Studio Lab | Free CPU/GPU for existing accounts | GPU up to 4h/session and 4h/24h; CPU up to 8h/24h; AWS docs say up to 15 GB storage. **No longer open to new customers.** | Existing-user learning and notebooks. | Not a viable integration for new accounts. [Availability](https://docs.aws.amazon.com/sagemaker/latest/dg/studio-lab-availability-change.html) · [limits](https://docs.aws.amazon.com/sagemaker/latest/dg/studio-lab-overview.html) |
| Modal Starter | $30 included compute/month | CPU/GPU/Memory metered; paid overage possible after included amount. Requires billing-aware setup. | Strong serverless job API for containerized tasks. | Technically API/SDK ready, but excluded from free-only auto mode because overage can charge. [Pricing](https://modal.com/pricing) |

**Conclusion:** six to seven names appear in GPU discussions, but only a few are straightforward no-cost GPU notebook options. ZeroGPU is an endpoint quota, SageMaker Studio Lab is closed to new users, Lightning and Modal involve credits/possible billing, and Paperspace has public-workspace constraints. Do not treat these as a single pool or promise combined VRAM.

## CPU and control-plane options

| Provider | Free CPU offer | Limits and fit | Integration recommendation |
|---|---|---|---|
| Oracle Cloud Always Free | General-purpose VM | Up to 2 Arm OCPUs and 12 GB RAM total in home region; 1,500 OCPU-hours and 9,000 GB-hours/month. Idle instances may be reclaimed; capacity may be unavailable. | Candidate for a user-configured small backend, but manual account/resource setup and strict cloud budget/quota configuration required. No automatic provisioning in first version. [Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) |
| GitHub Actions | Standard hosted CPU runners | Public repo runner usage free. Private repositories get included minutes/storage based on plan (GitHub Free currently lists 2,000 minutes/month). Best for build/test queue jobs, not interactive compute. | Strongest first cloud integration through official workflow dispatch API, after user configures workflow and token permissions. [Billing](https://docs.github.com/en/actions/concepts/billing-and-usage) |
| Lightning AI | One active CPU Studio | Free Studio, 4-hour restarts; account and phone verification may apply. | Candidate manual CPU session; SDK exists, but not always-on. [Pricing](https://studio.lightning.ai/pricing/) |
| Paperspace Gradient | Free C4 CPU notebook | One public free notebook, up to 6-hour auto-shutdown and capacity dependent. | Manual notebook launch only for non-sensitive workloads. [Pricing](https://docs.digitalocean.com/products/paperspace/pricing/) |
| SageMaker Studio Lab | Free CPU notebook (existing users) | Up to 8 CPU hours per 24-hour period; not open to new accounts. | Existing accounts only; do not build a new-user integration. [Overview](https://docs.aws.amazon.com/sagemaker/latest/dg/studio-lab-overview.html) |
| Cloudflare Workers | Small serverless CPU | 100,000 requests/day, 10 ms CPU/request, 128 MB memory. Not general-purpose compute. | Useful for a tiny control-plane endpoint, not jobs. [Limits](https://developers.cloudflare.com/workers/platform/limits/) |
| Google Cloud Run | Serverless CPU free tier | 2 million requests/month plus CPU/memory free allowances; Google Cloud billing account and overage controls may be needed. Not safe for automatic execution unless spend caps are configured. | Exclude from default free-only execution. [Free tier](https://docs.cloud.google.com/free/docs/free-cloud-features) |

## First-version choices

1. **Implement now:** local browser-visible device hints and transparent provider catalog. Browser hints are incomplete; a native companion is needed for trustworthy system load, VRAM, process usage, and power-aware scheduling.
2. **First real cloud job integration:** GitHub Actions for builds/tests, because the repo workflow model and billing rules are documented. Public repositories have free standard runner usage; private repositories have a monthly allowance.
3. **Manual launch links:** Kaggle, Colab, Paperspace, and Lightning AI. The app should not upload code or start a session automatically in the first version.
4. **Narrow API integration later:** Hugging Face ZeroGPU only for user-approved calls to eligible hosted Spaces.
5. **No free cloud gaming promise:** none of these options guarantees an always-on game VM with low latency, controller support, and streaming.
6. **No paid fallback:** Modal, Google Cloud Run overage, cloud trials, or any provider with possible paid usage must stay disabled unless the user explicitly changes the policy and configures a spend cap.
