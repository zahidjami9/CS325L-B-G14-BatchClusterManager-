"""Exercise real processes through the same protocol as the Qt application."""
import csv
import os
import queue
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

class Engine:
    def __enter__(self):
        self.p = subprocess.Popen(['./build/scheduler'],text=True,stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,bufsize=1)
        self.events = queue.Queue()
        def read():
            for line in self.p.stdout:
                self.events.put(line.split())
            self.events.put(['EOF'])
        threading.Thread(target=read,daemon=True).start()
        self.node = int(self.next('DAEMON')[1])
        self.next('NODE')
        return self

    def send(self,s):
        print(s,file=self.p.stdin,flush=True)

    def next(self,tag,match=lambda a:True):
        deadline = time.monotonic()+20
        while time.monotonic()<deadline:
            a = self.events.get(timeout=20)
            if a[0] in ['ERROR','EOF'] or (a[0]=='PAUSED' and tag!='PAUSED'):
                raise AssertionError(a)
            if a[0]==tag and match(a):
                return a
        raise TimeoutError(tag)

    def __exit__(self,*args):
        if self.p.poll() is None:
            self.p.send_signal(signal.SIGINT)
        assert self.p.wait(timeout=6)==0
        assert not Path('/tmp/b14_dispatch_fifo').exists()
        assert not Path('/tmp/b14_status_fifo').exists()

def waiting(n,sjf):
    with Engine() as e:
        e.send(f'policy {sjf} 0')
        e.send(f'add {n} 50 1024 0 5')
        durations = {a[1]:int(a[4]) for a in (e.next('JOB') for _ in range(n))}
        starts = [e.next('RUN') for _ in range(n)]
        if sjf:
            assert [durations[a[1]] for a in starts[:3]]==sorted(durations.values())[:3]
        return statistics.mean(int(a[4]) for a in starts)

def drain(n):
    with Engine() as e:
        e.send(f'add {n} 1 512 30000 5')
        first = [e.next('RUN') for _ in range(n)]
        assert all(a[2]=='0' for a in first)
        e.send('drain 0')
        moves,starts = set(),set()
        elapsed = None
        deadline = time.monotonic()+15
        while len(starts)<n or elapsed is None:
            assert time.monotonic()<deadline
            a = e.events.get(timeout=5)
            if a[0]=='MOVE':
                moves.add(a[1])
            elif a[0]=='DRAIN':
                assert int(a[2])==n
                elapsed = int(a[3])
            elif a[0]=='RUN':
                assert a[2]=='1'
                starts.add(a[1])
        assert moves==starts=={a[1] for a in first}
        return elapsed

def generator_failure():
    # Use an isolated build folder so the actual executables stay intact.
    import tempfile
    root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)/'build'
        build.mkdir()
        for name in ('scheduler','node_agent','task_worker'):
            (build/name).symlink_to(root/'build'/name)
        os.chdir(tmp)
        try:
            with Engine() as e:
                for failure in ('missing','truncated'):
                    if failure=='truncated':
                        (build/'job_generator').symlink_to('/bin/true')
                    e.send('add 2 1 512 500 5')
                    while True:
                        event = e.events.get(timeout=5)
                        if event[0]!='NODE':
                            break
                    assert event[:2]==['ERROR','generator'],event
                (build/'job_generator').unlink()
                (build/'job_generator').symlink_to(root/'build/job_generator')
                e.send('add 100 1 512 500 5')
                assert [int(e.next('JOB')[1]) for _ in range(100)]==list(range(1,101))
        finally:
            os.chdir(root)

def verify():
    generator_failure()
    print('Generator failure and batch recovery passed')
    fcfs,sjf = waiting(20,0),waiting(20,1)
    print('Average wait (ms)',fcfs,sjf)
    assert sjf<fcfs
    with Engine() as e:
        e.send('add 4 1 40000 20000 4')
        runs = [e.next('RUN') for _ in range(3)]
        assert {a[2] for a in runs}=={'0','1','2'}
        pid = int(runs[0][3])
        os.kill(pid,signal.SIGKILL)
        assert e.next('END')[2]=='K'
        assert not Path(f'/proc/{pid}').exists()
        assert e.next('RUN')[1]=='4'
    print('RAM admission, SIGKILL, reaping and slot recovery passed')
    with Engine() as e:
        e.send('add 1 20 500 20000 1')
        e.next('RUN')
        e.send('add 1 40 500 20000 1')
        e.next('RUN')
        e.send('policy 0 1')
        e.send('add 1 5 500 20000 1')
        assert e.next('RUN')[2]=='1'
    print('Best-Fit passed')
    print('Drain and SIGINT under load passed, ms',drain(10))
    with Engine() as e:
        os.kill(e.node,signal.SIGTERM)
        e.next('PAUSED')
        e.send('add 1 1 100 1000 1')
        e.next('JOB')
    with Engine() as e:
        e.send('add 1 1 100 250 5')
        assert e.next('END')[2]=='F'
    print('Disconnect and normal completion passed')

def utilization(rate,best):
    with Engine() as e:
        e.send(f'policy 0 {best}')
        start = time.monotonic()
        samples = []
        current = {}
        for i in range(3*rate):
            e.send(f'add 1 {1+i%8} {512+512*(i%9)} 1500 5')
            time.sleep(max(0,start+(i+1)/rate-time.monotonic()))
            while not e.events.empty():
                a = e.events.get_nowait()
                if a[0]=='NODE':
                    current[a[1]] = (int(a[2]),int(a[3]))
                    if len(current)==3:
                        samples.append([100*sum(x)/cap for x,cap in
                                        zip(zip(*current.values()),(150,153600))])
                        current.clear()
        return [statistics.mean(x) for x in zip(*samples)]

def measure():
    with open('results.tmp','w',newline='') as f:
        writer = csv.writer(f)
        for n in (10,20,40,60,80,100):
            for i,label in enumerate(['FCFS','SJF']):
                print('Measuring',label,n,flush=True)
                writer.writerow(['wait',label,n,waiting(n,i)])
        for rate in (5,10,20,30,40):
            for i,label in enumerate(['First','Best']):
                for resource,y in zip(['CPU','RAM'],utilization(rate,i)):
                    writer.writerow(['load',label+' '+resource,rate,y])
        for n in (5,10,20,30,40,50):
            writer.writerow(['drain','Drain',n,drain(n)])
    os.replace('results.tmp','results.csv')

if __name__=='__main__':
    measure() if '--measure' in sys.argv else verify()
