"""Run a live endpoint with no preset edits and leave successful patches pending review."""

import argparse
import json
from urllib.request import ProxyHandler, Request, build_opener


def run(url, profile, case):
    client = build_opener(ProxyHandler({}))
    payload = json.dumps(dict(case=case, model=profile, attempts=4)).encode()
    req = Request(url + "/api/jobs", data=payload, headers={"Content-Type": "application/json"})
    with client.open(req, timeout=15) as response:
        key = json.load(response)["id"]
    print("Incident", key, case, profile, flush=True)
    with client.open(url + f"/api/jobs/{key}/stream", timeout=200) as response:
        seen = 0
        for line in response:
            if line.startswith(b"data: "):
                job = json.loads(line[6:])
                for event in job["events"][seen:]:
                    print(event["node"], event["message"], event["ms"], "ms", flush=True)
                seen = len(job["events"])
    if job["status"] != "pending":
        raise SystemExit(f"Stopped at {job['status']}. Inspect the incident before retrying.")
    assert not job["baseline"]["target"] and job["baseline"]["regression"]
    assert all(job["checks"][-1][key] for key in ("compile", "target", "regression"))
    assert job["proposals"] and {"read_logs", "read_file", "propose_patch"} <= {
        c["name"] for c in job["calls"]
    }
    print(job["patch"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://127.0.0.1:8010")
    p.add_argument("--profile", choices=["local", "api", "tuned"], default="local")
    p.add_argument("--case", choices=["fee", "note", "total"], default="fee")
    args = p.parse_args()
    run(args.url.rstrip("/"), args.profile, args.case)
