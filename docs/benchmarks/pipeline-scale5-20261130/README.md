# 五实例配置下的流水线吞吐实验

2026-11-30 在 WSL 完成。使用 Python 真实线程和进程内阻塞队列，
不调用 LLM、Docker、RabbitMQ 或 MySQL；阶段执行通过固定 sleep 模拟。

- 任务数：1、10、50、100，每轮一次性提交。
- 对照组：5 个完整 RepoAgent Worker，每个任务内部串行执行。
- 流水线组：六类角色各 5 个 Worker，总计 30 个。
- 阶段耗时：分析 12s、实现 20s、验证 15s、失败分析 14s、纠正实现 18s、记忆 10s。
- 50% 任务经过一次纠正并再次验证；按 Python round 取整，因此单任务组无纠正。
- 固定随机种子 42，每组预热 1 次、正式测量 3 次，汇总取中位数。
- 吞吐量 = 任务数 / 总完成时间（秒）× 60；延迟包含排队时间。

| 任务数 | 完整流程时间（秒） | 流水线时间（秒） | 完整流程任务/分钟 | 流水线任务/分钟 | 吞吐提升 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 57.00 | 57.00 | 1.05 | 1.05 | 基本无变化 |
| 10 | 208.00 | 124.00 | 2.88 | 4.84 | 67.74% |
| 50 | 852.01 | 297.01 | 3.52 | 10.10 | 186.87% |
| 100 | 1647.01 | 522.01 | 3.64 | 11.49 | 215.52% |

100 个任务时总完成时间降低 68.31%。24 次正式运行都完成全部任务，
每次阶段执行总数均为 `4 × 任务数 + 3 × 纠正任务数`。
不同 Worker 总数下的收益不能解释为同等资源下的纯流水线加速。

原始数据：

- [results.json](results.json)：配置、24 次运行、阶段耗时与汇总。
- [summary.csv](summary.csv)：各组中位数，包括 P95 延迟、排队和利用率。

复现时需使用尚不存在的输出目录：

```bash
python scripts/run_pipeline_scale_benchmark.py \
  --engine-file repo_agent/benchmark/pipeline_benchmark.py \
  --output benchmark-results/pipeline-scale5 \
  --tasks 1 10 50 100 --workers 5 --repetitions 3 --warmups 1
```

原始引擎 SHA-256：
`8c77c9c501481fc07691623e93a472173f171928615f21cf83edf2195e1e7183`。
原始 WSL 输出目录：
`/home/artoria/workspace/backend/benchmark-pipeline-scale5-20261130/results`。
