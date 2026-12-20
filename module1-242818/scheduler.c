#include "../common.h"
#include <poll.h>
typedef struct { Packet p; long queued,retry; int boost; char state; } Job;
static Job jobs[MAX];
static int count,sjf,best,out,in,paused;
static long drain[N];
static int migrated[N];
static volatile sig_atomic_t tick;
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static sem_t slots,done;
static void alarm_tick(int sig){(void)sig;tick=1;alarm(1);}
static void *aging(void *arg){
  (void)arg;
  while(!stop){
    if(tick){
      tick=0;
      pthread_mutex_lock(&mutex);
      for(int i=1;i<=count;i++){
        Job *j=&jobs[i];
        if(j->state=='Q'&&now()-j->queued>=10000&&j->boost==0){
          j->boost=1;printf("AGE %d\n",i);
        }
      }
      pthread_mutex_unlock(&mutex);
    }
    usleep(50000);
  }
  sem_post(&done);return NULL;
}
static int transmit(Packet p){
  if(paused)return 0;
  if(write(out,&p,sizeof p)==sizeof p)return 1;
  if(errno!=EAGAIN){
    paused=1;puts("PAUSED dispatch channel disconnected");
  }
  return 0;
}
static void *dispatcher(void *arg){
  (void)arg;
  while(!stop){
    pthread_mutex_lock(&mutex);
    Job *pick=NULL;
    for(int i=1;i<=count&&!paused;i++){
      Job *j=&jobs[i];
      if(j->state!='Q'||j->retry>now())continue;
      if(!pick||j->boost>pick->boost||
        (!j->boost&&!pick->boost&&sjf&&j->p.ms<pick->p.ms))pick=j;
    }
    if(pick&&sem_trywait(&slots)==0){
      pick->p.best=best;
      if(transmit(pick->p))pick->state='S';
      else sem_post(&slots);
    }
    pthread_mutex_unlock(&mutex);
    usleep(4000);
  }
  return NULL;
}
static void status(Packet p){
  int i=p.node;
  if(p.type=='H'){
    printf("NODE %d %d %d %d %d\n",i,p.cpu,p.ram,p.pid,p.best);return;
  }
  if(p.type=='D'){
    printf("DRAIN %d %d %ld\n",i,migrated[i],now()-drain[i]);drain[i]=0;return;
  }
  Job *j=&jobs[p.id];
  if(p.type=='A'){
    j->state='A';
    printf("RUN %d %d %d %ld\n",p.id,i,p.pid,now()-j->queued);return;
  }
  sem_post(&slots);
  if(p.type=='R'){j->state='Q';j->retry=now()+150;return;}
  // A freed slot makes previously rejected jobs eligible immediately.
  for(int k=1;k<=count;k++)jobs[k].retry=0;
  if(p.type=='M'){
    sigset_t mask,old;sigemptyset(&mask);sigaddset(&mask,SIGALRM);
    pthread_sigmask(SIG_BLOCK,&mask,&old);
    j->state='Q';j->boost=2;j->queued=now();migrated[i]++;
    printf("MOVE %d %d\n",p.id,i);
    pthread_sigmask(SIG_SETMASK,&old,NULL);
  }else{
    j->state=p.type;
    printf("END %d %c %d\n",p.id,p.type,p.ms);
  }
}
static void command(char *line){
  int a,b,c,d,e;
  if(sscanf(line,"add %d %d %d %d %d",&a,&b,&c,&d,&e)==5){
    if(a<1||a>100||count+a>=MAX||b<1||b>50||c<1||c>51200||
       d<0||d>600000||e<1||e>10){puts("ERROR invalid request or job limit");return;}
    int fd[2];if(pipe2(fd,O_CLOEXEC)){
      puts("ERROR cannot create generator pipe");return;
    }
    char args[5][16];int values[]={a,b,c,d,e};
    for(int k=0;k<5;k++)snprintf(args[k],16,"%d",values[k]);
    int pid=fork();
    if(pid<0){
      close(fd[0]);close(fd[1]);
      puts("ERROR cannot fork job generator");return;
    }
    if(!pid){
      if(dup2(fd[1],STDOUT_FILENO)<0)_exit(126);
      execl("./build/job_generator","job_generator",args[0],args[1],args[2],args[3],args[4],(char*)0);
      _exit(127);
    }
    close(fd[1]);
    // Stage a whole batch before assigning IDs or notifying the GUI.
    Packet batch[100];
    size_t used=0,expected=(size_t)a*sizeof(Packet);
    while(used<expected){
      ssize_t n=read(fd[0],(char*)batch+used,expected-used);
      if(n<0&&errno==EINTR)continue;
      if(n<=0)break;
      used+=(size_t)n;
    }
    close(fd[0]);
    int result=0,child;
    do { child=waitpid(pid,&result,0); } while(child<0&&errno==EINTR);
    if(child!=pid||!WIFEXITED(result)||WEXITSTATUS(result)||used!=expected){
      puts("ERROR generator failed or incomplete batch, no jobs queued");
      return;
    }
    for(int k=0;k<a;k++){
      Packet p=batch[k];
      p.id=++count;jobs[count]=(Job){.p=p,.queued=now(),.state='Q'};
      printf("JOB %d %d %d %d %d\n",count,p.cpu,p.ram,p.ms,p.prio);
    }
  }else if(sscanf(line,"policy %d %d",&a,&b)==2){sjf=a;best=b;}
  else if(sscanf(line,"drain %d",&a)==1&&a>=0&&a<N&&!drain[a]){
    if(transmit((Packet){.type='D',.node=a})){
      drain[a]=now();migrated[a]=0;
    }
  }else if(sscanf(line,"open %d",&a)==1&&a>=0&&a<N&&!drain[a])
    transmit((Packet){.type='U',.node=a});
  else if(!strncmp(line,"quit",4))stop=1;
}
int main(void){
  setup();signal(SIGALRM,alarm_tick);
  if(mkfifo(DIS,0600)){perror(DIS);return 1;}
  if(mkfifo(STATUS,0600)){perror(STATUS);unlink(DIS);return 1;}
  int node=fork();
  if(!node){execl("./build/node_agent","node_agent",(char*)0);_exit(127);}
  if(node<0){unlink(DIS);unlink(STATUS);return 1;}
  printf("DAEMON %d\n",node);
  in=channel(STATUS,O_RDONLY|O_NONBLOCK);
  for(int k=0;k<500;k++){
    out=channel(DIS,O_WRONLY|O_NONBLOCK);
    if(out>=0)break;
    usleep(10000);
  }
  if(out<0||in<0){kill(node,SIGKILL);waitpid(node,NULL,0);unlink(DIS);unlink(STATUS);return 1;}
  sem_init(&slots,0,N*SLOTS);sem_init(&done,0,0);
  pthread_t a,b;pthread_attr_t attr;
  pthread_attr_init(&attr);pthread_attr_setdetachstate(&attr,PTHREAD_CREATE_DETACHED);
  pthread_create(&a,NULL,dispatcher,NULL);pthread_create(&b,&attr,aging,NULL);
  pthread_attr_destroy(&attr);alarm(1);
  setbuf(stdin,NULL);
  while(!stop){
    struct pollfd f={0,POLLIN,0};
    int ready=poll(&f,1,5);
    pthread_mutex_lock(&mutex);
    Packet p;
    while(read(in,&p,sizeof p)==sizeof p)status(p);
    if(ready>0){
      char line[200];
      if(fgets(line,sizeof line,stdin))command(line);
      else stop=1;
    }
    if(node>0&&waitpid(node,NULL,WNOHANG)==node){
      node=-1;if(!paused)puts("PAUSED node daemon offline");
      paused=1;
    }
    pthread_mutex_unlock(&mutex);
  }
  alarm(0);pthread_join(a,NULL);
  while(sem_wait(&done)&&errno==EINTR){}
  close(out);close(in);
  if(node>0){kill(node,SIGTERM);waitpid(node,NULL,0);}
  unlink(DIS);unlink(STATUS);
  return 0;
}
