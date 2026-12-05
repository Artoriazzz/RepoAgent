"""Run a frozen worker-count/queue topology matrix with incremental results."""
import argparse
import csv
from dataclasses import asdict
import hashlib
import importlib.util
import json
import random
from pathlib import Path
import statistics
import sys
from datetime import datetime, timezone


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tasks", nargs="+", type=int, default=[1, 10, 50, 100])
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--stage-delay", type=float)
    parser.add_argument("--variable-durations", action="store_true",
                        help="Sample each stage occurrence once and reuse it for both groups")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if min(args.tasks + [args.workers, args.repetitions]) < 1 or args.warmups < 0:
        parser.error("Counts must be positive and warmups non-negative")
    if args.variable_durations and args.stage_delay is not None:
        parser.error("--variable-durations cannot be combined with --stage-delay")
    spec = importlib.util.spec_from_file_location("frozen_pipeline_engine", args.engine_file)
    engine = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = engine
    spec.loader.exec_module(engine)
    durations = engine._stage_durations(args.stage_delay, [])
    experiments = [
        engine.Experiment("serial-" + str(args.workers), "完整 RepoAgent", "end_to_end",
                          end_to_end_workers=args.workers),
        engine.Experiment("pipeline-" + str(args.workers), "每角色 Worker 池", "pipeline",
                          workers_per_stage=args.workers),
    ]
    args.output.mkdir(parents=True, exist_ok=False)
    result = {"settings": {"task_counts": args.tasks, "workers": args.workers,
        "pipeline_total_workers": 6 * args.workers, "stage_durations_seconds": durations,
        "repetitions": args.repetitions, "warmups": args.warmups, "retry_ratio": .5,
        "seed": args.seed, "variable_durations": args.variable_durations,
        "stage_ranges_seconds": engine.VARIABLE_STAGE_RANGES if args.variable_durations else None,
        "engine_sha256": hashlib.sha256(args.engine_file.read_bytes()).hexdigest(),
        "simulation_only": True}, "runs": [], "summary": []}
    save(args.output / "results.json", result)
    for count in args.tasks:
        for repetition in range(-args.warmups + 1, args.repetitions + 1):
            sample_seed = args.seed + count * 1000 + repetition
            workload = engine.build_workload(count, .5, sample_seed)
            if args.variable_durations:
                rng = random.Random(sample_seed)
                workload = tuple(engine.TaskPlan(plan.task_id, plan.stages, tuple(
                    rng.uniform(*engine.VARIABLE_STAGE_RANGES[stage]) for stage in plan.stages
                )) for plan in workload)
            save(args.output / f"workload-{count}-rep-{repetition}.json",
                 {"seed": sample_seed, "tasks": [asdict(plan) for plan in workload]})
            for experiment in experiments:
                progress = {"task_count": count, "group": experiment.key,
                            "repetition": repetition, "warmup": repetition <= 0,
                            "started_at": datetime.now(timezone.utc).isoformat(),
                            "status": "running", "sample_seed": sample_seed}
                save(args.output / "progress.json", progress)
                print("START " + json.dumps(progress), flush=True)
                run = engine.run_experiment(experiment, workload, durations, repetition)
                print(f"DONE tasks={count} group={experiment.key} rep={repetition} "
                      f"seconds={run.makespan_seconds:.3f} throughput={run.throughput_tasks_per_minute:.3f}/min",
                      flush=True)
                if repetition > 0:
                    result["runs"].append(asdict(run))
                    save(args.output / "results.json", result)
        for experiment in experiments:
            runs = [r for r in result["runs"] if r["task_count"] == count and r["experiment"] == experiment.key]
            fields = ["makespan_seconds", "throughput_tasks_per_minute", "latency_p95_seconds",
                      "queue_wait_p95_seconds", "worker_utilization"]
            result["summary"].append({"tasks": count, "group": experiment.key,
                "total_workers": experiment.total_workers, "retry_tasks": runs[0]["retry_task_count"],
                **{field: statistics.median(r[field] for r in runs) for field in fields}})
        baseline, pipeline = result["summary"][-2:]
        pipeline["throughput_gain_percent"] = (
            pipeline["throughput_tasks_per_minute"] / baseline["throughput_tasks_per_minute"] - 1
        ) * 100
        baseline["throughput_gain_percent"] = 0.0
        for row in (baseline, pipeline):
            row["makespan_reduction_percent"] = (
                1 - row["makespan_seconds"] / baseline["makespan_seconds"]
            ) * 100
        save(args.output / "results.json", result)
        with (args.output / "summary.csv").open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(result["summary"][0]))
            writer.writeheader()
            writer.writerows(result["summary"])
    save(args.output / "progress.json", {"status": "completed"})
    (args.output / "finished.txt").write_text(datetime.now(timezone.utc).isoformat() + "\n")


if __name__ == "__main__":
    main()
