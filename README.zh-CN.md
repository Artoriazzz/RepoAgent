<div align="center">

# RepoAgent

**简体中文** | [English](README.md)

![各司其职的机器人协作修复 Issue](docs/assets/repair-squad-v2.png)

### 把一个 Issue，交给一支各司其职的修复小队。

**经验召回 · 协同定位 · 定向修复 · 持续学习**

[认识修复小队](#认识修复小队) · [运行流程](#运行流程) · [经验与检索](#经验与检索) · [后端介绍](#后端介绍) · [实验结果](#swe-bench-lite-实验结果) · [快速开始](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/quickstart.md)

</div>

---

RepoAgent 是面向软件仓库的多 Agent 程序修复平台，将公开 Issue、源码、修复经验与执行工具组织成一条协作流水线。

每个角色拥有独立上下文，只接收当前阶段需要的信息：**查询者寻找可复用经验，协调者决定修复方向，实现者落实代码修改，归因者分析失败，经验整理者沉淀验证成功的知识。**

平台包含 Python Agent Runtime、Spring Boot 业务后端和 Vue 监控前端。Agent Runtime 直接使用 OpenAI-compatible `tools/tool_calls` 协议，实现会话管理、工具执行、流式响应、预算控制与角色调度。

完整平台源码位于 [full-stack-integration 分支](https://github.com/Artoriazzz/RepoAgent/tree/full-stack-integration)；`main` 分支保留 Python Agent Runtime、Worker 与实验工具。

## 为什么使用多智能体

程序修复包含定位、实现、测试、归因与经验整理等阶段。RepoAgent 为各阶段分配专门角色，让上下文、模型成本和执行流程都能独立管理。

1. **上下文分离**：每个角色拥有独立会话，只接收当前阶段所需的源码、任务和前序产物，减少无关历史对判断的干扰，控制上下文长度。
2. **简单工作交给低成本模型**：查询提取、经验整理等相对简单的工作可以使用低成本模型，复杂定位和代码修复使用能力更强的模型。各角色的模型由运行配置决定。
3. **便于流水线与并行调度**：阶段之间通过明确产物交接，方便后端排队、限流和分配资源。无依赖的工作或不同任务可并行执行，有前后依赖的阶段按顺序推进；实际并行度受模型限额和执行环境资源约束。
4. **阶段特化，方便独立迭代**：Coordinator 负责定位与决策，Implement 修改代码，TestDesigner 设计测试，FailureReview 分析失败。每个阶段都可以独立调整提示词、工具、预算或验证机制，并检查对整条流程的影响。
5. **让修复流程可控**：单一模型承担全部工作时，搜索、修改、验证和结束的时机容易随其当前推理变化。显式阶段与路由让程序管理执行顺序、授权范围、纠正次数和停止条件，模型在各自职责内完成判断。

### 流程中的协作

| 常见困境 | RepoAgent 的做法 |
| --- | --- |
| 查阅大量代码后，仍难以决定修改位置 | Coordinator 围绕关键未知读取源码，形成行为契约与 EditBrief |
| patch修改后，如何得知是否修复成功 | TestDesigner根据issue描述，结合代码自动生成测试用例，并在原来代码上验证待修复和回归场景 |
| 异常消失了，相邻合法路径却出现回归 | 将需要保持的旧行为交接给实现者，同时由 TestDesigner 设计回归用例，在独立验证中检查修复是否影响已有合法行为 |
| 失败日志很长，纠正方向反复变化 | FailureReview 提取失败事实、失效假设和可执行的修正依据 |
| 相似问题每次都要重新摸索 | 检索历史全局经验与仓库经验，供 Coordinator 结合当前源码复核 |
| 多个修复任务争抢资源、混用上下文 | 阶段队列调度任务，无状态 Runtime 复用客户端，独立 Session 隔离任务状态 |

## 认识修复小队

### 主线角色

| 角色 | 职责 | 交付物 |
| --- | --- | --- |
| **MemoryQueryAgent：经验查询** | 从公开 Issue 提取问题描述与使用场景，形成独立的检索查询 | `problem_description`、`usage_scenario` |
| **Coordinator：定位与决策** | 结合召回经验、当前题意和源码，确认错误操作，决定修复方案与编辑范围 | Problem Contract、源码证据、EditBrief、授权文件与行范围 |
| **TestDesigner：测试用例** | 根据公开 Issue、源码和已有测试设计用例；能够在修复前的基线上试跑，确保用例覆盖修复和回归场景 | 提供内部测试用例，帮助agent检验修复结果 |
| **Implement：代码实现** | 按照 EditBrief 在授权范围内完成修改，报告直接反证与已知风险 | 初始 patch、完成状态、风险说明 |
| **FailureReview：失败归因** | 分析验证失败事实和允许读取的源码，识别语义错误、遗漏路径或环境故障 | 证据清单、失效假设、纠正建议、范围调整需求 |
| **ExperienceCurator：经验整理** | 在独立验证成功后抽象知识，查重并维护已有经验 | 全局经验、仓库经验及新增/合并/不保存决策 |

### 每个角色分工明确，也保留自主判断，发挥模型智能

每个 Agent 都有明确的任务，也有工具和空间去验证自己的判断。前一个阶段给出的结论，到了下一阶段仍然可以被检查、质疑和修正。

- **TestDesigner：写完测试，先检查测试本身。** 它可以在修改前的代码上运行自己创建的用例，确认能否复现 Issue 中的问题，检查测试数据、初始化方式和断言是否合理。原本就能通过、且有依据的用例也可以保留，用于检查修复有没有破坏已有行为。
- **Coordinator：提出修复思路，也能先试一试。** 定位过程中，它可以在原代码上运行小型复现，或临时尝试候选修改，检查观察到的现象是否支持自己的判断。确认原因后，再把修改位置、修复方向和需要保持的行为交给 Implement。
- **Implement：按范围落实修改，同时报告自己的发现。** 它在 Coordinator 授权的范围内决定具体实现方式。修改过程中发现方案遗漏、相邻分支受影响，或某个假设与源码不符时，可以在交付补丁时说明自己的见解、未完成事项和已知风险，为后续判断提供依据。
- **FailureReview：先分清哪里出了问题，再决定交给谁。** 验证失败后，它结合日志、源码和前序交付判断：测试设置或断言有问题，就把依据和修改建议交给 TestDesigner；修复需要扩大范围或重新定位，就回到 Coordinator；方向和范围都合理，但代码没有改到位，就交给 Implement 继续纠正。

这样，每个阶段都有机会用实际结果检验自己的想法；发现问题后，也有明确的路径把证据交给能够处理它的角色。

## 运行流程

**TestDesigner 先独立准备测试，再开始修改代码。** 它根据公开 Issue、修改前源码和仓库已有测试设计用例，在原始基线上试跑后冻结可用测试。测试准备与 Coordinator 解耦，初始测试结果不注入 Coordinator；可选的经验召回只进入 Coordinator，帮助定位与决策。

Coordinator 交付 EditBrief 后，由 Implement 完成首次修复，再执行冻结的 TestDesigner 生成用例。失败或验证不足时检查剩余预算：耗尽则结束，否则交给 FailureReview。归因后有三条路：授权范围内的代码问题交给 Implement 定向纠正；需要扩展范围或重新定位时回到 Coordinator；生成测试有问题时，把失败证据和建议交给 TestDesigner 修订并重新试跑基线，再验证当前补丁。纠正后的代码都回到同一个独立验证环节。

![RepoAgent 修复协作流程：TestDesigner 基线测试、失败归因与三路纠正](docs/assets/repair-workflow-testdesigner-v12.png)


整个过程中保留三个明确的交接点：

1. **经验 → 决策**：召回内容进入 Coordinator，由当前题意与源码确认适用性。
2. **决策 → 实现**：EditBrief 同时交付目标行为、修改依据、授权范围和需要保持的旧行为。
3. **验证 → 学习**：验证成功后提炼经验；已有同类知识时优先合并，有效知识没有增加时保持原样。

## 经验与检索

### 全局经验与仓库经验

| 类型 | 面向的问题 | 保存内容 |
| --- | --- | --- |
| **全局经验** `global_experience` | 在其他仓库识别同类机制 | 问题机制、适用条件、通用修复步骤、验证思路、已证伪做法 |
| **仓库经验** `repository_experience` | 在当前仓库快速找到正确实现层 | 稳定模块/API、调用关系、可复用辅助函数、仓库契约、公开验证方法 |

新经验按“**标题 → 问题描述 → 使用场景 → 机制与适用条件 → 修复步骤 → 验证思路**”组织，保留问题的识别特征与可复用解法。ExperienceCurator 在写入前检索相关项，选择新增、合并或保持原样。

### 基于余弦相似度检索过程

历史侧和查询侧均以 `problem_description`、`usage_scenario` 表达问题：前者概括异常与预期行为，后者描述 API、操作、输入结构和触发条件。


## 自研 Agent Loop

```mermaid
sequenceDiagram
    participant E as QueryEngine（会话层）
    participant L as query_loop（执行层）
    participant M as LLM
    participant T as ToolRegistry
    E->>L: 消息 + 工具 + 预算
    loop 直到完成、阻塞或预算耗尽
        L->>M: 流式模型请求
        M-->>L: 文本 / tool_calls
        L->>T: 参数与权限校验
        T-->>L: 结构化观察结果
        L-->>E: 事件、用量、阶段状态
    end
    E->>E: 保存会话与短期任务状态
```

- **会话层**：管理消息历史、短期状态、上下文压缩和工具大结果落盘。
- **执行层**：拼接流式分片与工具参数，回填观察结果，处理停止条件与 JSON 输出修正。
- **工具层**：使用声明式 schema、角色白名单、文件/行范围授权和读取一致性检查。
- **调度层**：角色 Runtime 复用模型连接，任务 Session 隔离工作区、上下文与工具状态。

应用层权限控制与容器隔离分别承担工具授权和执行环境保护。架构细节见 [运行时说明](docs/architecture.md)。

## 后端介绍

Spring Boot 管理用户、仓库、Issue 和任务状态；Python Worker 执行修复阶段；Vue 前端展示任务队列、阶段事件、Worker 状态和验证结果。

```mermaid
flowchart LR
    UI["Vue 监控前端"] --> API["Spring Boot API"]
    API --> DB[("MySQL<br/>任务 / Outbox / 经验版本")]
    DB --> O["Outbox Dispatcher"]
    O --> MQ["RabbitMQ 阶段队列"]
    MQ --> W["Python Worker 池"]
    W --> R["独立 worktree<br/>Agent / Harness"]
    W -->|"心跳 / 进度 / 结果"| API
    API --> Cache[("Redis 缓存")]
    API --> Vector[("Qdrant 向量索引")]
```

### 按阶段推进的异步流水线

**异步流水线修复**：将各子 Agent 从单机串行流程中抽离，将任务上下文与运行时解耦，构建可复用的无状态 Agent 池。执行时按需绑定一次性 Session，阶段完成后释放角色资源，供下一个任务复用。在此基础上借鉴 CPU 流水线思想，基于 RabbitMQ 为各阶段建立独立异步队列，使多个修复任务在分析、代码修复、验证和经验沉淀等阶段重叠推进。

![RepoAgent 流水线执行与 Agent 池：各阶段独立消费队列，不同任务重叠执行](docs/assets/agent-pool-pipeline.png)

**角色进程与任务协程（新架构）**：每类 Agent 使用一个长驻进程，对应一条 RabbitMQ 队列；并发容量由进程内的任务协程控制，而不是复制多个同角色进程。下图内部结构适用于所有角色进程，以三个任务协程为例。

```text
Worker 管理进程
│
├─ Coordinator 进程 → Coordinator 队列
├─ Implement 进程   → Implement 队列
├─ Validation 进程  → Validation 队列
└─ 其他角色进程：Failure Review、Corrective Implement、Experience Memory
   │
   │ 每个角色进程内部：
   ├─ 主线程：asyncio 事件循环
   │  ├─ 异步消息消费者
   │  ├─ 任务协程 A → 独立 Session → Agent Loop
   │  ├─ 任务协程 B → 独立 Session → Agent Loop
   │  └─ 任务协程 C → 独立 Session → Agent Loop
   │
   └─ 心跳线程
      └─ 上报进程状态和所有活跃任务
```

同一角色进程内的任务协程共享 Runtime 池，执行时借用、结束后归还；Session、历史上下文、工具状态和工作目录按任务隔离。同步编排由有界线程兼容，实际 Agent Loop 调度回共享事件循环；同步模型与工具调用在线程池执行，避免堵住其他任务协程。

新架构代码已在开发工作区实现并通过针对性测试，尚未切换 WSL 运行服务。下方吞吐量和 P99 来自历史线程/队列模拟，不是新架构的端到端实测结果。


这套调度借鉴了 **CPU 指令流水线**：CPU 将指令拆成多个阶段，让不同指令同时占用不同阶段；这里将一次修复拆成分析、代码修复、验证和经验沉淀，让不同 Issue 在各阶段交错推进。例如，任务 A 进入验证时，任务 B 可以修复代码，任务 C 同时进行分析。

- **阶段间交接**：RabbitMQ 队列缓冲待执行任务，阶段产物与任务状态保存本次修复的进度，下一阶段领取后继续执行。
- **执行资源复用**：每个阶段由对应的 Agent 池处理，空闲实例领取任务；会话和工作目录按任务隔离，实例复用时保持上下文独立。
- **围绕瓶颈调度**：流水线主要提升多任务吞吐量。各阶段耗时可以不同，整体速度受慢阶段和模型限流等因素约束，可结合队列积压调整各阶段并发数。


**吞吐量实验**：对比同时发送 10、50、100 个任务，串行组使用 5 个 Worker，流水线组每角色 5 个、合计 30 个。

| 任务数 | 完整实例总耗时（秒） | 流水线总耗时（秒） | 完整实例吞吐（任务/分钟） | 流水线吞吐（任务/分钟） | 吞吐提升 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 | 258.42 | 156.72 | 2.32 | 3.83 | 64.89% |
| 50 | 1002.90 | 405.59 | 2.99 | 7.40 | 147.27% |
| 100 | 2047.01 | 726.57 | 2.93 | 8.26 | **181.74%** |

100 个任务时总完成时间降低 **64.51%**，约从 34.1 分钟缩短至 12.1 分钟。18 次正式运行全部完成且阶段执行次数校验通过。

| 任务数 | 完整实例 P99 延迟（秒） | 流水线 P99 延迟（秒） |
| --- | ---: | ---: |
| 10 | 253.15 | 156.47 |
| 50 | 1002.36 | 400.68 |
| 100 | 2002.37 | 704.26 |

P99 包含任务从提交到完成的排队和执行时间，按每轮分位数再取三轮中位数，非三轮样本合并后的 P99。100 个任务时 P99 降低 **64.83%**。10 个任务组的尾部分位数样本不足，仅作参考。此处为不等总 Worker 数的调度模拟，不是生产延迟承诺。[详细数据与口径](docs/benchmarks/pipeline-variable5-20261202/README.md)。

| 设计 | 作用 |
| --- | --- |
| **阶段队列 + 角色池** | 各角色独立扩容，当前配置支持每角色 1–3 个实例 |
| **事务 Outbox** | 将任务状态与待投递事件一起持久化，通过发布确认和重试推进消息投递 |
| **claim、租约与心跳** | 确认执行归属，识别离线 Worker，拒绝过期租约的迟到回调 |
| **任务专属 worktree 与阶段快照** | 隔离代码修改，以任务状态文件衔接阶段与恢复执行 |
| **取消、幂等与准入控制** | 控制重复执行、并发数量、用户配额与系统积压 |
| **监控聚合与事件流** | 查看排队、运行阶段、Worker 活跃情况与验证结果 |

单个任务按依赖关系推进，多任务可以并行占用不同角色的资源。调度基准方法见 [流水线并发实验](docs/pipeline-concurrency-benchmark.md)。

### 按资源解耦的三服务架构

![RepoAgent 三服务架构：Java 控制服务、单任务多进程 Agent 服务与远程 Sandbox，通过 gRPC 与 MinIO 跨机协作](docs/assets/three-services-architecture.png)

#### 启发思路

早期采用多阶段流水线，核心出发点是通过**限制各阶段 Agent 的实例数量，间接控制对 GPU 推理的并发度**，同时让不同任务在推理与测试阶段错开推进，避免资源空转。上节保留了这一阶段的设计与实验结果。

但在进一步演进中发现，通过拆分业务阶段来间接管理资源存在明显局限：

1. **调度职责错位**：用业务侧的 Agent 数量去硬限制 GPU 并发不够灵活，GPU 算力的排队、批处理和并发控制本应由模型推理服务自身完成。
2. **资源耦合与扩展受限**：重 CPU / 磁盘的 Git 与 Docker 单测仍和轻量 Python 编排混在一起，不仅互相争抢宿主机资源，也导致 Python 节点更换机器后无法访问本地代码目录，难以按真实瓶颈独立扩容。

因此，架构演进的核心思路调整为**按物理资源类型（GPU、CPU / 容器、内存编排、控制状态）彻底解耦，并将各类资源的调度交给各自专业的服务或框架**：

- **GPU 算力**：完全外置给模型推理服务或 GPU 集群，由推理引擎自身负责请求排队与并发调度。
- **CPU 与磁盘（Git 仓库与测试容器）**：独立部署为 **Sandbox 沙箱服务**，容器隔离与资源配额交由 Docker / K8s 管理。
- **内存与网络 I/O（Agent 编排）**：独立部署为 **Python Worker 服务**，以多个长驻单任务进程竞争消费同一入口队列；任务分发与并发背压交由 RabbitMQ，崩溃重启交由容器或系统守护进程。
- **控制面与状态管理**：独立部署为 **Java 控制服务**，入口限流与负载均衡交由网关及现成框架，业务代码只聚焦状态机、Outbox、任务租约、Checkpoint 与沙箱 Fencing 等核心规则。

完成资源解耦后，各层均可按自身负载独立扩缩容，业务层不再需要通过多条阶段队列做间接资源调度，从而收敛为更简洁的**三服务单队列架构**。这里的三服务不包含外置模型推理服务；新方案也不意味着单任务必然比流水线更快，上节历史吞吐量不能直接作为新方案的性能结论。

**跨机协作方式**：Java 在 `task_workspace` 保存 Sandbox 的直连 endpoint 和 workspaceId；Agent 通过 gRPC 读取、修改该工作区并运行测试，不在自己的服务器检出代码。Agent 向 MinIO 归档角色对话、结构化交付物与上下文清单，Sandbox 归档累计补丁、冻结测试和命令日志；恢复时各自读取所需产物并校验 SHA-256，三类服务器不依赖共享本地目录。

以下图示对应独立开发目录 `repoagent-task-platform` 的新实现，不表示旧版阶段队列服务已切换，也不表示物理三机故障验收已完成。

#### 图 1：Java 控制服务器

```text
【Java 控制服务器】
└── 1 个长驻 Spring Boot（JVM）进程
    │
    ├─ ① HTTP 业务线程池（Tomcat）
    │   └─ CreateTask：事务写入 task + outbox；CancelTask；进度与监控查询
    │
    ├─ ② gRPC 服务端线程池（grpc-java）
    │   └─ ClaimTask / PrepareWorkspace / RenewLease / SaveCheckpoint
    │      CompleteTask / SearchMemories / ReportWorkerHeartbeat
    │
    └─ ③ 后台定时任务线程池（Spring TaskScheduler，@Scheduled）
        ├─ Outbox：短事务领取事件 → 发 RabbitMQ → 等待 Confirm 后回写
        ├─ 沙箱准备与清理：事务外 gRPC 调用；清理由持久化 Outbox 事件驱动
        ├─ 租约恢复：扫描过期任务 → 清租约、置 PENDING、写恢复 Outbox
        └─ 记忆与索引：提案处理、版本提交、Embedding、Qdrant 同步与游标对账
```

后台工作共享调度线程池，而非每项业务永久绑定一条专属线程；远程调用不占用长数据库事务，但仍会占用执行它的调度线程。线程池避免单线程调度串行等待，不代表慢任务完全不会互相影响。

#### 图 2：Python Agent 服务器

```text
【Python Agent 服务器】
由 systemd / Docker / K8s 启动 M 个长驻进程，共同消费 repair.task.queue
├─ Worker 进程 #1：prefetch=1，同一时刻只执行一个完整任务
├─ Worker 进程 #2：同上，独立进程与 Python 解释器，可利用其他 CPU 核心
└─ Worker 进程 #M：同上
    │
    ▼ 单个 Worker 的业务线程：1 + 1 + 1，0 协程，无 RuntimePool 借还队列
    ├─ ① 主线程：独占唯一 pika RabbitMQ 连接
    │   └─ process_data_events() 处理收发及 AMQP 心跳；消息交给工作线程
    │      工作线程通过 add_callback_threadsafe 回调主线程
    │      主线程在原 Channel 上执行 basic_ack / basic_nack
    │
    ├─ ② 唯一工作线程：纯同步执行当前任务
    │   └─ ClaimTask → PrepareWorkspace → 同步状态机直调各角色
    │      测试设计 → 定位规划 → 实现 → 验证 → 失败分析 / 记忆提案
    │      每阶段通过 gRPC 调 Sandbox 工具，结束后 SaveCheckpoint
    │      失败按规则在进程内返回目标角色，最后 CompleteTask
    │      双层 Agent Loop 用 yield 同步生成器，不使用 asyncio
    │
    └─ ③ 心跳与续租守护线程：复用进程 gRPC 长连接
        └─ 每 15s 上报容量与活跃任务；每 30s 为当前单任务调用 RenewLease
           续租被拒后置位停止标志，工作线程在执行检查点退出
```

每个角色的静态配置在进程内复用，每次调用创建独立会话。`1 + 1 + 1` 指业务线程，gRPC / SDK 可能另有内部线程。单 Worker 崩溃重启不会带走其他 Worker 的任务，但宿主机故障或宿主机 OOM 仍可能影响多个进程，需配合容器资源限制；卡死重启由平台探针或外部监督完成。

#### 图 3：Sandbox 沙箱服务器

```text
【Sandbox 沙箱服务器】
└── 1 个长驻 Python gRPC 守护进程
    │ 本机持有 Git 裸仓库镜像与工作区目录，不与 Agent 机共享目录
    │
    ├─ ① gRPC 工作线程池（ThreadPoolExecutor，16 线程）
    │   └─ 按 workspaceId 加线程锁与文件排他锁 flock，校验签名及水位
    │      workspaceGeneration / leaseEpoch / stepSeq
    │      ├─ 管理：CreateWorkspace / RestoreToCheckpoint / AbortAndDestroyWorkspace
    │      └─ 工具：ReadFile / EditFile / RunStaticCheck / SealAndExportCheckpoint
    │         命令：StartCommand / PollCommand / CancelCommand
    │
    ├─ ② 命令超时清理守护线程（每秒 sweep）
    │   └─ 扫描超时或凭证过期的在途 commandId，终止对应受管命令 / 测试容器
    │
    └─ ③ 短期外部命令与容器（按需启动）
        ├─ git：检出工作区、硬重置、导出相对 base_sha 的完整累计补丁
        └─ Docker 测试容器：禁外网、限 CPU / 内存、源码只读挂载，执行 pytest
```

阶段交接前先静默工作区并导出检查点；接管时先按 Git 基线与最近已提交检查点恢复，再允许新租约继续操作。工具调用超时不代表命令已结束，必须通过 commandId 查询或取消，不能直接重复执行有副作用的命令。

### 面向版本与并发更新的经验 RAG

**高并发记忆服务**：结合 Qdrant 与 MySQL，兼顾记忆检索速度与并发更新的可靠性。检索侧由 Qdrant 按全局/仓库作用域进行向量召回，结合历史使用质量重排，直接从 Payload 返回完整正文；在固定数据规模的微基准中，相比 MySQL 候选扫描，平均检索耗时降低约 **92%**。存储侧将修复任务的改进先保存为提案，再由合并 Worker 异步处理；提交时通过基础版本校验、悲观写锁与实体乐观锁防止并发覆盖，并在同一 MySQL 事务中保存记忆变更和索引同步待办，通过后台重试与定期全量对账保障双库最终一致性。经验仅作为 Coordinator 的参考假设，采用前仍需对照当前源码核验。


三种读链路体现了从主库直读、回表校验到独立检索副本的演进：

| 方案 | 读链路与特点 | 一致性取舍 | 平均耗时 | P95 | P99 |
| --- | --- | --- | ---: | ---: | ---: |
| **MySQL 候选扫描** | 按作用域读取候选向量与正文，由应用计算余弦相似度；候选量越大，传输和计算成本越高 | 正文直接来自主库，不存在异步副本延迟 | 35.75 ms | 39.96 ms | 42.90 ms |
| **旧版 Qdrant + MySQL 回表** | Qdrant 召回候选 ID，再批量读取 MySQL 正文，增加一次数据库访问 | 由于直接回表查询，一致性较强 | 3.20 ms | 3.89 ms | 4.74 ms |
| **新版 Qdrant Payload 直读** | Qdrant 冗余完整正文与质量分，命中后直接返回，不回查 MySQL | 双库最终一致，一致性较弱但速度最快，同步窗口内可能短暂返回上一版经验，以周期对账收敛 | **2.72 ms** | **3.33 ms** | **3.77 ms** |

测试使用**240 条真实结构化经验、300 条查询，每组 900 次测量**，排除 Embedding 生成耗时，三组均返回完整 Top-4。新版较 MySQL 候选扫描平均耗时降低 **92.39%**，较旧版回表降低 **15.03%**。 P99 为每条链路 900 次检索的分位数，不含 Embedding、Agent 推理，不代表 Spring Boot 全接口延迟。[原始统计与口径](docs/benchmarks/memory-read-paths-20261129/README.md)。
完整设计见 [经验 RAG](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/docs/memory-rag-design.md)、[任务准入与租约](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/docs/repair-admission-quota-and-lease-design.md) 和 [后端接口](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/backend/README.md)。

## SWE-bench Lite 实验结果

在 300 道 SWE-bench Lite 题目上的本地研发记录：

| 修复设置 | 通过题数 | 通过率 |
| --- | ---: | ---: |
| **无经验首轮修复** | 196 / 300 | **65.33%** |
| **基于经验首轮修复** | 227 / 300 | **75.67%** |



## 深入代码

`main` 分支当前目录结构（列出主要文件）：

```text
repo_agent/                    Python Agent Runtime 与服务组件
├── cli.py                     CLI 入口与修复流程
├── core/
│   ├── coordinator.py         问题定位、EditBrief 交接与路由
│   ├── subagent.py            角色提示词、工具权限与执行
│   ├── prompts.py             共享系统提示词与项目指令加载
│   ├── public_validation.py   TestDesigner 提示词、基线试跑与测试方案
│   ├── query_engine.py        会话生命周期与上下文管理
│   ├── query_loop.py          流式模型调用与工具执行循环
│   ├── context.py             上下文预算与压缩
│   ├── memory_query.py        独立检索查询提取
│   ├── repair_memory.py       修复经验检索与维护
│   ├── runtime_pool.py        无状态角色 Runtime 池
│   └── verification.py        验证命令执行与结果处理
├── tools/                     工具注册、仓库操作、GitHub 与记忆工具
├── worker/                    阶段队列、后端回调与 worktree 管理
└── benchmark/                 任务提交与流水线调度基准
docs/assets/                   README 使用的图片
pyproject.toml                 包配置、依赖与 CLI 命令
.env.example                   模型 API 与 Worker 配置示例
```

- 从 [CLI 入口](repo_agent/cli.py) 开始，继续查看 [Coordinator](repo_agent/core/coordinator.py) 和[模型与工具执行循环](repo_agent/core/query_loop.py)。
- Implement、FailureReview、ExperienceCurator 的角色提示词位于 [subagent.py](repo_agent/core/subagent.py)；TestDesigner 提示词与基线试跑流程位于 [public_validation.py](repo_agent/core/public_validation.py)。
- Spring Boot 后端、Vue 前端及完整平台部署文档位于 [full-stack-integration](https://github.com/Artoriazzz/RepoAgent/tree/full-stack-integration) 分支：[快速开始](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/quickstart.md) · [WSL 部署与开发](https://github.com/Artoriazzz/RepoAgent/blob/full-stack-integration/docs/full-stack-development.md)。

## License

[MIT](LICENSE)
