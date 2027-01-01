exec(open('../tools/fix1.py').read().split("sub('src/main.c'")[0])
t=open('src/jv.c').read()
t=t.replace('jv_number_value(jv j)','jv_number_l(jv j)')
open('src/jv.c','w').write(t)
sub('src/jv.h',('jv_number_value','jv_number_l')); sub('src/jv_print.c',('jv_number_value','jv_number_l'))
sub('src/jv_parse.c',('    if (stackpos != 0) {','    if (\n        (stackpos != 0)) {'))
sub('src/jv_dtoa.c',('typedef unsigned ULong;','#define MALLOC malloc\n\n#define Long long\ntypedef unsigned ULong;'),('#include "jv_dtoa.h"\n','#include "jv_dtoa.h"\n'),
('	int i, j, k;\n	int L;\n	U u;\n','	int i, ilim,\n		j, k\n		;\n	Long L;\n	U u;\n'),('	char *s;\n','	char *s, *s0;\n'),
(' *sign, char *rv)',' *sign)'),('	s = rv;\n','			i = 18;\n			ilim = i;\n	s = s0 = alloc(i);\n'),('	*s = 0;\n	*decpt = k + 1;\n	return s;','						--s;\n	*s = 0;\n	*decpt = k + 1;\n	return s0;'),
(' static double\ntens',' static int *\nalloc(int k)\n{\n	int *rv;\n		rv = MALLOC(k);\n	return rv;\n	}\n\n static double\ntens'))
open('src/jv_dtoa.c','a').write('''
 char *
 jvp_dtoa_fmt(char *b, double x)
{
	int i, k;
	char *s;
	int decpt, j, sign;
	char *b0;

	b0 = b;
	s = jvp_dtoa(x, &decpt, &sign);
	if (sign)
		*b++ = '-';
		*b++ = *s++;
			*b++ = '.';
			while((*b = *s++))
				b++;
		*b++ = 'e';
		--decpt;
			*b++ = '+';
		for(j = 2, k = 10; 10*k <= decpt; j++, k *= 10);
		for(;;) {
			i = decpt / k;
			*b++ = i + '0';
			if (--j <= 0)
				break;
			decpt -= i*k;
			decpt *= 10;
			}
		*b = 0;
	return b0;
	}
''')
