# TracePilot

[![CI](https://github.com/realism1111/TracePilot/actions/workflows/ci.yml/badge.svg)](https://github.com/realism1111/TracePilot/actions/workflows/ci.yml)

[English](README.md) · **简体中文** · [部署与模型接入](docs/deployment.md) · [系统架构](docs/architecture.md) · [开发与测试](CONTRIBUTING.md)

**基于 Agent Harness 的多智能体故障诊断与自动修复实验平台**

触发一个可复现的 Java 订单故障，沿着 Trace ID 找到日志、调用链和指标。工作台会显示修复前后的编译与测试结果、代码差异以及每个角色的执行记录。默认使用离线规则，无需大模型密钥。

![TracePilot 中文故障实验室](docs/assets/zh.png)

## 快速启动

```bash
git clone https://github.com/realism1111/TracePilot.git
cd TracePilot
docker compose up --build --wait
```

打开[中文工作台](http://127.0.0.1:8010/?lang=zh)和 [API 文档](http://127.0.0.1:8010/docs)。没有 Docker 时可用[原生部署流程](docs/deployment.md)。运行 `docker compose down` 停止服务，历史记录保存在命名卷中。

### 推荐演示

1. 进入“运行配置”，选择离线规则、两次尝试，勾选首次使用错误补丁。
2. 返回实验室，选择“免运费边界错误”，触发诊断。
3. 原始实现对恰好 5000 分的订单仍收取 499 分运费。第一次候选改为全部免运费，目标用例通过，但低于门槛的回归用例失败。
4. 第二次候选把 `>` 改为 `>=`。两项测试通过后进入人工审核。批准后可下载补丁，拒绝则保留记录。线上服务和仓库文件均不会被改写。

![空备注故障的调用链、测试与补丁审核](docs/assets/review.png)

## 系统架构

```mermaid
flowchart TD
    A[Vue 工作台] <-->|REST 与 SSE| B[FastAPI]
    B <-->|检查点| C[(SQLite)]
    B --> D[LangGraph 任务编排]
    D --> E[触发 Spring Boot 故障]
    E --> F[按 Trace ID 采集证据]
    F <-->|HTTP 或 MCP| G[异常日志 · 调用链 · 指标]
    F --> H[诊断角色定位方法]
    H --> I[编译原始代码并复现]
    I --> J[修复角色选择候选补丁]
    J --> K[临时 Git 工作区]
    K --> L[javac 编译与 JUnit 验证]
    L -->|失败且有预算| J
    L -->|通过| M[审核角色复核]
    M --> N[人工审批与补丁下载]
```

| 模块 | 实现 |
| --- | --- |
| [前端](frontend/src/) | Vue 3、TypeScript、实时轨迹、事件记录、评估报告与 JSON 导出 |
| [执行框架](tracepilot/harness.py) | LangGraph 编排、节点检查点、暂停与恢复、失败反馈和预算控制 |
| [模型策略](tracepilot/policy.py) | 离线规则、API、本地模型服务、后训练模型服务 |
| [证据工具](tracepilot/tools.py) | HTTP 或 MCP stdio 关联日志、Span 与指标快照 |
| [验证器](tracepilot/repair.py) | 临时 Git Worktree、受限代码修改、JDK 21、JUnit 5 |
| [故障环境](lab/src/main/java/dev/tracepilot/) | Spring Boot、Micrometer、OpenTelemetry，可选 Prometheus 和 Jaeger |

## 验收范围

运行中的服务可用 `python scripts/smoke.py` 验收。脚本创建并批准三个实验记录，读取补丁并验证内容。它不会把补丁应用到源码。

| 场景 | 触发条件 | 修复目标 |
| --- | --- | --- |
| 空备注异常 | 空对象调用 `strip()` | 处理空值且保留正常去空格行为 |
| 免运费边界 | 金额恰好达到门槛 | 包含等号且保留下限收费 |
| 订单金额溢出 | 两个 int 先相乘再转 long | 乘法前提升精度 |

本版本围绕一个订单服务构建。规划和审核使用确定性逻辑，诊断和修复角色可调用模型。每个已知缺陷有两种允许的修改，验证器运行该缺陷的目标测试及包含六条断言的共享回归测试。工作台通过率只反映这些实验记录，不能推断任意代码仓库上的自动修复能力。

仅供单用户本地实验。Git 工作区用于文件隔离，禁止扩展为任意代码执行入口。具体边界见[安全说明](SECURITY.md)。项目采用 [MIT 许可](LICENSE)。
