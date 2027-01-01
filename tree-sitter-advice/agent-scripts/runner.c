#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
int main(int c,char**v){ // prog bin [all]
 int fd=open(v[2],O_RDONLY);struct stat st;fstat(fd,&st);char*p=mmap(0,st.st_size,PROT_READ,MAP_PRIVATE,fd,0),*e=p+st.st_size;
 int m=memfd_create("o",0),nul=open("/dev/null",O_RDWR),bad=0;char*env[]={"PATH=/usr/bin:/bin","LC_ALL=C","MALLOC_PERTURB_=165","ASAN_OPTIONS=detect_leaks=0",0};
 static char buf[1<<24];
 while(p<e){char*s[3];for(int i=0;i<3;i++){unsigned l;memcpy(&l,p,4);s[i]=p+4;p+=4+l;}int rc;unsigned n;memcpy(&rc,p,4);memcpy(&n,p+4,4);char*o=p+8;p+=8+n;
  ftruncate(m,0);lseek(m,0,0);
  pid_t k=vfork();if(!k){if(chdir(s[0]))_exit(99);dup2(nul,0);dup2(m,1);dup2(nul,2);struct rlimit r={c>4?20:1,c>4?20:1};setrlimit(RLIMIT_CPU,&r);struct rlimit z={1<<24,1<<24};setrlimit(RLIMIT_FSIZE,&z);struct rlimit q={700u<<20,700u<<20};if(c<=4)setrlimit(RLIMIT_AS,&q);struct rlimit y={0,0};setrlimit(RLIMIT_CORE,&y);execle(v[1],v[1],s[1],s[2],(char*)0,env);_exit(98);}
  int w;waitpid(k,&w,0);struct stat t;fstat(m,&t);
  int ok=WIFEXITED(w)&&WEXITSTATUS(w)==rc&&t.st_size==n&&(pread(m,buf,n,0)==n)&&!memcmp(buf,o,n);
  if(!ok){bad++;if(c==3)return 1;printf("%s %s [%s] st %x want %d\n",s[0],s[1],s[2],w,rc);}
 }return bad>0;}
