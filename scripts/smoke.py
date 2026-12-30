"""Exercise a running lab and export each approved patch without applying it."""

import argparse
import json
from urllib.request import ProxyHandler, Request, build_opener


def smoke(url):
    client = build_opener(ProxyHandler({}))

    def request(path, body=None):
        req = Request(
            url + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with client.open(req, timeout=150) as response:
            return response.read().decode()

    health = json.loads(request("/api/health"))
    assert health["orders"] and health["runner"]
    assert "/assets/" in request("/")
    for case in ["note", "fee", "total"]:
        key = json.loads(request("/api/jobs", {"case": case, "control": case == "fee"}))["id"]
        path = f"/api/jobs/{key}"
        final = json.loads(request(path + "/stream").strip().splitlines()[-1][6:])
        assert final["status"] == "pending", final["events"]
        assert not final["baseline"]["target"] and final["baseline"]["regression"]
        assert final["checks"][-1]["target"] and final["checks"][-1]["regression"]
        assert len(final["checks"]) == (2 if case == "fee" else 1)
        assert final["evidence"]["metrics"]["failed"]
        request(path + "/approve", {})
        assert request(path + "/patch") == final["patch"]
        print(case, final["transport"], final["tried"], "PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8010")
    smoke(parser.parse_args().url.rstrip("/"))
