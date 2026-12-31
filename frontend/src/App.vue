<script setup lang="ts">
import { watch, ref, computed, onMounted, onUnmounted } from "vue";
import {
  FlaskConical,
  Activity,
  Layers3,
  BarChart3,
  Settings2,
  ChevronRight,
  CircleCheck,
  ArrowRight,
  FileWarning,
  Truck,
  Calculator,
  Play,
  Download,
  RotateCcw,
  Pause,
  Waypoints,
  Globe2,
  Terminal,
  GitBranch,
  RefreshCw,
  Check,
  X,
  GitPullRequest,
  Menu,
  Cpu,
  ExternalLink,
} from "lucide-vue-next";
type CheckResult = {
  target: boolean | null;
  feedback?: string;
  regression: boolean | null;
  compile: boolean;
  ms: number;
};
type Job = {
  calls?: {
    name: string;
    args: Record<string, string>;
    result: string;
    reserved: number;
  }[];
  proposals?: {
    method: string;
    line: number;
    expression: string;
    reason: string;
  }[];
  observations?: Record<string, unknown>;
  files?: Record<string, string>;
  id: string;
  case: string;
  status: string;
  model: string;
  trace?: string;
  created: number;
  updated: number;
  next: string;
  reason?: string;
  method?: string;
  events: {
    node: string;
    message: string;
    ms: number;
    time: number;
    to: string;
  }[];
  tried: string[];
  patch?: string;
  checks: CheckResult[];
  baseline?: CheckResult;
  reserved: number;
  budget: number;
  transport?: string;
  evidence?: {
    logs: { time: string; message: string; stack: string };
    spans: { parent: string; child: string; method: string; micros: number };
    metrics: { count: number; failed: boolean };
  };
};
const zh = ref(
  (new URLSearchParams(location.search).get("lang") ||
    localStorage.getItem("lang")) !== "en",
);
const t = (cn: string, en: string) => (zh.value ? cn : en);
function language() {
  zh.value = !zh.value;
  localStorage.setItem("lang", t("zh", "en"));
  document.documentElement.lang = t("zh-CN", "en");
}
const page = ref("lab"),
  open = ref(false),
  busy = ref(false),
  err = ref(""),
  selected = ref("note"),
  model = ref("rules"),
  attempts = ref(2),
  control = ref(false),
  budget = ref(64000);
const runs = ref<Job[]>([]),
  current = ref<Job>(),
  health = ref<{
    orders: boolean;
    runner: boolean;
    models: string[];
    transport: string;
  }>();
watch(model, () => {
  if (model.value === "rules") attempts.value = Math.min(2, attempts.value);
});
const online = computed(() => health.value?.orders && health.value.runner);
const nav = computed(
  () =>
    [
      ["lab", FlaskConical, t("故障实验室", "Fault lab")],
      ["history", Layers3, t("事件记录", "Incidents")],
      ["stats", BarChart3, t("评估报告", "Evaluation")],
      ["settings", Settings2, t("运行配置", "Configuration")],
    ] as const,
);
const cases = computed(() => [
  {
    id: "note",
    icon: FileWarning,
    title: t("空备注异常", "Null order note"),
    type: "NullPointerException",
    code: "label(null)",
    desc: t(
      "订单未填写备注时，标签生成失败。",
      "Orders without a note fail during label generation.",
    ),
  },
  {
    id: "fee",
    icon: Truck,
    title: t("免运费边界错误", "Shipping threshold"),
    type: "Boundary error",
    code: "deliveryFee(5000)",
    desc: t(
      "订单金额刚好达到免运费门槛，仍被收取运费。",
      "Orders at the exact threshold are charged a delivery fee.",
    ),
  },
  {
    id: "total",
    icon: Calculator,
    title: t("订单金额溢出", "Subtotal overflow"),
    type: "Integer overflow",
    code: "subtotal(1500000000, 2)",
    desc: t(
      "高单价商品结算时，订单小计出现负数。",
      "A high unit price produces a negative subtotal.",
    ),
  },
]);
const title = (id: string) => cases.value.find((c) => c.id === id)?.title;
const labels = computed<Record<string, string>>(() => ({
  running: t("执行中", "Running"),
  paused: t("已暂停", "Paused"),
  failed: t("运行失败", "Failed"),
  blocked: t("已拦截", "Blocked"),
  pending: t("待审核", "Review"),
  approved: t("已批准", "Approved"),
  rejected: t("已拒绝", "Rejected"),
  agent: t("自主工具调用", "Agent tool call"),
  plan: t("触发故障", "Trigger probe"),
  collect: t("采集遥测证据", "Collect evidence"),
  diagnose: t("分析根因", "Diagnose"),
  baseline: t("复现原始缺陷", "Verify baseline"),
  code: t("生成补丁", "Propose edit"),
  verify: t("编译与回归", "Compile & test"),
  review: t("检查修复结果", "Check repair"),
  rules: t("离线规则", "Offline rules"),
  api: "API",
  local: t("本地模型", "Local model"),
  tuned: t("后训练模型", "Tuned model"),
}));
const roles: Record<string, string> = {
  agent: "Agent",
  plan: "Planner",
  collect: "Diagnostic",
  diagnose: "Diagnostic",
  baseline: "Verifier",
  code: "Coding",
  verify: "Verifier",
  review: "Reviewer",
};
const stamp = (s: number) =>
  new Date(s * 1000).toLocaleString(t("zh-CN", "en-GB"), { hour12: false });
