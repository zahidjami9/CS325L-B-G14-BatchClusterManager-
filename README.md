# B14 | Batch Cluster Manager

Reference implementation for CS-325L, section B. Use Ubuntu 24.04 Desktop or a compatible Linux lab machine. The GUI uses Qt 5 through PyQt5. The backend uses C11 and POSIX. No Python package installation outside Ubuntu's package manager is needed.

## Start here

Extract the ZIP and open a terminal in B14, where this README and Makefile are located.

    sudo apt update
    sudo apt install -y build-essential python3-pyqt5
    make test
    make run

Run one instance at a time. Keep the terminal open. Do not run the project as root. Tests and the GUI use the same two named FIFOs. On a clean start both paths should be absent. If startup fails, check the terminal and inspect /tmp/b14_dispatch_fifo and /tmp/b14_status_fifo with ls -l and fuser. Never remove another user's files.

1. Submit the default ten jobs. Check Node agents for worker PIDs and resource bars. Each of three simulated nodes has 50 cores and 51200 MB. Each real Linux child sleeps for the requested duration. Bars measure reserved simulated capacity, not host CPU load or resident memory.
2. During the 15-second run, select Node 1 and press Drain Node & Cordon. The maintenance table shows requeue latency and count. Watch workers restart on Node 2 with new PIDs. Reopen Node 1 before another run. Migrated jobs restart for their original duration.
3. To test failure, choose a PID from the active worker table. Verify it with ps -p PID -o pid,comm and send kill -KILL PID only to that task_worker. Watch for Killed, restored resources and removal of the PID.
4. For mixed durations use time 0. SJF compares queued jobs only. To create contention use 20 jobs requesting 50 cores each. FCFS and SJF can bypass temporarily rejected jobs. A waiting job gets a starvation boost after 10 seconds. Submitted priority is metadata. The xv6 priority scheduler runs independently.
5. Exit with Ctrl+C or close the window. Run make experiments with the GUI closed. Allow several minutes. This writes measured results.csv after all runs finish. Reopen with make run to view all three graphs. No sample data is presented as measured results.

## Kernel demo in a separate terminal

    sudo apt install -y git bc perl qemu-system-misc gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf
    make kernel

Requires QEMU 7.2 or newer. Inside xv6 run priotest and nodetest separately. Look for PASS from each. Exit QEMU with Ctrl+A then X. priotest checks setter return values and invalid inputs. It does not prove CPU scheduling order. nodetest inspects the additional live child, ticks and free pages. Use one CPU for the demo. Strict priority can starve lower priorities.

The xv6/ directory already includes the changes. MIT xv6-riscv source revision fa2ddcb7ca87a77af579380a6eafd5aff163b44f is distributed under xv6/LICENSE. To verify patches independently from B14, use a fresh directory.

    mkdir -p build/check
    git clone https://github.com/mit-pdos/xv6-riscv.git build/check/xv6
    git -C build/check/xv6 checkout fa2ddcb7ca87a77af579380a6eafd5aff163b44f
    git -C build/check/xv6 apply --check -p2 ../../../patches/combined.patch
    git -C build/check/xv6 apply -p2 ../../../patches/combined.patch
    make -C build/check/xv6 CPUS=1 qemu

## Verification and submission

Cross-compiled the four Linux translation units and five modified or added xv6 C units to object files. Checked patch applicability and exercised Qt offscreen with scripted events. The Windows environment did not run Linux integration tests, experiments or QEMU. Check all of them on Ubuntu before relying on this project. See DESIGN.md for implementation details.

This is AI-generated reference code. The course requires individual work, genuine history and a viva. Review permitted use with your instructor, implement and explain your own contributions, and keep existing history. Do not claim this archive as work previously committed by either member. Do not copy a nested Git repo into your group repo.

The course hand-in still needs the actual public group repository, original xv6 baseline commit, member-specific patches generated from genuine commits, a tested combined patch, report PDF with actual measurements and contributions, final-submission tag, matching 40-character hash and ZIP containing .git without build output. Each member submits the same four items and adds name, registration number and module privately. Confirm your actual group number before naming the repository. The proposal lists two members and omits accounting. The third tab here is maintenance.

