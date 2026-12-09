<div align="center">

# RepoAgent

[简体中文](README.zh-CN.md) | **English**

![Specialized robots working together to repair an issue](docs/assets/repair-squad-v2.png)

### Give an issue to a repair team with a role for every step.

**Experience Retrieval · Collaborative Diagnosis · Targeted Repair · Continuous Learning**

[Meet the Team](#meet-the-team) · [Repair Workflow](#repair-workflow) · [Memory and Retrieval](#memory-and-retrieval) · [Backend](#backend) · [Results](#swe-bench-lite-results) · [Quick Start](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/quickstart.md)

</div>

---

RepoAgent is a multi-agent program repair platform for software repositories. It brings together public issues, source code, repair experience, and execution tools in a collaborative pipeline.

Each role has its own context and receives the information needed for its current stage: **the query agent finds reusable experience, the coordinator decides the repair direction, the implementer changes code, the failure analyst diagnoses unsuccessful attempts, and the curator distills knowledge from verified repairs.**

The platform includes a Python Agent Runtime, a Spring Boot backend, and a Vue monitoring frontend. The runtime uses the OpenAI-compatible `tools/tool_calls` protocol directly, implementing session management, tool execution, streaming responses, budget control, and role scheduling.

The complete platform is on the [full-stack-integration branch](https://github.com/Artoriazzz/RepoAgent/tree/full-stack-integration). The `main` branch contains the Python Agent Runtime, workers, and experiment tools.

## Why Multiple Agents

Program repair involves diagnosis, implementation, testing, failure analysis, and experience curation. RepoAgent assigns specialized roles to these stages so that context, model cost, and execution flow can be managed independently.

1. **Separate contexts**: Each role has its own session containing only the source, task, and upstream artifacts needed for its current stage. This reduces interference from unrelated history and helps control context length.
2. **Use lower-cost models for simpler work**: Query extraction and experience curation can use lower-cost models, while complex diagnosis and code repair can use more capable models. Models are selected per role through runtime configuration.
3. **Support pipelines and parallel scheduling**: Explicit handoffs make it easier for the backend to queue stages, apply rate limits, and allocate resources. Independent work or separate tasks can run concurrently, while dependent stages remain ordered. Actual concurrency depends on model limits and execution resources.
4. **Specialize stages and iterate independently**: Coordinator handles diagnosis and decisions, Implement changes code, TestDesigner designs tests, and FailureReview analyzes failures. Prompts, tools, budgets, and validation mechanisms can be adjusted per stage, with their effects checked across the workflow.
5. **Keep the repair flow controllable**: When one model handles every step, decisions about when to search, edit, validate, or stop can shift with its current reasoning. Explicit stages and routing let the program manage execution order, authorization scope, correction limits, and stopping conditions while models make decisions within their assigned responsibilities.

### Collaboration in Practice

| Common Challenge | RepoAgent's Approach |
| --- | --- |
| Reading a lot of code still leaves the edit location unclear | Coordinator investigates key unknowns and produces a behavior contract and an EditBrief |
| How can we tell whether a patch fixes the issue? | TestDesigner generates tests from the issue and source, then runs them against the original code to check bug-reproduction and regression scenarios |
| Removing an exception introduces regressions on valid inputs | Existing behavior to preserve is handed to the implementer, while TestDesigner designs regression tests for independent validation to check whether the repair affects previously valid behavior |
| Long failure logs lead to shifting correction strategies | FailureReview extracts concrete failures, invalidated assumptions, and actionable correction evidence |
| Similar problems require repeated investigation | Global and repository experience is retrieved for Coordinator to check against the current source |
| Concurrent repair tasks compete for resources or mix contexts | Stage queues schedule work, stateless runtimes reuse clients, and independent sessions isolate task state |

## Meet the Team

### Main Roles

| Role | Responsibility | Deliverables |
| --- | --- | --- |
| **MemoryQueryAgent: Experience Query** | Extracts the problem description and usage scenario from a public issue to form an independent retrieval query | `problem_description`, `usage_scenario` |
| **Coordinator: Diagnosis and Decisions** | Combines retrieved experience, the current issue, and source code to identify the faulty operation and decide the repair strategy and edit scope | Problem Contract, source evidence, EditBrief, authorized files and line ranges |
| **TestDesigner: Test Cases** | Designs tests from the public issue, source, and existing tests; runs them on the pre-repair baseline to check bug-reproduction and regression coverage | Internal test cases for checking repair results |
| **Implement: Code Changes** | Applies the EditBrief within the authorized scope and reports direct counterevidence and known risks | Initial patch, completion status, risk notes |
| **FailureReview: Failure Analysis** | Examines validation failures and authorized source code to identify semantic errors, missed paths, or environment failures | Evidence, invalidated assumptions, correction suggestions, scope adjustment needs |
| **ExperienceCurator: Experience Curation** | Abstracts knowledge after successful independent validation, checks for duplicates, and maintains existing experience | Global and repository experience, with add/merge/no-change decisions |

### Clear Responsibilities and Independent Judgment

Each agent has a defined task, along with tools and room to check its own reasoning. Conclusions from an earlier stage can still be examined, questioned, and revised by the next role.

- **TestDesigner: Write tests, then check the tests themselves.** It can run its generated cases against the unmodified code to see whether they reproduce the reported bug and whether the fixtures, setup, and assertions are sound. Cases that already pass and have a supported expectation can be retained to check that the repair preserves existing behavior.
- **Coordinator: Propose a repair, then try out the idea.** During diagnosis, it can run a small reproduction on the original code or temporarily try a candidate change to check whether the observations support its explanation. Once the cause is established, it hands Implement the edit location, repair direction, and behavior to preserve.
- **Implement: Work within scope and report what it discovers.** It chooses implementation details within the scope authorized by Coordinator. If it finds an omission, an affected neighboring branch, or an assumption contradicted by the source, it can report its findings, unfinished work, and known risks alongside the patch.
- **FailureReview: Identify what went wrong, then route it to the right role.** It examines logs, source, and prior deliverables. Faulty test setup or assertions go back to TestDesigner with evidence and revision suggestions. A broader edit scope or a new diagnosis goes to Coordinator. A sound plan that was implemented incorrectly goes to Implement for correction.

Every stage can check its ideas against actual results. When a problem is found, there is an explicit path for handing the evidence to the role that can address it.

## Repair Workflow

**TestDesigner prepares tests independently before any code changes.** It uses the public issue, unmodified source, and existing repository tests to design cases, runs them on the original baseline, and freezes usable tests. Test preparation is decoupled from Coordinator: initial test results are not injected into its context. Optional memory retrieval goes only to Coordinator to support diagnosis and decisions.

After Coordinator delivers an EditBrief, Implement produces the initial patch, and validation runs the frozen TestDesigner-generated cases. Failure or insufficient validation triggers a budget check: the task ends when the budget is exhausted; otherwise, FailureReview examines the result. It routes code defects within the authorized scope to Implement for targeted correction, broader scope or localization changes to Coordinator, and generated-test defects to TestDesigner with evidence and revision suggestions. Revised tests are run against the original baseline before checking the current patch again. Corrected code returns to the same independent validation stage.

![RepoAgent workflow: TestDesigner baseline tests, failure analysis, and three correction routes](docs/assets/repair-workflow-testdesigner-v12-en.png)

Three handoffs keep responsibilities explicit:

1. **Experience → Decisions**: Retrieved knowledge enters Coordinator, which checks its applicability against the current issue and source code.
2. **Decisions → Implementation**: The EditBrief carries the target behavior, rationale, authorization scope, and existing behavior to preserve.
3. **Validation → Learning**: Successful repairs yield reusable experience. Similar knowledge is merged; entries remain unchanged when no useful knowledge is added.

## Memory and Retrieval

### Global and Repository Experience

| Type | Purpose | Stored Knowledge |
| --- | --- | --- |
| **Global experience** `global_experience` | Recognize similar failure mechanisms across repositories | Problem mechanisms, applicability conditions, general repair steps, validation approaches, and disproven approaches |
| **Repository experience** `repository_experience` | Locate the right implementation layer within the current repository | Stable modules/APIs, call relationships, reusable helpers, repository contracts, and public validation methods |

New experience follows **title → problem description → usage scenario → mechanism and applicability → repair steps → validation approach**. It preserves recognizable problem characteristics and reusable solutions. Before writing, ExperienceCurator retrieves related entries and chooses to add, merge, or leave them unchanged.

### Cosine-Similarity Retrieval

Both stored experience and incoming queries represent problems with `problem_description` and `usage_scenario`. The former summarizes the failure and expected behavior; the latter describes APIs, operations, input structures, and triggering conditions.

## Custom Agent Loop

```mermaid
sequenceDiagram
    participant E as QueryEngine (Session Layer)
    participant L as query_loop (Execution Layer)
    participant M as LLM
    participant T as ToolRegistry
    E->>L: Messages + tools + budget
    loop Until completion, blockage, or budget exhaustion
        L->>M: Streaming model request
        M-->>L: Text / tool_calls
        L->>T: Validate arguments and permissions
        T-->>L: Structured observations
        L-->>E: Events, usage, and stage status
    end
    E->>E: Persist session and short-term task state
```

- **Session layer**: Manages message history, short-term state, context compression, and storage of large tool outputs.
- **Execution layer**: Assembles streaming chunks and tool arguments, feeds observations back into the conversation, and handles stopping conditions and JSON output correction.
- **Tool layer**: Provides declarative schemas, role allowlists, file/line authorization, and read-consistency checks.
- **Scheduling layer**: Role runtimes reuse model connections; task sessions isolate workspaces, contexts, and tool state.

Application-level permissions control tool authorization, while container isolation protects the execution environment. See the [runtime architecture](docs/architecture.md) for details.

## Backend

Spring Boot manages users, repositories, issues, and task state. Python workers execute repair stages. The Vue frontend displays task queues, stage events, worker status, and validation results.

```mermaid
flowchart LR
    UI["Vue Monitoring Frontend"] --> API["Spring Boot API"]
    API --> DB[("MySQL<br/>Tasks / Outbox / Experience Revisions")]
    DB --> O["Outbox Dispatcher"]
    O --> MQ["RabbitMQ Stage Queues"]
    MQ --> W["Python Worker Pool"]
    W --> R["Isolated worktree<br/>Agent / Harness"]
    W -->|"Heartbeat / Progress / Results"| API
    API --> Cache[("Redis Cache")]
    API --> Vector[("Qdrant Vector Index")]
```

### An Asynchronous, Stage-Based Pipeline

The backend separates task context from reusable, stateless Agent pools. Each execution binds an isolated session, releases role resources when its stage finishes, and hands work to the next RabbitMQ stage queue.

![RepoAgent stage queues and Agent pools: overlapping execution across tasks](docs/assets/agent-pool-pipeline.png)

**Role processes and task coroutines (new architecture)**: Each Agent role has one long-lived process and one RabbitMQ queue. Concurrency is bounded within the process rather than by replicating role processes. The internal structure below applies to every role process; three task coroutines are shown as an example.

```text
Worker supervisor process
|
+-- Coordinator process -> Coordinator queue
+-- Implement process   -> Implement queue
+-- Validation process  -> Validation queue
`-- Other role processes: Failure Review, Corrective Implement, Experience Memory
    |
    | Inside each role process:
    +-- Main thread: asyncio event loop
    |   +-- Asynchronous message consumer
    |   +-- Task coroutine A -> isolated Session -> Agent Loop
    |   +-- Task coroutine B -> isolated Session -> Agent Loop
    |   `-- Task coroutine C -> isolated Session -> Agent Loop
    |
    `-- Heartbeat thread
        `-- Reports process status and all active tasks
```

Task coroutines share the role process's Runtime pool and return borrowed runtimes after execution. Sessions, history, tool state, and worktrees remain task-specific. Bounded threads support synchronous orchestration while actual Agent Loops run on the shared event loop; blocking model and tool calls are offloaded to threads.

The implementation is in the development workspace and has passed focused tests, but has not replaced the running WSL services. Throughput and P99 figures below come from historical thread-and-queue simulations, not end-to-end measurements of this new architecture.

The design borrows from **CPU instruction pipelines**: different instructions occupy different stages concurrently. Here, repair tasks overlap analysis, code repair, validation, and experience curation. While task A is being validated, task B can be repaired and task C analyzed.

- **Stage handoffs**: RabbitMQ buffers pending work; stage artifacts and persisted task state carry progress into the next stage.
- **Resource reuse**: Idle instances in each role pool claim work. Sessions and worktrees remain isolated per task.
- **Bottleneck-aware scheduling**: Pipelining improves multi-task throughput. Stage durations vary, and slow stages or model rate limits constrain overall progress; queue backlog helps guide concurrency allocation.

**Experimental conditions**: All groups process the same 20 tasks, with 10 requiring one correction. Results are medians over three measured repetitions after one warmup. Real threads and blocking queues simulate fixed stage durations: analysis 12 seconds, initial repair 20 seconds, validation 15 seconds, failure analysis 14 seconds, corrective repair 18 seconds, and experience curation 10 seconds. Corrected tasks are validated again. The benchmark makes no real LLM, Docker, or network calls.

| Execution strategy | Total workers | Total completion time (s) | Throughput (tasks/min) | Throughput vs. single instance |
| --- | ---: | ---: | ---: | ---: |
| Single sequential instance | 1 | 1610.81 | 0.74 | 1.00x |
| Three complete instances in parallel | 3 | 587.27 | 2.04 | 2.74x |
| Stage-based Agent pools | 18 | 227.09 | 5.28 | 7.09x |

1. **Single sequential instance**: One complete RepoAgent finishes every stage of a task before claiming the next task.
2. **Complete instances in parallel**: Three RepoAgent instances process separate tasks concurrently; each instance executes its own workflow sequentially.
3. **Stage-based Agent pools**: Six roles cover analysis, initial repair, validation, failure analysis, corrective repair, and experience curation, with three workers per role. After completing a stage, a worker can claim another task for that stage while downstream work moves through its own queue.

The stage-based pools improve throughput by approximately **158.6%** over three complete instances. These groups use 18 and 3 workers respectively, so the result combines stage overlap with additional resources and does not establish an equal-worker-count speedup. The full benchmark also includes a pipeline with one worker per role; see the [pipeline concurrency benchmark](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/pipeline-concurrency-benchmark.md).

**Task-scale experiment (2026-11-30)**: Using the same fixed stage durations, each group processed 1, 10, 50, or 100 tasks. The end-to-end group used 5 workers; the pipeline used 5 workers per role, or 30 total. Each configuration had one warmup and three measured repetitions; the table reports medians. All 24 measured runs completed with matching stage execution counts.

| Tasks | End-to-End Time (s) | Pipeline Time (s) | End-to-End Tasks/min | Pipeline Tasks/min | Throughput Increase |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 57.00 | 57.00 | 1.05 | 1.05 | Negligible |
| 10 | 208.00 | 124.00 | 2.88 | 4.84 | 67.74% |
| 50 | 852.01 | 297.01 | 3.52 | 10.10 | 186.87% |
| 100 | 1647.01 | 522.01 | 3.64 | 11.49 | **215.52%** |

At 100 tasks, total completion time fell by **68.31%**. One task cannot benefit from cross-task stage overlap. The 50% correction ratio is rounded to an integer, so the one-task group has no correction. These are fixed-delay scheduling simulations with unequal total worker counts, not equal-resource or live-LLM results. See [raw results and reproduction](docs/benchmarks/pipeline-scale5-20261130/README.md).

**Variable-duration experiment (2026-12-02)**: The follow-up compares 10, 50, and 100 tasks with 5 end-to-end workers versus 5 workers per stage (30 total). Localization and initial analysis take 26–36 seconds, failure analysis 22–28 seconds, and other stages 8–20 seconds. Stage-occurrence durations are sampled uniformly in advance and reused by both groups. Half the tasks require one corrective repair. Each configuration has three measured repetitions and no warmup; results below are medians.

| Tasks | End-to-End Time (s) | Pipeline Time (s) | End-to-End Tasks/min | Pipeline Tasks/min | Throughput Increase |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 | 258.42 | 156.72 | 2.32 | 3.83 | 64.89% |
| 50 | 1002.90 | 405.59 | 2.99 | 7.40 | 147.27% |
| 100 | 2047.01 | 726.57 | 2.93 | 8.26 | **181.74%** |

At 100 tasks, completion time falls by **64.51%**, from approximately 34.1 to 12.1 minutes. All 18 measured runs completed with matching stage execution counts. This is a thread-and-blocking-queue scheduling simulation, not an HTTP load test; it does not invoke LLMs, RabbitMQ, MySQL, or the SWE-bench harness. Unequal total worker counts mean the result does not establish an equal-resource pipeline speedup. See [raw results, duration ranges, and reproduction](docs/benchmarks/pipeline-variable5-20261202/README.md).

| Tasks | End-to-End P99 Latency (s) | Pipeline P99 Latency (s) |
| --- | ---: | ---: |
| 10 | 253.15 | 156.47 |
| 50 | 1002.36 | 400.68 |
| 100 | 2002.37 | 704.26 |

P99 covers queueing and execution from task submission to completion. Values are medians of the three per-run P99s, not pooled-sample percentiles. At 100 tasks, P99 decreases by **64.83%**. Ten-task tails have limited statistical resolution; these unequal-resource scheduling simulations are not production latency guarantees.

| Design | Purpose |
| --- | --- |
| **Stage queues + role pools** | Scale roles independently; the current configuration supports 1–3 instances per role |
| **Transactional Outbox** | Persists task state and outgoing events together, with publisher confirms and retries for message delivery |
| **Claims, leases, and heartbeats** | Establish execution ownership, detect offline workers, and reject late callbacks from expired leases |
| **Task-specific worktrees and stage snapshots** | Isolate code changes and use task state files for stage handoffs and execution recovery |
| **Cancellation, idempotency, and admission control** | Control duplicate execution, concurrency, user quotas, and system backlog |
| **Aggregated monitoring and event streams** | Track queues, running stages, worker activity, and validation results |

A single task follows its dependency order, while multiple tasks can use different role resources concurrently. See the [pipeline concurrency benchmark](docs/pipeline-concurrency-benchmark.md) for the scheduling benchmark methodology.

### Experience RAG with Versioning and Concurrent Updates

**Concurrent memory service**: Qdrant provides scoped vector retrieval and historical-quality reranking, returning full memory content directly from its payload. In a fixed-size microbenchmark, this reduced average retrieval latency by approximately **92%** compared with loading candidates from MySQL. On the write side, repair tasks submit proposals for asynchronous merging. Base-revision checks, pessimistic row locks, and entity-level optimistic locking prevent concurrent overwrites. Memory changes and index-sync jobs commit in one MySQL transaction; background retries and periodic full reconciliation provide eventual consistency across both stores. Retrieved experience remains a hypothesis that the Coordinator must check against current source code.

The project retains keyword retrieval for the non-Qdrant path and fallback. **The current Qdrant path ranks by vector similarity and quality, without keyword reranking.**

| Approach | Read Path | Consistency Trade-off | Mean | P95 | P99 |
| --- | --- | --- | ---: | ---: | ---: |
| **MySQL candidate scan** | Load scoped vectors and content; compute cosine similarity in the application | Content comes from the primary store without replica lag | 35.75 ms | 39.96 ms | 42.90 ms |
| **Previous Qdrant + MySQL lookup** | Retrieve candidate IDs from Qdrant, then batch-load content from MySQL | Primary-store state and revision checks reject stale hits; asynchronous indexing can still miss candidates | 3.20 ms | 3.89 ms | 4.74 ms |
| **Current Qdrant payload read** | Retrieve full content and quality scores directly from Qdrant | Eventual consistency; older experience can briefly remain visible until priority removal or reconciliation | **2.72 ms** | **3.33 ms** | **3.77 ms** |

The WSL benchmark used **240 real structured memories, 300 queries, and 900 measurements per approach**, excluding embedding generation and returning full Top-4 content. Payload reads reduced mean latency by **92.39%** versus MySQL candidate scans and **15.03%** versus the previous lookup path. The MySQL group did not use a native vector index. These are serial storage-path measurements, not concurrent-capacity or full Spring Boot API benchmarks. See the [retrieval benchmark](docs/benchmarks/memory-read-paths-20261129/README.md) for settings and the connection-latency control experiment. P99 is computed over the 900 storage-path timings per approach and excludes embedding and Agent inference.

See the designs for [experience RAG](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/docs/memory-rag-design.md), [task admission and leases](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/docs/repair-admission-quota-and-lease-design.md), and the [backend API](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/README.md).

## SWE-bench Lite Results

Local development records on 300 SWE-bench Lite problems:

| Repair Setting | Resolved | Resolve Rate |
| --- | ---: | ---: |
| **Initial repair without experience** | 196 / 300 | **65.33%** |
| **Initial repair with experience** | 227 / 300 | **75.67%** |

## Explore the Code

Current layout on `main` (key files):

```text
repo_agent/                    Python Agent Runtime and service components
├── cli.py                     CLI entry points and repair workflows
├── core/
│   ├── coordinator.py         Diagnosis, EditBrief handoffs, and routing
│   ├── subagent.py            Role prompts, tool permissions, and execution
│   ├── prompts.py             Shared system prompt and project instructions
│   ├── public_validation.py   TestDesigner prompt, baseline runs, and test plans
│   ├── query_engine.py        Session lifecycle and context management
│   ├── query_loop.py          Streaming model calls and tool execution loop
│   ├── context.py             Context budgeting and compression
│   ├── memory_query.py        Independent retrieval-query extraction
│   ├── repair_memory.py       Repair experience retrieval and maintenance
│   ├── runtime_pool.py        Stateless role runtime pools
│   └── verification.py        Validation command execution and results
├── tools/                     Tool registration, repository, GitHub, and memory tools
├── worker/                    Stage queues, backend callbacks, and worktree management
└── benchmark/                 Task submission and pipeline scheduling benchmarks
docs/assets/                   Illustrations used by the READMEs
pyproject.toml                 Package metadata, dependencies, and CLI commands
.env.example                   Model API and worker configuration examples
```

- Start with the [CLI](repo_agent/cli.py), then follow [Coordinator](repo_agent/core/coordinator.py) and the [model/tool loop](repo_agent/core/query_loop.py).
- Role prompts for Implement, FailureReview, and ExperienceCurator live in [subagent.py](repo_agent/core/subagent.py). The TestDesigner prompt and baseline workflow live in [public_validation.py](repo_agent/core/public_validation.py).
- The Spring Boot backend, Vue frontend, and full-platform deployment guides are on [full-stack-integration](https://github.com/Artoriazzz/RepoAgent/tree/full-stack-integration): [Quick Start](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/quickstart.md) · [WSL Development](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/full-stack-development.md).

## License

[MIT](LICENSE)
