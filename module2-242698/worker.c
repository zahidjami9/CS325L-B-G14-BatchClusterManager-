#include "../common.h"
int main(int argc,char **argv){
  if(argc!=2)return 1;
  long begin=now();
  usleep(atoi(argv[1])*1000U);
  int elapsed=now()-begin;
  return write(1,&elapsed,sizeof elapsed)!=sizeof elapsed;
}
