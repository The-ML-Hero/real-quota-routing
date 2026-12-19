#include <bpf/btf.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
static void output(void *ctx, const char *fmt, va_list args) { vfprintf(stdout, fmt, args); }
int main(void) {
    struct btf *b=btf__parse("/sys/kernel/btf/vmlinux",NULL);
    if (!b) return 1;
    struct btf_dump *d=btf_dump__new(b,output,NULL,NULL);
    if (!d) return 2;
    puts("#ifndef __VMLINUX_H__\n#define __VMLINUX_H__\n#pragma clang attribute push (__attribute__((preserve_access_index)), apply_to = record)");
    for (unsigned int i=1;i<btf__type_cnt(b);i++) {
        int e=btf_dump__dump_type(d,i);
        if(e) return 3;
    }
    puts("#pragma clang attribute pop\n#endif");
    btf_dump__free(d);btf__free(b);return 0;
}
