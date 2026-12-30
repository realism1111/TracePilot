"""Launch the packaged Java lab and the console together on loopback."""

import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import uvicorn

ROOT = Path(__file__).resolve().parents[1]


def launch():
    os.chdir(ROOT)
    for binary in ("java", "javac", "git"):
        if not shutil.which(binary):
            raise SystemExit(f"Missing {binary}. Install JDK 21 and Git.")
    for artifact in ["lab/target/junit.jar", "lab/target/orders.jar", "frontend/dist/index.html"]:
        if not Path(artifact).exists():
            raise SystemExit(f"Build first. Missing {artifact}. See docs/deployment.md")
    os.environ["LAB_URL"] = "http://127.0.0.1:8091"
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"PATH", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "TMPDIR", "LANG", "HOME"}
    }
    process = subprocess.Popen(["java", "-Xmx384m", "-jar", "lab/target/orders.jar"], env=env)
    client = build_opener(ProxyHandler({}))
    try:
        for _ in range(90):
            if process.poll() is not None:
                raise SystemExit("Order service stopped. Check Java and port 8091.")
            try:
                with client.open(os.environ["LAB_URL"] + "/actuator/health", timeout=2) as r:
                    if b'"UP"' in r.read():
                        break
            except URLError:
                pass
            time.sleep(0.5)
        else:
            raise SystemExit("Orders health check timed out.")
        uvicorn.run("tracepilot.api:app", host="127.0.0.1", port=8010)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    launch()
