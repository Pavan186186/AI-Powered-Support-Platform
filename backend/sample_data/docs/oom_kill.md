# Container OOM Kill (Exit Code 137) Troubleshooting Guide

**Category:** runbook
**Service:** report-worker
**Error Codes:** ERR_OOM_KILLED, EXIT_CODE_137
**Tags:** kubernetes, memory, oom, python, worker

## Overview
`report-worker` executes asynchronous PDF, CSV, and analytics export jobs inside Kubernetes pods with strict memory limits. When resident set size (RSS) plus page cache backed by tmpfs exceeds the container cgroup `memory.max`, the Linux kernel OOM killer terminates the worker process with `SIGKILL` (`Exit Code 137`). Mid-flight jobs are aborted abruptly, leaving tickets stuck in `processing` and triggering repeated pod CrashLoopBackOff restarts.

## Symptoms & Log Signatures
Because `SIGKILL` cannot be caught by Python, the dying worker process rarely logs a final exception directly. Instead, Kubernetes pod events show `State: Terminated / Reason: OOMKilled / Exit Code: 137`, while sibling supervisor logs or job orchestrator logs emit `FATAL` or `ERROR` records with `error_code: "ERR_OOM_KILLED"` or `"EXIT_CODE_137"`, such as `Worker child process pid=412 exited unexpectedly with signal 9 (SIGKILL)` and `Memory watermark exceeded 92% before report generation completed`.

## Root Causes
1. **Unbounded In-Memory Query Result Loading:** Calling `.all()` on a SQLAlchemy query returning 500,000+ rows and materializing all ORM objects or Pandas DataFrames in memory simultaneously spikes RSS past the 1GiB/2GiB container limit.
2. **Large File Buffering Instead of Streaming:** Building multi-hundred-megabyte CSV/JSON exports inside an in-memory `io.BytesIO` buffer rather than streaming chunks to disk or multipart S3 upload doubles peak memory during compression.
3. **Python Native Extension / C-Heap Fragmentation:** Repeatedly allocating and freeing large NumPy arrays or PDF rendering buffers in long-lived Celery/RQ worker processes causes arena fragmentation that is never returned to the OS until worker recycling.
4. **Under-Provisioned Kubernetes Memory Limits:** A feature increase (e.g., embedding high-resolution charts or ML embeddings inside `report-worker`) increases baseline RSS from 400MiB to 1.1GiB while deployment `limits.memory` remains `1Gi`.

## Diagnostic Commands
Inspect pod termination reasons, cgroup memory usage, and kernel OOM logs:

```bash
kubectl describe pod -l app=report-worker -n production
kubectl top pods -l app=report-worker -n production
kubectl get events --field-selector reason=OOMKilling -n production
```

Reproduce memory growth locally or in staging using Python's `tracemalloc` or `memray` on the failing `report_id` payload to pinpoint the exact allocation frame.

## Step-by-Step Remediation
1. **Stabilize Affected Jobs:** Requeue failed jobs with smaller date-range partitions or move oversized export jobs to a dedicated `high-memory` worker queue (`limits.memory: 4Gi`) so standard tenant jobs are not starved.
2. **Switch to Server-Side Cursors / Streaming:** Replace `.all()` with SQLAlchemy `yield_per(1000)` (`execution_options(stream_results=True)`) and stream CSV/JSON rows directly through chunked generators or temporary disk files.
3. **Recycle Worker Processes Periodically:** Configure worker supervisor limits (`--max-tasks-per-child=50` or `--max-memory-per-child=750000`) so fragmented C-heap memory is reclaimed cleanly between heavy tasks.
4. **Set Explicit Python & Torch Thread Caps:** If the worker loads ML models or image processors, set `OMP_NUM_THREADS=2` and `MALLOC_ARENA_MAX=2` to curb native memory arena overhead.

## Prevention
Alert when container working-set memory exceeds 80% of `limits.memory` (`container_memory_working_set_bytes / kube_pod_container_resource_limits`), enforce maximum export row/date-range guards at the API layer, and run memory-profiling benchmarks in CI on large synthetic datasets.
