import re
exec(open('../../../tools/dn.py').read().replace("'vendor/decNumber/decNumber.c'","'decNumber.c'").replace("'../tools/","'../../../tools/"))
i=fs.index("    // OK, the digits string is good."); j=fs.index("    // DECDPUN==1") if "    // DECDPUN==1" in fs else fs.index("    up=res;")
fs=fs[:i]+fs[j:].replace('up=res;','up=dn->lsu;')
i=fs.index("    // if not in number (too long)"); j=fs.index("    } while(0);")
fs=fs[:i]+"        decFinalize(dn, set);\n"+fs[j:]
for a in ['  Unit  *res; ','  Unit  resbuff','                                   // [+9','  Unit  *allocres','  Int   residue;','  if (allocres!=NULL)']:
    fs=re.sub(r'^'+re.escape(a)+r'.*\n','',fs,flags=re.M)
fs=fs.replace('decStatus(dn, status, set);','set->status|=status;')
b=fn('static Flag decBiStr(')
fin='''static void decFinalize(decNumber *dn, decContext *set
                        ) {
  if (dn->exponent>set->emax-dn->digits+1) {           // too big
  if (!ISZERO(dn))
   dn->bits=dn->bits|DECINF;      // Value is +/-Infinity
    }
  } // decFinalize

'''
ts=ts.replace('D2U(dn->digits)','dn->digits').replace('MSUDIGITS(dn->digits)','1').replace('DECDPUN-1','0')
o='''#include <stdlib.h>                // for malloc, free, etc.
#include <stdio.h>                 // for printf [if needed]
#include <string.h>                // for strcpy
#include "decNumber.h"             // base number library
#include "decNumberLocal.h"        // decNumber local types, etc.

static Flag        decBiStr(const char *, const char *, const char *);
static void        decFinalize(decNumber *, decContext *);

'''
open('../../../tools/dnout.c','w').write(o+fs+ts+fin+b)
