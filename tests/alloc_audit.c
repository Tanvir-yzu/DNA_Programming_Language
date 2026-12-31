/* Test-only Linux linker instrumentation; not part of generated programs. */
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
static void *live[1024];
static size_t allocs, frees;
void *__real_calloc(size_t,size_t);
void __real_free(void *);
void *__wrap_calloc(size_t n,size_t size){
    void *p=__real_calloc(n,size);
    if (!p) return NULL;
    for(size_t i=0;i<1024;i++){
        if(live[i]==p){fputs("duplicate live address\n",stderr);abort();}
    }
    for(size_t i=0;i<1024;i++){
        if(!live[i]){live[i]=p;allocs++;return p;}
    }
    abort();
}
void __wrap_free(void *p){
    for(size_t i=0;i<1024;i++){
        if(live[i]==p && p){live[i]=NULL;frees++;__real_free(p);return;}
    }
    fputs("invalid or duplicate free\n",stderr);abort();
}
static void check(void){
    size_t count=0;
    for(size_t i=0;i<1024;i++)if(live[i])count++;
    fprintf(stderr,"allocations=%zu frees=%zu live=%zu\n",allocs,frees,count);
    if(count || allocs!=frees)abort();
}
__attribute__((constructor)) static void register_check(void){atexit(check);}
