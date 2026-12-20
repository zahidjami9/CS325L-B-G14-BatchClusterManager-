#define _GNU_SOURCE
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <pthread.h>
#include <semaphore.h>
#include <signal.h>
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#define DIS "/tmp/b14_dispatch_fifo"
#define STATUS "/tmp/b14_status_fifo"
#define N 3
#define MAX 4096
#define SLOTS 50
typedef struct {
  int id,cpu,ram,ms,prio,best,node,pid;
  long start;
  char type;
} Packet;
static inline long now(void){
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC,&t);
  return t.tv_sec*1000L+t.tv_nsec/1000000;
}
static volatile sig_atomic_t stop;
static void quit(int sig){(void)sig;stop=1;}
static inline void setup(void){
  signal(SIGPIPE,SIG_IGN);
  signal(SIGINT,quit);
  signal(SIGTERM,quit);
  setvbuf(stdout,NULL,_IOLBF,0);
}
static inline int channel(const char *path,int flags){
  return open(path,flags|O_CLOEXEC|O_NOFOLLOW);
}

