#include "../common.h"
typedef struct {
  int cpu,ram,group,count,closed,draining;
  sem_t slots;
} Node;
static Node nodes[N];
static Packet tasks[N*SLOTS];
static int pipes[N*SLOTS],in,out;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static volatile sig_atomic_t changed;
static void child(int s){(void)s;changed=1;}
static void send_status(Packet p,char type){
  p.type=type;
  if(write(out,&p,sizeof p)!=sizeof p) stop=1;
}
static int choose(Packet p){
  int pick=-1,min=1000000;
  for(int i=0;i<N;i++){
    Node *n=&nodes[i];
    int c=50-n->cpu-p.cpu,r=51200-n->ram-p.ram;
    if(n->closed||n->count>=SLOTS||c<0||r<0) continue;
    if(!p.best)return i;
    if(c*1024+r<min){min=c*1024+r;pick=i;}
  }
  return pick;
}
static void launch(Packet p){
  int i=choose(p),fd[2],k=0;
  if(i<0||pipe2(fd,O_CLOEXEC)<0){send_status(p,'R');return;}
  Node *n=&nodes[i];
  while(tasks[k].pid) k++;
  char duration[24];
  snprintf(duration,sizeof duration,"%d",p.ms);
  char *args[]={"./build/task_worker",duration,NULL};
  int pid=fork();
  if(!pid){
    setpgid(0,n->group);
    dup2(fd[1],1);
    execvp(args[0],args);
    _exit(127);
  }
  close(fd[1]);
  if(pid<0){close(fd[0]);send_status(p,'R');return;}
  if(!n->count)n->group=pid;
  setpgid(pid,n->group);
  sem_wait(&n->slots);
  n->cpu+=p.cpu;n->ram+=p.ram;n->count++;
  p.node=i;p.pid=pid;p.start=now();
  tasks[k]=p;pipes[k]=fd[0];
  send_status(p,'A');
}
static void reap(void){
  int pid,status;
  changed=0;
  while((pid=waitpid(-1,&status,WNOHANG))>0){
    for(int k=0;k<N*SLOTS;k++) if(tasks[k].pid==pid){
      Packet p=tasks[k];Node *n=&nodes[p.node];
      int elapsed=0;
      int ok=read(pipes[k],&elapsed,sizeof elapsed)==sizeof elapsed;
      close(pipes[k]);tasks[k].pid=0;
      n->cpu-=p.cpu;n->ram-=p.ram;n->count--;
      sem_post(&n->slots);
      p.ms=ok?elapsed:(int)(now()-p.start);
      send_status(p,ok&&WIFEXITED(status)&&!WEXITSTATUS(status)?'F':n->draining?'M':'K');
      if(!n->count){
        n->group=0;
        if(n->draining){n->draining=0;send_status(p,'D');}
      }
      break;
    }
  }
}
static void *executor(void *unused){
  (void)unused;
  while(!stop){
    Packet p;
    pthread_mutex_lock(&lock);
    if(changed)reap();
    ssize_t size=read(in,&p,sizeof p);
    if(size==sizeof p){
      if(p.type=='J') launch(p);
      else if(p.node>=0&&p.node<N){
        Node *n=&nodes[p.node];
        if(p.type=='U'&&!n->draining)n->closed=0;
        if(p.type=='D'){
          n->closed=1;
          if(n->count){n->draining=1;killpg(n->group,SIGTERM);}
          else send_status(p,'D');
        }
      }
    }else if(size==0)stop=1;
    reap();
    pthread_mutex_unlock(&lock);
    usleep(3000);
  }
  return NULL;
}
static void *heartbeat(void *unused){
  (void)unused;
  while(!stop){
    pthread_mutex_lock(&lock);
    for(int i=0;i<N;i++){
      Node *n=&nodes[i];
      send_status((Packet){.node=i,.cpu=n->cpu,.ram=n->ram,.pid=n->count,.best=n->closed},'H');
    }
    pthread_mutex_unlock(&lock);
    usleep(200000);
  }
  return NULL;
}
int main(void){
  setup();signal(SIGCHLD,child);
  in=channel(DIS,O_RDONLY);out=channel(STATUS,O_WRONLY);
  if(in<0||out<0)return 1;
  fcntl(in,F_SETFL,O_NONBLOCK);
  for(int i=0;i<N;i++)sem_init(&nodes[i].slots,0,SLOTS);
  pthread_t a,b;pthread_attr_t attr;
  pthread_attr_init(&attr);pthread_attr_setstacksize(&attr,512*1024);
  pthread_create(&a,&attr,executor,NULL);pthread_attr_destroy(&attr);
  pthread_create(&b,NULL,heartbeat,NULL);
  pthread_join(a,NULL);pthread_join(b,NULL);
  for(int i=0;i<N*SLOTS;i++)if(tasks[i].pid)kill(tasks[i].pid,SIGKILL);
  while(wait(NULL)>0||errno==EINTR){}
  for(int i=0;i<N;i++)sem_destroy(&nodes[i].slots);
  close(in);close(out);
  return 0;
}
