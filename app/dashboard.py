"""Qt front end. Only the Qt event loop touches widgets."""
import csv
import signal
import sys
from pathlib import Path
from PyQt5.QtCore import QProcess, Qt, QTimer
from PyQt5.QtGui import QPainter, QColor
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QTabWidget,
    QHBoxLayout, QVBoxLayout, QLabel, QComboBox, QPushButton, QSpinBox,
    QProgressBar, QTableWidget, QTableWidgetItem, QHeaderView)

class Graph(QWidget):
    def __init__(self, key, axes):
        super().__init__()
        self.key, self.axes = key, axes
        self.setMinimumHeight(175)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#ffffff'))
        p.drawText(18, 22, self.axes)
        file = Path('results.csv')
        rows = []
        if file.exists():
            with file.open() as f:
                rows = [r for r in csv.reader(f) if len(r)==4 and r[0]==self.key]
        if not rows:
            p.drawText(18, 65, 'Run make experiments with the dashboard closed to collect samples.')
            return
        w, h = self.width()-105, self.height()-85
        top = max(1, max(float(r[3]) for r in rows))
        right = max(int(r[2]) for r in rows)
        for k in range(5):
            y = 48+h-round(k*h/4)
            p.setPen(QColor('#dbe5ed'))
            p.drawLine(65,y,65+w,y)
            p.setPen(QColor('#34465f'))
            p.drawText(6,y+4,f'{top*k/4:.1f}')
            p.drawText(60+round(k*w/4),h+70,f'{right*k/4:g}')
        for i,name in enumerate(sorted(set(r[1] for r in rows))):
            color = QColor(['#087f75','#ba5117','#165cb6','#773abc'][i%4])
            p.setPen(color)
            p.setBrush(color)
            p.drawText(360+150*i,22,name)
            prev = None
            for _,_,x,y in sorted((r for r in rows if r[1]==name),key=lambda r:int(r[2])):
                pos = (65+round(int(x)*w/right),48+h-round(float(y)*h/top))
                if prev:
                    p.drawLine(*prev,*pos)
                p.drawEllipse(pos[0]-3,pos[1]-3,6,6)
                prev = pos

def combo(items):
    box = QComboBox()
    box.addItems(items)
    return box

