#include <tree_sitter/api.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
TSLanguage *tree_sitter_c(void);
static int n=0;
static void w(TSNode x,int parent,const char*f){int me=n++;printf("%u %u %d %d %s %s\n",ts_node_start_byte(x),ts_node_end_byte(x),parent,ts_node_is_named(x),f?f:"-",ts_node_is_named(x)?ts_node_type(x):"anon");
 for(uint32_t i=0;i<ts_node_child_count(x);i++)w(ts_node_child(x,i),me,ts_node_field_name_for_child(x,i));}
int main(int c,char**v){FILE*f=fopen(v[1],"r");static char b[1<<22];size_t l=fread(b,1,sizeof b,f);TSParser*p=ts_parser_new();ts_parser_set_language(p,tree_sitter_c());w(ts_tree_root_node(ts_parser_parse_string(p,0,b,l)),-1,0);}
