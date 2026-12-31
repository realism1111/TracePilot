# Deployment / 部署手册

## Docker Compose

Use Compose v2 with BuildKit. The first build downloads public dependencies. The console binds to loopback. The order service runs only on the Compose network. Commands assume the repository root.

使用支持 BuildKit 的 Docker Compose v2。第一次构建需要访问公共镜像和依赖仓库。项目根目录运行以下命令。订单服务仅在容器网络中开放。

```bash
docker compose config --quiet
docker compose up --build --wait --wait-timeout 180
python scripts/smoke.py
docker compose logs --tail 50 console orders
docker compose down
```

The smoke test runs from the host and uses only Python 3.11+ standard libraries. It creates and approves fixture records. `WEB_PORT=8011` in `.env` changes the host port. Use `python scripts/smoke.py --url http://127.0.0.1:8011` accordingly. Records survive in the `history` volume.

验收脚本会在本地创建并批准三条模拟事件。修改宿主机端口可在 `.env` 中设置 `WEB_PORT`。停止容器后，命名卷 `history` 仍保留记录。

## Native / 原生部署

Install Python 3.11–3.13, JDK 21, Git, Maven 3.9 and Node.js 24. Ensure `java` and `javac` both refer to JDK 21. Build from a fresh checkout. A source ZIP works without a Git checkout because verification creates a temporary repository.

安装 Python 3.11–3.13、JDK 21、Git、Maven 3.9、Node.js 24。先配置虚拟环境。启动器会同时运行 Java 服务和 FastAPI，按 Ctrl+C 结束。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
mvn.cmd -B -ntp -f lab/pom.xml package
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe scripts/start.py
```

### Linux / macOS

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
mvn -B -ntp -f lab/pom.xml package
npm --prefix frontend ci
npm --prefix frontend run build
python scripts/start.py
```

- [Console / 工作台](http://127.0.0.1:8010/) · [API](http://127.0.0.1:8010/docs) · [Status / 健康检查](http://127.0.0.1:8010/api/health)
- [Native orders / 订单服务](http://127.0.0.1:8091/actuator/health) · [Prometheus exposition / 指标](http://127.0.0.1:8091/actuator/prometheus)

For separate processes run `java -jar lab/target/orders.jar` and `python -m uvicorn tracepilot.api:app --host 127.0.0.1 --port 8010` in separate terminals. Keep one ASGI worker per database. The client is served from `frontend/dist`. Rebuild after Vue changes. For development `npm --prefix frontend run dev` proxies `/api` to port 8010.

可独立启动两个进程。每个 SQLite 文件只允许一个后端进程。页面由 FastAPI 加载已构建的静态文件，修改 Vue 源码后需要重新构建。

## Model profiles / 模型配置

See [autonomous tools and live checks](autonomous.md) for tool calling and JSON Schema profiles. 参见[自主工具与实测步骤](autonomous.md)。

Leave all keys unset for rules. For model calls, configure one or more OpenAI-compatible services on the server. Use a base URL including `/v1`. TracePilot appends `/chat/completions` and expects a single native tool call by default. Set the profile protocol to `schema` for compatible constrained JSON servers. URL and model enable the profile. Keys are optional when a local provider allows anonymous requests.

模型由独立推理服务加载。将完整模型或后训练权重部署到 vLLM 等兼容服务，再填写相应端点。工作台不会在进程内加载权重。密钥只在服务端配置。默认使用原生工具调用，支持结构化输出的服务可设置 `LOCAL_PROTOCOL=schema` 等。

| Profile | Base URL | Served model ID | Credential |
| --- | --- | --- | --- |
| Hosted / 云端 | `API_URL` | `API_MODEL` | `API_KEY` |
| Local / 本地 | `LOCAL_URL` | `LOCAL_MODEL` | `LOCAL_KEY` |
| Post-trained / 后训练 | `TUNED_URL` | `TUNED_MODEL` | `TUNED_KEY` |

Copy [.env.example](../.env.example) to `.env` for Compose. Native execution reads environment variables from the shell. Restart after configuration changes. Example using two existing services on the host:

Compose 自动读取 `.env`。原生方式请在启动前设置环境变量，例如在 PowerShell 中接入两个已运行的模型服务。

```powershell
$env:LOCAL_URL="http://127.0.0.1:8000/v1"
$env:LOCAL_MODEL="orders-base"
$env:TUNED_URL="http://127.0.0.1:8002/v1"
$env:TUNED_MODEL="orders-sft"
.\.venv\Scripts\python.exe scripts/start.py
```

Inside Compose use a secured, reachable endpoint such as `http://host.docker.internal:8000/v1`. A host process bound only to loopback may be unreachable from Linux containers. External inference transmits example source and observations. Do not use private data.

容器中的 `127.0.0.1` 指向容器自身。请确认模型服务可被容器访问。外部推理会传输示例源码和故障证据，请不要接入敏感数据。

## MCP and observability / 工具与遥测

Set `TOOL_TRANSPORT=mcp` to launch a short-lived MCP stdio server for the three read operations. The default `http` path reads the same samples directly. For native deployments run `python scripts/mcp_check.py` while orders is available. External MCP clients can start `python -m tracepilot.mcp_server` from the installed environment and provide `LAB_URL`.

设置 `TOOL_TRANSPORT=mcp` 可切换到 MCP stdio，提供日志、Span 和指标快照三个只读工具。HTTP 与 MCP 使用相同的 Trace ID。若要同时运行独立观测平台，在 Compose 的 `.env` 中设置 `ENABLE_OTLP=true`，再执行以下命令。

```bash
# Set ENABLE_OTLP=true in .env first
docker compose --profile observe up --build --wait
python scripts/smoke.py
python scripts/observe_check.py
docker compose --profile observe down
```

Inspect `lab_probes_total` in [Prometheus](http://127.0.0.1:9090/) and search the trace ID in [Jaeger](http://127.0.0.1:16686/). The diagnostic tools read an in-process snapshot of the same telemetry. The optional stores provide independent inspection.

## Troubleshooting / 排错

| Symptom / 现象 | Check / 处理 |
| --- | --- |
| `orders=false` | Verify port 8091, Java logs and `LAB_URL`. Check the order process first. |
| `runner=false` | Build the Maven package. Verify JDK, Git and `lab/target/junit.jar`. |
| `context_budget` | Raise the request budget or switch to offline rules. |
| `invalid_tool_call` / `invalid` | Check the model's JSON instructions and served ID. The system fails closed. |
| `HTTPStatusError` after a long pause | The lab stores up to 256 recent samples in memory. Start a new run if the sample expired or orders restarted. |
| `blocked` | Inspect the last event. One attempt with the faulty control is expected to stop. |
