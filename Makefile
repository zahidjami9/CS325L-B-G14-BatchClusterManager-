CFLAGS = -std=gnu11 -O2 -Wall -Wextra -pthread
.PHONY: all run test experiments kernel clean
all: build/scheduler build/job_generator build/node_agent build/task_worker
build:
	mkdir -p build
build/scheduler: module1-242818/scheduler.c common.h | build
	$(CC) $(CFLAGS) $< -o $@
build/job_generator: module1-242818/generator.c common.h | build
	$(CC) $(CFLAGS) $< -o $@
build/node_agent: module2-242698/node.c common.h | build
	$(CC) $(CFLAGS) $< -o $@
build/task_worker: module2-242698/worker.c common.h | build
	$(CC) $(CFLAGS) $< -o $@
run: all
	/usr/bin/python3 app/dashboard.py
test: all
	QT_QPA_PLATFORM=offscreen /usr/bin/python3 app/dashboard.py --preview
	/usr/bin/python3 tests.py
experiments: all
	/usr/bin/python3 tests.py --measure
kernel:
	$(MAKE) -C xv6 CPUS=1 qemu
clean:
	rm -f build/scheduler build/job_generator build/node_agent build/task_worker

