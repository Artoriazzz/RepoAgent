# 五实例波动耗时流水线实验

2026-12-02 在 WSL 完成，使用真实 Python 线程、进程内阻塞队列及 sleep 模拟。
不调用 LLM、RabbitMQ、MySQL、Docker 或 SWE-bench Harness，不评估修复率或 HTTP 接口容量。

- 任务规模：10、50、100，每轮一次性提交全部任务。
- 完整实例组：5 个 Worker，每个任务内部串行执行所有阶段。
- 流水线组：六类角色每类 5 个 Worker，共 30 个，阶段间通过阻塞队列交接。
- 每种规模 50% 的任务经历一次纠正并再次验证，所有任务最终进入经验阶段。
- 各组重复 3 轮、无预热，汇总取中位数，共 18 次正式运行。
- 随机种子为 `42 + task_count * 1000 + repetition`；每轮预先生成任务路径及每次阶段耗时，两种拓扑复用相同样本。

| 阶段 | 均匀分布耗时范围（秒） |
| --- | ---: |
| Coordinator：定位与初始分析 | 26–36 |
| Implement | 14–20 |
| Validation（包含再次验证） | 10–16 |
| Failure Review | 22–28 |
| Corrective Implement | 14–20 |
| Experience Memory | 8–12 |

| 任务数 | 完整实例耗时（秒） | 流水线耗时（秒） | 完整实例任务/分钟 | 流水线任务/分钟 | 吞吐提升 | 耗时下降 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 258.42 | 156.72 | 2.32 | 3.83 | 64.89% | 39.35% |
| 50 | 1002.90 | 405.59 | 2.99 | 7.40 | 147.27% | 59.56% |
| 100 | 2047.01 | 726.57 | 2.93 | 8.26 | 181.74% | 64.51% |

吞吐量 = 任务数 / 总完成时间（秒）× 60；吞吐提升以完整实例组为基准。
耗时下降 = 1 − 流水线中位耗时 / 完整实例中位耗时。
每次执行阶段数均应为 `4 × 任务数 + 3 × 纠正任务数`；18 次运行全部校验通过。
两组的总 Worker 数不同，收益包含额外并发资源，不能视为等资源对比。

## 原始数据与复现

- [results.json](results.json)：参数、18 次运行与分阶段统计。
- [summary.csv](summary.csv)：中位数汇总，包括 P95 延迟、排队时间和 Worker 利用率。
- [pipeline_benchmark.py](pipeline_benchmark.py) 与 [run_pipeline_scale_benchmark.py](run_pipeline_scale_benchmark.py)：实际执行的引擎与脚本快照。

在本目录下执行，输出目录必须尚不存在：

```bash
python run_pipeline_scale_benchmark.py \
  --engine-file pipeline_benchmark.py \
  --output reproduced-results \
  --tasks 10 50 100 --workers 5 --repetitions 3 --warmups 0 \
  --variable-durations --seed 42
```

线程调度及宿主机负载会影响实际耗时；任务路径与计划阶段耗时可按上述随机种子复现。
原始 WSL 目录：`/home/artoria/workspace/backend/benchmark-results/scale-variable-workers5-20261202/results`。

## P99 任务延迟补充

| 任务数 | 完整实例 P99（秒） | 流水线 P99（秒） |
| --- | ---: | ---: |
| 10 | 253.15 | 156.47 |
| 50 | 1002.36 | 400.68 |
| 100 | 2002.37 | 704.26 |

[P99 汇总 CSV](p99-summary.csv) 根据原始 `results.json` 中每轮的 `latency_p99_seconds` 取三轮中位数生成，
不是重新执行实验，也不是把三轮样本合并后计算分位数。每轮任务延迟从提交计时至完成，包含排队，
分位数使用线性插值。小样本（尤其 1 或 10 个任务）尾部分位数不稳定，不能用于生产 SLO 承诺。
原始引擎及运行结果保持不变；后续正式脚本会在汇总 CSV 和 Markdown 直接显示 P99。