const duration = (r: Job) =>
  (r.events.reduce((a, b) => a + b.ms, 0) / 1000).toFixed(2) + " s";
const verified = (r: Job) =>
  ["pending", "approved", "rejected"].includes(r.status);
const complete = computed(() =>
  runs.value.filter(
    (j) => verified(j) || j.status === "blocked" || j.status === "failed",
  ),
);
const recent = computed(() =>
  page.value === "lab" ? runs.value.slice(0, 4) : runs.value,
);
const rows = computed(() =>
  [...new Set(complete.value.map((r) => r.model))].map((m) => {
    const done = complete.value.filter((r) => r.model === m);
    return {
      model: m,
      count: done.length,
      pass: done.filter(verified).length,
      baseline: done.filter((r) => r.baseline && !r.baseline.target).length,
      avg: (
        done.reduce((a, b) => a + parseFloat(duration(b)), 0) / done.length
      ).toFixed(1),
    };
  }),
);
let stream: EventSource | undefined;
async function api<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!r.ok) throw Error((await r.json()).detail || String(r.status));
  return r.json();
}
async function load() {
  try {
    const [h, data] = await Promise.all([
      api<NonNullable<typeof health.value>>("health"),
      api<Job[]>("jobs"),
    ]);
    health.value = h;
    runs.value = data;
    err.value = "";
  } catch {
    err.value = t("无法连接服务，请检查后端。", "Check the API connection.");
  }
}
function go(id: string) {
  page.value = id;
  open.value = false;
  stream?.close();
  err.value = "";
  void load();
}
function update(job: Job) {
  current.value = job;
  runs.value = [job, ...runs.value.filter((r) => r.id !== job.id)]
    .sort((a, b) => b.created - a.created)
    .slice(0, 100);
}
async function show(key: string) {
  stream?.close();
  open.value = false;
  err.value = "";
  try {
    const j = await api<Job>("jobs/" + key);
    update(j);
    page.value = "job";
    if (j.status === "running") {
      const source = new EventSource("/api/jobs/" + key + "/stream");
      stream = source;
      source.onmessage = (e) => {
        const body = JSON.parse(e.data);
        update(body);
        err.value = "";
        if (body.status !== "running") source.close();
      };
      source.onerror = () => {
        err.value = t(
          "事件流中断，正在重新连接。",
          "Reconnecting to the event stream.",
        );
      };
    }
  } catch {
    err.value = t("读取事件失败。", "Unable to read incident.");
  }
}
async function act(action = "") {
  if (busy.value) return;
  busy.value = true;
  err.value = "";
  try {
    const r = await api<{ id: string }>(
      action ? "jobs/" + current.value?.id + "/" + action : "jobs",
      action
        ? {}
        : {
            model: model.value,
            case: selected.value,
            attempts:
              model.value === "rules"
                ? Math.min(2, attempts.value)
                : attempts.value,
            control: control.value && model.value === "rules",
            budget: budget.value,
          },
    );
    await show(r.id);
  } catch {
    err.value = t(
      "请求未完成，请检查配置并刷新状态。",
      "Request failed. Check settings and refresh.",
    );
  } finally {
    busy.value = false;
  }
}
function exportData() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          page.value === "job" ? current.value : runs.value,
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download =
    "tracepilot-" +
    (page.value === "job" ? current.value?.id : "runs") +
    ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
