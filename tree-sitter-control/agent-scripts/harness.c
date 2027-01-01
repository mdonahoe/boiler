#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int tp_main(int, char**);
static char *slurp(const char *p, size_t *n){FILE*f=fopen(p,"r");if(!f)return 0;fseek(f,0,2);*n=ftell(f);rewind(f);char*b=malloc(*n+1);fread(b,1,*n,f);b[*n]=0;fclose(f);return b;}
/* list: NUL separated path, query ... ; harness gen|check list expected */
int main(int c,char**v){size_t n,en=0;char*l=slurp(v[2],&n);int gen=v[1][0]=='g';char*ex=0;FILE*o=0;
 if(gen)o=fopen(v[3],"w");else ex=slurp(v[3],&en);
 freopen("/dev/null","w",stderr);FILE*real=stdout;char*e=ex;int k=0;
 alarm(gen?60:atoi(v[4]));
 for(char*p=l;p<l+n;k++){char*path=p;p+=strlen(p)+1;char*q=p;p+=strlen(p)+1;
  char*buf=0;size_t bn=0;stdout=open_memstream(&buf,&bn);char*a[]={"x",path,q,0};int r=tp_main(3,a);
  fclose(stdout);stdout=real;
  if(gen){fwrite(&r,4,1,o);fwrite(&bn,8,1,o);fwrite(buf,1,bn,o);}
  else{size_t xn;if(memcmp(e,&r,4)||(memcpy(&xn,e+4,8),xn!=bn)||memcmp(e+12,buf,bn)){printf("%d %s %s\n",k,path,q);fflush(stdout);_exit(1);}e+=12+bn;}
  free(buf);}
 if(gen)fclose(o);_exit(0);}
