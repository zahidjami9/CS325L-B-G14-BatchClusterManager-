#include "../common.h"
int main(int argc,char **argv){
  if(argc!=6)return 1;
  for(int i=0;i<atoi(argv[1]);i++){
    int ms=atoi(argv[4]);
    Packet p={.type='J',.cpu=atoi(argv[2]),.ram=atoi(argv[3]),
      .ms=ms?ms:200+((i*17+7)%20)*100,.prio=atoi(argv[5])};
    if(write(1,&p,sizeof p)!=sizeof p)return 1;
  }
  return 0;
}
