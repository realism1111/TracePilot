# Model-led repair / 模型自主修复

Use [deployment](deployment.md) to build the lab. **Rules** is a deterministic control with two known edits per fixture. Select **API**, **Local model** or **Tuned model** to run the autonomous loop. The browser never supplies an inference URL, API key, shell command or file path.

按[部署指南](deployment.md)启动实验室。离线规则保留原有的候选补丁对照实验。选择 API、本地或后训练模型才会调用自主工具循环。模型服务由用户在服务端指定，仓库不附带权重。

## Connect / 接入

Each profile uses its own `_URL`, `_MODEL`, optional `_KEY` and `_PROTOCOL`. The prefix is `API`, `LOCAL` or `TUNED`. Base URLs include `/v1`. Restart the backend after changes.

- `tools` (default) sends OpenAI-compatible `tools` and `tool_choice=required`. Return exactly one function call per turn.
- `schema` uses `response_format.json_schema` with `oneOf` and optional regex patterns. Suitable for compatible llama.cpp servers. Servers limited to a smaller schema subset should use native tools instead.

每个配置使用独立前缀。原生函数调用使用 `tools`，支持 JSON Schema 约束解码的服务可选择 `schema`。两种协议都由模型选择工具，不会自动切回规则策略。配置变更后需重启后端。

Example with a locally served GGUF model. Use a compatible llama.cpp build, a trusted model file and loopback networking. The short model name must match `LOCAL_MODEL`.

```bash
llama-server -m /path/to/model.gguf --host 127.0.0.1 --port 8112 -c 4096 -np 1 -a qwen-coder
```

In a second terminal, with the project's environment active and build complete, launch the console.

```bash
LOCAL_URL=http://127.0.0.1:8112/v1 LOCAL_MODEL=qwen-coder LOCAL_PROTOCOL=schema python scripts/start.py
```

PowerShell

```powershell
$env:LOCAL_URL="http://127.0.0.1:8112/v1"
$env:LOCAL_MODEL="qwen-coder"
$env:LOCAL_PROTOCOL="schema"
.\.venv\Scripts\python.exe scripts/start.py
```

Select the local model and an incident in the console or run the following from another terminal. The command invokes the provider and may incur charges. A successful incident remains pending human review.

在网页选择本地模型，或者另开终端执行以下命令。它会实际调用所选模型，可能产生费用。成功后保留待审核状态，不自动批准补丁。

```bash
python scripts/model_check.py --profile local --case fee
```

## Tool contract / 工具协议

| Tool | Arguments | Result |
| --- | --- | --- |
| `read_logs` | none | Observed and expected results plus stack frames |
| `read_spans` | none | Trace parent, method and duration |
| `read_metrics` | none | Probe failure and counter |
| `search_code` | `query` | Up to eight literal matches in the two Java files |
| `read_file` | `file` | Numbered OrderService.java or Orders.java, capped at 4,200 characters |
| `propose_patch` | `method`, `expression`, `reason` | A single return-expression replacement, compiled and tested in a temporary worktree |

The graph starts the chosen probe. The model chooses the investigation order and may omit optional evidence. It must see logs and OrderService.java before proposing an edit. TracePilot supplies the current observations on each request, records calls at graph boundaries and bounds the run to 12 model calls. Search is limited to one query per incident. Source files and telemetry are read once. MCP or HTTP transports serve telemetry. The other tools run inside the harness.

The model writes an expression using existing parameters, numeric literals, null, empty string, selected String helpers, casts, comparisons, arithmetic or a conditional. The backend reconstructs the change from validated tokens. It never passes a raw model diff to Git or accepts generated tests. No model can approve a patch. Hardware, model and decoding settings affect outcomes.

A failed compile or test returns diagnostics and a new attempt, up to the configured limit (1–4). For an overflow-sized expected integer and failed multiplication, the harness suggests Java numeric promotion and schema mode constrains the next expression to start with a long literal. This is an explicit repair heuristic. Known business contracts are present in the prompt. The model still has to construct a working expression. Repeated calls, invalid arguments and exhausted budgets stop the loop. No claim of general software repair performance is made.

工作流只负责触发故障和强制验证。模型决定取证顺序，至少需要读取日志和订单源码。最多调用 12 次模型，允许 1–4 次实际编译。表达式必须通过词法校验，只能替换一个方法的返回值，不能修改测试、执行命令或写任意文件。若乘法测试的期望值超出 int 范围，系统提供 Java 数值提升提示，结构化输出模式进一步要求重试表达式以 long 字面量开头。这是针对实验场景的显式启发式规则。模型需自行生成通过测试的代码。该实验不能代表通用代码修复能力。

## Reproducibility / 复现边界

`python -m pytest tests/test_agent.py -q` uses scripted provider responses with real compilation and JUnit checks, including a compile error, a regression failure and a new successful expression absent from the rule menu. `scripts/smoke.py` remains an offline control. Use `scripts/model_check.py` for live runs. Record the model revision, quantization, protocol and sampling settings alongside exported JSON.

自动化测试中模型响应可控，Java 编译和 JUnit 实际执行。离线对照与真实推理需分别验收。诊断文字来自模型，可能出错，审核时应核对实际代码、日志和测试结果。
