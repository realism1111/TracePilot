# Contributing

Follow the [native setup](docs/deployment.md) and install the dev extras. Use a separate branch. Add a regression test and update both READMEs for user-facing changes.

```bash
mvn -B -ntp -f lab/pom.xml package
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
npm --prefix frontend ci
npm --prefix frontend run build
```

The Python tests compile Java and run the JUnit console. They fail if the Maven-built runner is missing. Model calls are mocked. With the native stack running, use `python scripts/mcp_check.py` and `python scripts/smoke.py`. The Compose job runs the same smoke suite through MCP and verifies Prometheus and Jaeger.

A new fixture needs a reproducible input, the expected result, one intentionally defective method, at least one permitted fix and an inadequate control. Keep both the target failure and the shared regression check. Do not add a generic shell or patch execution tool. Exclude credentials, local databases, traces, third-party binaries and model weights from commits.
