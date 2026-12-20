#include "kernel/types.h"
#include "kernel/nodestat.h"
#include "user/user.h"
int main(void){
  struct nodestat a, b;
  if (getnodeinfo(&a) || a.freepages <= 0) exit(1);
  int pid = fork();
  if (pid < 0) exit(1);
  if (!pid) { pause(20); exit(0); }
  pause(2);
  int rc = getnodeinfo(&b);
  wait(0);
  if (rc || b.processes <= a.processes || b.uptime <= a.uptime ||
      b.freepages >= a.freepages) exit(1);
  printf("processes %d ticks %d pages %d\n", b.processes, b.uptime, b.freepages);
  printf("nodetest PASS\n");
  exit(0);
}
