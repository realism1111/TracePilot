# Security model

Run this single-user lab on loopback. No authentication or tenant boundaries are included. Anyone with API access can read evidence, trigger jobs and approve experiments. Published ports in Compose bind to 127.0.0.1. Use synthetic data only.

Only trusted, repository-owned Java fixtures are supported. The model chooses a validated key. No generated shell commands, arbitrary source files or model-supplied Java statements are executed. A fresh Git repository and detached worktree isolate each trial from the checkout. The harness passes a restricted environment to Git and the JDK. The Compose console uses a non-root user, read-only root filesystem and resource limits. The verifier shares that container with the backend. Neither native execution nor a worktree is an untrusted-code sandbox. Do not expose the Docker socket.

Model requests include the fixture code and sample evidence. Use trusted endpoints, server-side secrets and TLS for remote connections. SQLite records and JSON exports can contain model responses. Keep them private. Patch review does not deploy code or authorize changes to another repository.

For sensitive reports use private vulnerability reporting if available. Otherwise open a minimal issue requesting a private contact channel without disclosing sensitive details.
