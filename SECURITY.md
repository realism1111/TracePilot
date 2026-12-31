# Security model

Run this single-user lab on loopback. No authentication or tenant boundaries are included. Anyone with API access can read evidence, trigger jobs and approve experiments. Published ports in Compose bind to 127.0.0.1. Use synthetic data only.

Only trusted, repository-owned Java fixtures are supported. The model can select a public method in the fixture and supply a return expression. The harness lexes a small set of Java atoms, rejects unknown syntax, separates tokens and builds the diff from the trusted source. The only callable operations in the grammar are zero-argument String helpers on the fixture parameter. Models cannot submit shell commands, control filesystem paths, edit tests or replace entire files. Only the two Java lab sources are readable. Do not expand this boundary to user repositories or execute unreviewed code. A fresh Git repository and detached worktree isolate each trial from the checkout. The harness passes a restricted environment to Git and the JDK. The Compose console uses a non-root user, read-only root filesystem and resource limits. The verifier shares that container with the backend. Neither native execution nor a worktree is an untrusted-code sandbox. Do not expose the Docker socket.

Model requests include the fixture code and sample evidence. Use trusted endpoints, server-side secrets and TLS for remote connections. SQLite records and JSON exports can contain model responses. Keep them private. Patch review does not deploy code or authorize changes to another repository.

For sensitive reports use private vulnerability reporting if available. Otherwise open a minimal issue requesting a private contact channel without disclosing sensitive details.
