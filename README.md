# TracePilot

[![CI](https://github.com/realism1111/TracePilot/actions/workflows/ci.yml/badge.svg)](https://github.com/realism1111/TracePilot/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-087f76.svg)](LICENSE)

**English** · [简体中文](README.zh-CN.md) · [Deployment](docs/deployment.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md)

**An Agent Harness for Autonomous Fault Diagnosis and Code Repair**

Trigger a reproducible defect in a Spring Boot order service. Follow the trace from the failing call to a proposed Java edit. Compare baseline and candidate JUnit results, review the diff and download a patch. Everything runs locally with the default rule policy.

![The TracePilot fault lab with three Java defects](docs/assets/en.png)

## Start with Docker Compose

```bash
git clone https://github.com/realism1111/TracePilot.git
cd TracePilot
docker compose up --build --wait
```

Open the [fault lab](http://127.0.0.1:8010/?lang=en). No model credentials are required. For Windows, Linux or macOS without Docker, see [native setup](docs/deployment.md). Stop containers with `docker compose down`. A named volume retains local history.

1. Select **Shipping threshold**. At exactly 5,000 cents the service incorrectly charges 499 cents.
2. In **Configuration**, enable **Try a faulty edit first** and allow two attempts.
3. Run the diagnosis. Making shipping free on every order satisfies the failing example but breaks the lower-bound regression check.
4. Inspect the second edit, which replaces `>` with `>=`. Approval enables patch download. The service keeps the original defect for reproducible runs.

## Run an autonomous model

[Configure a model endpoint](docs/autonomous.md) and select **Local model**, **API** or **Tuned model** in the console. A model chooses tools, searches the Java files, identifies a method and writes its own return expression. TracePilot creates a unified diff and feeds actual compiler and JUnit failures back for revision. Open each tool call to see its arguments, observations and source lines.

```bash
python scripts/model_check.py --profile local --case fee
```

The model check uses your configured inference service and leaves successful edits pending review. Hosted providers may charge for calls.

**Recorded local run** · [Inspect the full tool trace and both generated edits](docs/assets/model-run.png). Qwen2.5-Coder-1.5B-Instruct Q4_K_M first cast a product after integer overflow. JUnit reported a negative subtotal. With the [documented numeric promotion hint](docs/autonomous.md), the second attempt widened the first factor and passed the contract checks.

## How the harness works

```mermaid
flowchart LR
  UI[Vue console] <-->|REST + SSE| API[FastAPI]
  API <-->|checkpoints| DB[(SQLite)]
  API --> G[LangGraph planner]
  G --> J[Spring Boot probe]
  J -->|trace ID| D[Diagnostic role]
  D <-->|HTTP or MCP| E[Logs · spans · counters]
  D <-->|search and read| S[Java source]
  D --> C[Generate return expression]
  C --> B[Reproduce baseline]
  B --> W[Disposable Git worktree]
  W --> V[javac + JUnit]
  V -->|failed test, budget left| C
  V -->|passed| R[Reviewer]
  R --> H[Human approval]
  H --> P[Download diff]
```

| Layer | Implementation |
| --- | --- |
| [Console](frontend/src/) | Bilingual Vue 3 workspace, live trace, test matrix, review, JSON export and evaluation |
| [Runtime](tracepilot/harness.py) | LangGraph role transitions, checkpoints, bounded retry and pause/resume |
| [Policy](tracepilot/policy.py) | Offline rules or OpenAI-compatible hosted, local and post-trained endpoints |
| [Evidence](tracepilot/tools.py) | Read-only HTTP or MCP tools for correlated observations |
| [Verifier](tracepilot/repair.py) | Scoped Java edits, temporary Git worktrees, compilation and JUnit contract checks |
| [Lab](lab/src/main/java/dev/tracepilot/) | Java 21 order service with Micrometer, OpenTelemetry and Prometheus exposition |

## Verification and scope

Run `python scripts/smoke.py` against a running console to exercise all three scenarios. The script creates and approves **lab records only**. It checks the downloadable patches without modifying your checkout. [Testing instructions](CONTRIBUTING.md) include model mocks, recovery and the real Java verifier.

| Probe | Reproduction | Expected correction |
| --- | --- | --- |
| `note` | Null note raises an exception | Return an empty label and preserve trimming |
| `fee` | Incorrect charge at the boundary | Include equality at the threshold |
| `total` | Multiplication yields a negative subtotal | Widen operands before multiplication |

The planner and reviewer are deterministic. Offline rules use two fixed edits per defect. Model runs use a separate tool loop with no edit menu. A strict Java expression grammar limits writes to one return statement in OrderService.java. The three faults and their contracts are known. The verifier checks one targeted test and a shared regression method containing six assertions. Pass rates describe these fixtures only.

TracePilot runs a single-user lab. A worktree separates files. It cannot safely contain arbitrary code. Read the [security model](SECURITY.md) before changing the edit boundary or sending evidence to a provider. This release has no production write access, PR bot or automatic deployment.

[MIT](LICENSE) · [Changelog](CHANGELOG.md)
