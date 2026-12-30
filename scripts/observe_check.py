"""Verify scraped order counters and exported spans after the Compose smoke test."""

import json
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

client = build_opener(ProxyHandler({}))


def get(port, path):
    with client.open(f"http://127.0.0.1:{port}{path}", timeout=4) as r:
        return json.load(r)


trace = get(8010, "/api/jobs")[0]["trace"]
for _ in range(20):
    try:
        samples = get(9090, "/api/v1/query?query=lab_probes_total")["data"]["result"]
        spans = get(16686, "/api/traces/" + trace)["data"][0]["spans"]
        if samples and any(s["operationName"].startswith("OrderService.") for s in spans):
            print("Prometheus counter and Jaeger order span found.")
            break
    except (URLError, IndexError, TypeError, KeyError):
        pass
    time.sleep(2)
else:
    raise SystemExit("Missing counter or order span")
