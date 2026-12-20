#include "kernel/types.h"
#include "kernel/nodestat.h"
#include "user/user.h"
int main(void){
  int pid = getpid();
  if (setjobprio(pid, 10) || setjobprio(pid, 0) != -1 ||
      setjobprio(pid, 11) != -1 || setjobprio(-1, 1) != -1 ||
      setjobprio(pid, 1)) exit(1);
  printf("priotest PASS\n");
  exit(0);
}