onMounted(() => {
  document.documentElement.lang = t("zh-CN", "en");
  load();
});
onUnmounted(() => stream?.close());
</script>
<template>
  <div class="shell">
    <div v-if="open" class="mask" @click="open = false"></div>
    <aside :class="{ open }">
      <a class="brand" href="/"
        ><img src="/mark.svg" width="34" height="34" alt="" />TracePilot</a
      >
      <div class="kicker">{{ t("工作空间", "WORKSPACE") }}</div>
      <button
        v-for="[id, icon, name] in nav"
        :key="id"
        class="nav"
        :class="{ active: page === id || (page === 'job' && id === 'history') }"
        @click="go(id)"
      >
        <component :is="icon" />{{ name }}
        <small v-if="id === 'history'">{{ runs.length }}</small>
      </button>
      <div class="recent" v-if="runs.length">
        <div class="kicker">{{ t("最近事件", "RECENT INCIDENTS") }}</div>
        <button v-for="r in runs.slice(0, 4)" :key="r.id" @click="show(r.id)">
          <i class="dot" :class="r.status"></i>{{ title(r.case) }}
        </button>
      </div>
      <div class="lower">
        <div class="status">
          <i class="dot" :class="online ? 'approved' : 'blocked'"></i
          >{{
            online
              ? t("实验环境就绪", "Lab ready")
              : t("检查实验环境", "Check services")
          }}<small>v0.2.0</small>
        </div>
        <a href="/docs" target="_blank"
          ><Terminal /> API {{ t("文档", "docs") }}<ExternalLink
        /></a>
      </div>
    </aside>
    <main>
      <header>
        <button class="menu" @click="open = true" aria-label="Menu">
          <Menu /></button
        ><span>TracePilot</span><ChevronRight /><b>{{
          nav.find((n) => n[0] === page)?.[2] || t("事件详情", "Incident")
        }}</b>
        <div class="spacer"></div>
        <button class="lang" @click="language">
          <Globe2 />{{ t("English", "简体中文") }}</button
        ><button
          @click="page === 'job' && current ? show(current.id) : load()"
          :aria-label="t('刷新', 'Refresh')"
        >
          <RefreshCw />
        </button>
      </header>
      <div class="wrap">
        <div v-if="err" class="error">{{ err }}</div>
        <template v-if="page === 'lab'">
          <div class="intro">
            <div>
              <h1>{{ t("故障实验室", "Fault lab") }}</h1>
              <p>
                {{
                  t(
                    "在隔离工作区复现订单故障，跟踪诊断过程，审核修复补丁。",
                    "Reproduce an order defect, inspect its evidence and review the tested patch.",
                  )
                }}
              </p>
            </div>
            <button class="outline" @click="go('settings')">
              <Settings2 />{{ t("运行配置", "Configure") }}
            </button>
          </div>
          <section class="hero">
            <div class="hero-head">
              <div>
                <span class="signal"></span> ORDER SERVICE
                <span class="sep">/</span>
                {{ t("诊断链路", "REPAIR PIPELINE") }}
              </div>
              <span>Java 21 · Spring Boot</span>
            </div>
            <div class="flow">
              <template
                v-for="([i, l, s], index) in [
                  [Activity, t('故障触发', 'Probe'), 'Orders'],
                  [Waypoints, t('根因分析', 'Diagnose'), 'Diagnostic'],
                  [GitBranch, t('补丁生成', 'Repair'), 'Coding'],
                  [CircleCheck, t('回归验证', 'Verify'), 'JUnit 5'],
                ]"
                :key="index"
              >
                <div v-if="index" class="link"><i></i></div>
                <div class="stage">
                  <div class="glyph"><component :is="i" /></div>
                  <strong>{{ l }}</strong><span>{{ s }}</span>
                </div>
              </template>
            </div>
          </section>
          <h2>{{ t("选择故障场景", "Choose a fault") }}<small>03</small></h2>
          <div class="cards">
            <button
              class="card"
              v-for="c in cases"
              :key="c.id"
              :aria-pressed="selected === c.id"
              :class="{ chosen: c.id === selected }"
              @click="selected = c.id"
            >
              <div class="row">
                <div class="badge" :class="c.id">
                  <component :is="c.icon" />
                </div>
                <div class="radio"><Check v-if="selected === c.id" /></div>
              </div>
              <h3>{{ c.title }}</h3>
              <p>{{ c.desc }}</p>
              <code>{{ c.code }}</code>
            </button>
          </div>
          <div class="launch">
            <Cpu /><select aria-label="Model" v-model="model">
              <option
                v-for="m in ['rules', 'api', 'local', 'tuned']"
                :key="m"
                :value="m"
                :disabled="!health?.models.includes(m)"
              >
                {{ labels[m] }}
              </option>
            </select>
            <span class="limit"
              >{{ t("最多尝试", "Attempts") }} {{ attempts }}
              {{ t("次", "") }}</span
            >
            <button class="primary" @click="act()" :disabled="busy || !online">
              <Play />{{ t("触发故障并诊断", "Run diagnosis") }}
            </button>
          </div>
          <p v-if="!online" class="error">
            {{
              t(
                "请检查订单服务与 JUnit 运行环境。",
                "Check the orders service and JUnit runner.",
              )
            }}
          </p>
        </template>
        <template v-if="page === 'stats' || page === 'history'">
          <div class="intro">
            <div>
              <h1>
                {{
                  page === "stats"
                    ? t("评估报告", "Evaluation")
                    : t("事件记录", "Incidents")
                }}
              </h1>
              <p>
                {{
                  t(
                    "最近 100 次本地运行，耗时仅统计执行步骤。",
                    "Last 100 runs. Durations include active steps only.",
                  )
                }}
              </p>
            </div>
            <button
              class="outline"
              :disabled="!runs.length"
              @click="exportData"
            >
              <Download />JSON
            </button>
          </div>
          <div v-if="page === 'stats'" class="panel">
            <h3>{{ t("按执行策略统计", "By policy") }}</h3>
            <p>
              {{
                t(
                  "统计已终止或已提交审核的任务。包含重复运行和失败对照，仅反映实验环境表现。",
                  "Includes terminal runs and pending reviews, including repeats and controls. Lab results only.",
                )
              }}
            </p>
            <div class="table">
              <table>
                <thead>
                  <tr>
                    <th
                      v-for="l in [
                        t('模型', 'Policy'),
                        t('完成数', 'Finished'),
                        t('成功复现', 'Reproduced'),
                        t('验证通过', 'Verified'),
                        t('通过率', 'Pass rate'),
                        t('平均耗时', 'Mean'),
                      ]"
                    >
                      {{ l }}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in rows">
                    <td>{{ labels[r.model] }}</td>
                    <td>{{ r.count }}</td>
                    <td>{{ r.baseline }}</td>
                    <td>{{ r.pass }}</td>
                    <td>{{ Math.round((100 * r.pass) / r.count) }}%</td>
                    <td>{{ r.avg }} s</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
        <template v-if="['lab', 'stats', 'history'].includes(page)">
          <h2>
            {{ t("运行记录", "Run history")
            }}<button v-if="page === 'lab'" @click="go('history')">
              {{ t("查看全部", "View all") }}<ArrowRight />
            </button>
          </h2>
          <div class="list">
            <div v-if="!runs.length" class="empty">
              <Layers3 />{{
                t(
                  "暂无记录，运行一次诊断后即可查看。",
                  "Start a diagnosis to see its results here.",
                )
              }}
            </div>
            <button v-for="r in recent" :key="r.id" @click="show(r.id)">
              <span class="pill" :class="r.status">{{
                labels[r.status]
              }}</span><b>{{ title(r.case) }}</b
              ><code>#{{ r.id.slice(0, 7) }}</code
              ><span>{{ labels[r.model] }}</span
              ><time>{{ stamp(r.created) }}</time
              ><ChevronRight />
            </button></div
        ></template>
        <template v-if="page === 'settings'">
          <h1>{{ t("运行配置", "Configuration") }}</h1>
          <div class="panel">
            <h3>{{ t("修复策略", "Repair policy") }}</h3>
            <label
              >{{ t("模型", "Model")
              }}<select v-model="model">
                <option
                  v-for="m in ['rules', 'api', 'local', 'tuned']"
                  :value="m"
                  :disabled="!health?.models.includes(m)"
                >
                  {{ labels[m] }}
                </option>
              </select></label
            >
            <label
              >{{ t("最大修复次数", "Maximum attempts")
              }}<select v-model="attempts">
                <option :value="1">1</option>
                <option :value="2">2</option>
                <option v-if="model !== 'rules'" :value="3">3</option>
                <option v-if="model !== 'rules'" :value="4">4</option>
              </select></label
            >
            <label v-if="model === 'rules'"
              >{{
                t(
                  "首次使用故意错误的补丁，测试失败反馈",
                  "Try a faulty edit first to exercise recovery",
                )
              }}<input type="checkbox" v-model="control"
            /></label>
            <label v-else
              >{{
                t(
                  "请求预算（输入字节与输出预留量）",
                  "Request budget (input bytes + allowance)",
                )
              }}
              {{ budget
              }}<input
                type="range"
                min="1000"
                max="160000"
                step="1000"
                v-model.number="budget"
            /></label>
            <p>
              {{
                t(
                  "离线规则使用内置补丁。模型模式可自主查证、定位方法并生成新的 Java 返回表达式。每次尝试都要通过编译和测试。",
                  "Offline rules use preset edits. Models inspect evidence, locate methods and write new Java return expressions. Every attempt is compiled and tested.",
                )
              }}
            </p>
          </div>
          <div class="panel">
            <h3>{{ t("服务连接", "Connections") }}</h3>
            <label v-for="m in ['api', 'local', 'tuned']"
              >{{ labels[m] }}
              <code>{{ m.toUpperCase() }}_URL / _MODEL / _KEY</code
              ><span>{{
                health?.models.includes(m)
                  ? t("已配置", "Configured")
                  : t("未配置", "Unset")
              }}</span></label
            >
            <label
              >{{ t("证据通道", "Evidence transport")
              }}<code>{{ health?.transport?.toUpperCase() }}</code></label
            >
            <p>
              {{
                t(
                  "在后端设置环境变量并重启。外部模型会收到实验日志和示例代码。",
                  "Set environment variables on the server and restart. External models receive fixture logs and source.",
                )
              }}
            </p>
          </div>
          <button class="primary" @click="go('lab')">
            {{ t("返回实验室", "Back to lab") }}<ArrowRight />
          </button>
        </template>
        <template v-if="page === 'job' && current">
          <div class="intro">
            <div>
              <h1>
                {{ title(current.case) }}
                <span class="pill" :class="current.status">{{
                  labels[current.status]
                }}</span>
              </h1>
              <p>
                #{{ current.id.slice(0, 8) }} · {{ labels[current.model] }} ·
                {{ duration(current) }} · {{ stamp(current.created) }}
              </p>
            </div>
            <div class="actions">
              <button class="outline" @click="exportData">
                <Download />JSON
              </button>
              <button
                v-if="current.status === 'running'"
                class="outline"
                @click="act('pause')"
              >
                <Pause />{{ t("暂停", "Pause") }}
              </button>
              <button
                v-else-if="current.status === 'paused'"
                class="primary"
                @click="act('resume')"
              >
                <Play />{{ t("继续", "Resume") }}
              </button>
              <button v-else class="outline" @click="go('lab')">
                <RotateCcw />{{ t("新建", "New run") }}
              </button>
            </div>
          </div>
          <div class="job-grid">
            <div class="panel timeline">
              <h3><Activity />{{ t("执行轨迹", "Execution trace") }}</h3>
              <div class="step" v-for="(event, i) in current.events" :key="i">
                <span class="node" :class="event.to"
                  ><Check v-if="!['failed', 'blocked'].includes(event.to)" /><X
                    v-else
                /></span>
                <div>
                  <b>{{ labels[event.node] }}</b><small
                    >{{ roles[event.node] }} · {{ event.ms }} ms</small
                  ><code
                    v-if="
                      ['blocked', 'failed'].includes(event.to) ||
                      event.message === 'retry' ||
                      ['code', 'agent'].includes(event.node)
                    "
                    >{{ event.message }}</code
                  >
                </div>
              </div>
              <div
                v-if="['paused', 'running'].includes(current.status)"
                class="step"
              >
                <span class="node" :class="current.status"></span
                >{{ labels[current.next] }}
              </div>
              <p v-if="current.model !== 'rules'">
                {{ t("预算", "Budget") }} {{ current.reserved }} /
                {{ current.budget }}
              </p>
            </div>
            <div class="detail">
              <div class="panel">
                <h3>
                  <Waypoints />{{ t("根因与证据", "Diagnosis & evidence") }}
                </h3>
                <p v-if="current.reason" class="reason">{{ current.reason }}</p>
                <code v-if="current.trace">Trace · {{ current.trace }}</code>
                <template v-if="current.evidence">
                  <div class="spanline">
                    POST /probe/{{ current.case }}
                    <code>{{ current.evidence.spans.parent }}</code>
                  </div>
                  <div class="spanline child">
                    ↳ OrderService.{{ current.evidence.spans.method }}
                    <code
                      >{{ current.evidence.spans.micros.toFixed(1) }} μs</code
                    >
                  </div>
                  <pre
                    >{{ current.evidence.logs.message }}
{{ current.evidence.logs.stack }}</pre>
                  <small
                    >{{ current.transport }} · lab.probes ({{ current.case }}) ×
                    {{ current.evidence.metrics.count }}</small
                  >
                </template>
                <template v-else-if="current.calls">
                  <p>
                    {{ t("模型自主调用", "Agent tools") }} ·
                    {{ current.transport || "HTTP" }} ·
                    {{ current.calls.length }} / 12
                  </p>
                  <details
                    v-for="(call, i) in current.calls"
                    :key="i"
                    class="toolcall"
                  >
                    <summary>
                      <code>{{ String(i + 1).padStart(2, "0") }}</code>
                      {{ call.name }}
                      <small>{{
                        call.args.method || call.args.file || call.args.query
                      }}</small>
                    </summary>
                    <pre v-if="Object.keys(call.args).length">{{
                      JSON.stringify(call.args, null, 2)
                    }}</pre>
                    <pre>{{ call.result }}</pre>
                  </details>
                  <details
                    v-for="(content, file) in current.files"
                    :key="file"
                    class="toolcall"
                  >
                    <summary>{{ file }}</summary>
                    <pre>{{ content }}</pre>
                  </details>
                </template>
                <p v-else>{{ t("等待遥测数据", "Waiting for telemetry") }}</p>
              </div>
              <div v-if="current.baseline" class="panel">
                <h3><CircleCheck />{{ t("编译与验证", "Verification") }}</h3>
                <div class="table">
                  <table>
                    <thead>
                      <tr>
                        <th>{{ t("版本", "Version") }}</th>
                        <th>{{ t("编译", "Build") }}</th>
                        <th>{{ t("目标", "Target") }}</th>
                        <th>{{ t("回归", "Regression") }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(c, i) in [current.baseline, ...current.checks]"
                        :key="i"
                      >
                        <td>
                          {{
                            i ? current.tried[i - 1] : t("原始代码", "Baseline")
                          }}
                        </td>
                        <td
                          v-for="v in [c.compile, c.target, c.regression]"
                          :class="v ? 'pass' : 'fail'"
                        >
                          {{ v === null ? "—" : v ? "PASS" : "FAIL" }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div
                  v-for="(proposal, i) in current.proposals"
                  :key="i"
                  class="trial"
                >
                  <b
                    >#{{ i + 1 }} · {{ proposal.method }} · L{{
                      proposal.line
                    }}</b
                  >
                  <pre>return {{ proposal.expression }};</pre>
                  <p>{{ proposal.reason }}</p>
                  <pre class="fault" v-if="current.checks[i]?.feedback">{{
                    current.checks[i].feedback
                  }}</pre>
                </div>
              </div>
              <div v-if="current.patch" class="panel">
                <h3><GitPullRequest />OrderService.java</h3>
                <div class="diff">
                  <div
                    v-for="line in current.patch.trimEnd().split('\n').slice(2)"
                    :class="
                      line[0] === '+' ? 'plus' : line[0] === '-' ? 'minus' : ''
                    "
                  >
                    {{ line }}
                  </div>
                </div>
                <p>
                  {{
                    t(
                      "批准仅开放补丁下载，不会修改运行中的服务。",
                      "Approval unlocks patch download only. The running service stays unchanged.",
                    )
                  }}
                </p>
                <div v-if="current.status === 'pending'" class="actions">
                  <button class="outline" @click="act('reject')">
                    <X />{{ t("拒绝", "Reject") }}</button
                  ><button class="primary" @click="act('approve')">
                    <Check />{{ t("批准补丁", "Approve patch") }}
                  </button>
                </div>
                <a
                  v-if="current.status === 'approved'"
                  class="primary"
                  :href="'/api/jobs/' + current.id + '/patch'"
                  download
                  ><Download />{{ t("下载补丁", "Download patch") }}</a
                >
              </div>
            </div>
          </div>
        </template>
      </div>
    </main>
  </div>
</template>
