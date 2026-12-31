# Runtime architecture / 执行架构

[English overview](../README.md) · [中文架构图](../README.zh-CN.md)

```mermaid
stateDiagram-v2
    [*] --> plan
    plan --> agent : model
    agent --> agent : tool observation
    agent --> baseline : first proposal
    agent --> verify : revision
    verify --> agent : model retry
    plan --> collect : rules
    collect --> diagnose
    diagnose --> baseline
    baseline --> verify : model
    baseline --> code : rules
    code --> verify
    verify --> code : failed and budget available
    verify --> blocked : exhausted
    verify --> review : target and regression pass
    review --> pending
    pending --> approved
    pending --> rejected
```

**Autonomous mode.** See [model loop](autonomous.md). The controller checks tool arguments, budget and source scope. It does not compare the model's method name with a known answer. Only the original target test and shared regression suite determine whether a generated change works. The model receives bounded observations, the latest feedback and relevant source snippets. The budget counts serialized request bytes plus 320 output units per call.

**模型模式**　定位依据来自工具观测。模型生成新表达式，系统重新构建 diff 并执行真实编译与测试。具体约束见[模型指南](autonomous.md)。以下固定编排描述适用于离线规则。

**Offline execution.** Each incident is a LangGraph run. The planner issues one fixed order probe. Collection fetches immutable observations for a single trace. The diagnostic role chooses a method. A lab oracle blocks wrong locations. A failing target test and passing regression test are preconditions for attempting repair. The coding role selects an allowed edit. A retry receives the previous test outcomes and cannot select the same edit again. The reviewer checks both versions. Only a pending incident accepts a human decision.

**执行过程**　每次运行只触发一个故障。诊断角色给出方法名，实验环境按已知答案校验。原始目标测试应失败，普通回归测试应通过。修复角色选择许可范围内的修改，失败后携带测试反馈重新选择。重复候选会被排除。审核角色检查前后测试结果，再交给用户处理。

**Persistence.** A SQLite row holds the latest state plus a list of completed steps. The task may pause at any graph boundary. Restart turns interrupted jobs into paused jobs. Resume uses the next saved node. An in-flight node may execute again after a crash, including a paid model call. There is no exactly-once guarantee. Two threads can run jobs, with six admitted at most. History and statistics cover the latest 100 records.

**恢复与限制**　每个节点结束时持久化。暂停在节点边界生效，无法立即中断正在运行的 Java 进程。恢复时从最近检查点继续，崩溃时未保存的操作可能重跑。历史页展示最近 100 次，数据库不自动清理。

| Route | Effect |
| --- | --- |
| `GET /api/health` | Check service and available profiles |
| `POST /api/jobs` | Create a job with `{"case":"fee","model":"rules","control":true,"attempts":2}` |
| `GET /api/jobs` | Recent records |
| `GET /api/jobs/{id}` | Current snapshot including evidence and proposed diff |
| `GET /api/jobs/{id}/stream` | SSE snapshots until the job stops or pauses |
| `POST /api/jobs/{id}/{action}` | `pause`, `resume`, `approve` or `reject` |
| `GET /api/jobs/{id}/patch` | Download a reviewed diff after approval |

The API never applies patches or opens pull requests. Approval controls the download endpoint. Diffs remain visible in review and JSON exports.
