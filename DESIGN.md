# B14 implementation notes

## Scheduler · module1-242818

The Qt process sends commands on standard input. The scheduler forks and executes job_generator for each batch. A private pipe carries fixed-size packets to the parent. The parent waits for the generator, adds jobs under a mutex and reports JOB events. A dispatcher thread picks the oldest eligible job or shortest eligible duration, with migration and starvation boosts ahead of normal jobs. A counting semaphore limits outstanding jobs to 150. The detached aging thread consumes an alarm flag. Handlers only update flags or rearm the timer.

A dispatch write uses /tmp/b14_dispatch_fifo. A reservation in flight consumes a slot until rejection, completion, failure or migration. The independent daemon returns binary packets over /tmp/b14_status_fifo. Both binaries use common.h and must be built together. A disconnected daemon pauses dispatch. Restart the app to reconnect. The job table retains at most 4095 jobs per session.

## Node agents · module2-242698

The executor has a 512 KiB pthread stack. A heartbeat thread reports every 200 ms. The node table uses one mutex and each node owns a counting semaphore. First-Fit scans node order. Best-Fit minimizes remaining cores times 1024 plus remaining MB, so the two normalized resources have equal weight.

Each accepted job forks a task_worker process. Its standard output is a private pipe carrying elapsed milliseconds. SIGCHLD flags the executor to drain waitpid with WNOHANG. The polling fallback also reaps children if multiple signals coalesce. Closing the pipe without a metric is treated as failure or migration. Node allocation is returned once per reaped child. Command and event IDs are one-based for jobs and zero-based for nodes.

## Maintenance

The daemon cordons before signaling the process group. Both parent and child call setpgid to reduce the exec race. A terminated worker on a draining node produces MOVE. The scheduler masks SIGALRM in the handling thread and updates queue state under its mutex. DRAIN arrives after the last original worker has been reaped. Its latency ends at requeue, before replacement jobs necessarily start. Completed workers are not replayed. The experiment uses 5 through 50 active jobs.

## Experiments

tests.py measures elapsed time from insertion to acknowledgement, including IPC delays. The waiting experiment holds request size at one full node. The utilization experiment averages heartbeat snapshots during three seconds of paced submissions. The placement studies compare First-Fit and Best-Fit with the same input pattern. Drain trials compare sets of job IDs before and after migration. These are single runs. Repeat trials for a stronger report and preserve CSV files separately.

## Kernel

The priority syscall accepts values 1 through 10. The scheduler scans for the highest runnable priority, rotates ties and rechecks the chosen state while holding the process lock. Node statistics count active processes under individual locks, read uptime under tickslock and count the allocator free list under its lock. This is a sampled snapshot. The counters can change between readings.

## Review exercises

Explain why SIGKILL cannot deliver a final pipe metric, why a single SIGCHLD may correspond to several children, and why the GUI never holds the node mutex. Trace one migrated job ID through scheduler.c, node.c and dashboard.py. Test a worker death during a drain and record the outcome. Review shutdown with jobs pending and repeat the disconnected-reader case before demo day.