class Dashboard(QMainWindow):
    def __init__(self, preview=False):
        super().__init__()
        self.setWindowTitle('B14  /  Batch Cluster Manager')
        self.resize(1150,760)
        self.setStyleSheet("""
          QWidget {font: 10pt 'Segoe UI'; color:#183451; background:#f1f5fa}
          QTableWidget,QSpinBox,QComboBox,QTabWidget::pane {background:white}
          QPushButton {padding:8px 14px;background:#09695f;color:white;border-radius:5px}
          QPushButton:hover {background:#08554e}
          QProgressBar {background:white;text-align:center;border:1px solid #d4e0ed}
          QProgressBar::chunk {background:#5cd4bc}
          QHeaderView::section,QTabBar::tab {padding:9px;background:#deebf5;border:0}
          QTabBar::tab:selected {background:#153751;color:white}
        """)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.info = QLabel('B14   /   Starting cluster')
        bar.addWidget(self.info,1)
        self.node = combo(['Node 1','Node 2','Node 3'])
        bar.addWidget(self.node)
        for text,cmd in [('Drain Node & Cordon','drain'),('Reopen','open')]:
            button = QPushButton(text)
            button.clicked.connect(lambda checked,c=cmd:self.control(c))
            bar.addWidget(button)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        def page(name):
            panel = QWidget()
            tabs.addTab(panel,name)
            return QVBoxLayout(panel)
        scheduler = page('01    Job scheduler')
        nodes = page('02    Node agents')
        maintenance = page('03    Maintenance')
        form = QHBoxLayout()
        scheduler.addLayout(form)
        self.inputs = []
        for name,low,high,value in [('Jobs',1,100,10),('Cores',1,50,1),
                ('RAM (MB)',1,51200,512),('Time (ms)',0,600000,15000),('Priority',1,10,5)]:
            box = QSpinBox()
            box.setRange(low,high)
            box.setValue(value)
            self.inputs.append(box)
            form.addWidget(QLabel(name))
            form.addWidget(box)
        self.policy = combo(['FCFS','SJF'])
        form.addWidget(self.policy)
        submit = QPushButton('Submit')
        form.addWidget(submit)
        submit.clicked.connect(lambda:self.send('add '+' '.join(str(b.value()) for b in self.inputs)))
        scheduler.addWidget(QLabel('Set time to 0 for mixed durations. Priority is recorded separately from FCFS and SJF.'))
        def table(panel, names):
            t = QTableWidget(0,len(names))
            t.setHorizontalHeaderLabels(names)
            t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            t.setEditTriggers(QTableWidget.NoEditTriggers)
            panel.addWidget(t,2)
            return t
        self.jobs = table(scheduler,['Job','Cores','MB','ms','Priority','State','Node','PID','Wait ms'])
        scheduler.addWidget(Graph('wait','Mean wait (ms) by submitted jobs'),1)
        self.placement = combo(['First-Fit','Best-Fit'])
        nodes.addWidget(self.placement)
        self.policy.currentIndexChanged.connect(self.configure)
        self.placement.currentIndexChanged.connect(self.configure)
        self.bars = []
        for i in range(3):
            row = QHBoxLayout()
            nodes.addLayout(row)
            name = QLabel(f'Node {i+1}')
            row.addWidget(name)
            pair = [QProgressBar(),QProgressBar()]
            for b in pair:
                row.addWidget(b,1)
            self.bars.append((name,*pair))
        self.workers = table(nodes,['Job','Node','Worker PID','Cores','RAM (MB)'])
        nodes.addWidget(Graph('load','Reserved capacity (%) by jobs/sec'),1)
        self.events = table(maintenance,['Node','Migrated jobs','Drain latency (ms)'])
        maintenance.addWidget(Graph('drain','Drain latency (ms) by active jobs'),1)
        self.engine = QProcess(self)
        self.engine.readyReadStandardOutput.connect(self.read)
        self.engine.readyReadStandardError.connect(
            lambda:self.info.setText(bytes(self.engine.readAllStandardError()).decode().strip()))
        self.engine.errorOccurred.connect(lambda:self.info.setText('Engine unavailable. Check make and FIFO ownership.'))
        self.engine.finished.connect(lambda *_:self.info.setText('Scheduler stopped'))
        if not preview:
            self.engine.start('./build/scheduler',[])

    def configure(self):
        self.send(f'policy {self.policy.currentIndex()} {self.placement.currentIndex()}')

    def control(self,cmd):
        self.send(f'{cmd} {self.node.currentIndex()}')
        if cmd=='drain':
            self.info.setText('Draining '+self.node.currentText())

    def send(self,line):
        self.engine.write((line+'\n').encode())

    def read(self):
        while self.engine.canReadLine():
            self.event_line(bytes(self.engine.readLine()).decode().strip())

    def event_line(self,line):
        tag,*a = line.split()
        def fill(table,r,c,values):
            if r==table.rowCount():
                table.insertRow(r)
            for i,v in enumerate(values):
                table.setItem(r,c+i,QTableWidgetItem(str(v)))
        if tag in ('ERROR','PAUSED','DAEMON'):
            self.info.setText('B14   /   '+line)
            if tag=='PAUSED':
                for r in range(self.jobs.rowCount()):
                    if self.jobs.item(r,5).text() in ('Queued','Boosted','Running','Requeued'):
                        fill(self.jobs,r,5,['Paused'])
            return
        n = int(a[0])
        if tag=='NODE':
            name,cpu,ram = self.bars[n]
            name.setText(f'Node {n+1}    '+('Cordoned' if int(a[4]) else 'Online')+f'    {a[3]} workers')
            for bar,v,limit,label in [(cpu,a[1],50,'cores'),(ram,a[2],51200,'MB')]:
                bar.setRange(0,limit)
                bar.setValue(int(v))
                bar.setFormat(f'{v} / {limit} {label}   %p%')
        elif tag=='DRAIN':
            fill(self.events,self.events.rowCount(),0,[n+1,*a[1:]])
            self.info.setText(f'Node {n+1} cordoned    /    {a[1]} migrated in {a[2]} ms')
        elif tag=='JOB':
            fill(self.jobs,n-1,0,a+['Queued'])
        elif tag=='AGE':
            fill(self.jobs,n-1,5,['Boosted'])
        elif tag=='RUN':
            node = int(a[1])+1
            fill(self.jobs,n-1,5,['Running',node,*a[2:]])
            fill(self.workers,self.workers.rowCount(),0,[n,node,a[2],
                self.jobs.item(n-1,1).text(),self.jobs.item(n-1,2).text()])
        elif tag in ('MOVE','END'):
            state = 'Requeued' if tag=='MOVE' else ('Finished' if a[1]=='F' else 'Killed')
            fill(self.jobs,n-1,5,[state,'',''])
            for i in range(self.workers.rowCount()):
                if self.workers.item(i,0).text()==a[0]:
                    self.workers.removeRow(i)
                    break

    def closeEvent(self,event):
        if self.engine.state()!=QProcess.NotRunning:
            self.send('quit')
            self.engine.waitForFinished(5000)
        event.accept()

if __name__=='__main__':
    app = QApplication(sys.argv)
    preview = '--preview' in sys.argv
    window = Dashboard(preview)
    window.show()
    timer = QTimer()
    timer.timeout.connect(lambda:None)
    timer.start(100)
    signal.signal(signal.SIGINT,lambda *_:window.close())
    if preview:
        for line in ['JOB 1 1 512 1000 5','RUN 1 0 123 2','NODE 0 1 512 1 0',
                     'MOVE 1 0','DRAIN 0 1 4','RUN 1 1 124 2','END 1 F 1000']:
            window.event_line(line)
        assert window.workers.rowCount()==0 and window.jobs.item(0,5).text()=='Finished'
        for tab in window.findChild(QTabWidget).findChildren(QTableWidget):
            assert tab.columnCount() > 0
        for i in range(3):
            window.findChild(QTabWidget).setCurrentIndex(i)
            app.processEvents()
            assert not window.grab().isNull()
        QTimer.singleShot(300,window.close)
    sys.exit(app.exec_())
