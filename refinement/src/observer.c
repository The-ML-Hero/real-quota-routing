#include <bpf/libbpf.h>
#include <bpf/bpf.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <string.h>
struct event {
    uint64_t ns,cgid,quota_ns,period_ns,global_runtime_ns;
    int64_t local_runtime_ns,next_refill_ns;
    uint64_t total_cpu_ns,cycle_cpu_ns;
    uint32_t kind,cpu,blocked,reserved;
};
static volatile sig_atomic_t stop;
static void halt(int sig) { stop=1; }
static uint64_t now(void) { struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec; }
static int consume(void *ctx,void *data,size_t size) {
    if(size!=sizeof(struct event)) return 1;
    struct event *e=data;
    printf("{\"ns\":%llu,\"received_ns\":%llu,\"cgid\":%llu,\"kind\":%u,\"cpu\":%u,\"blocked\":%u,\"quota_ns\":%llu,\"period_ns\":%llu,\"global_runtime_ns\":%llu,\"local_runtime_ns\":%lld,\"next_refill_ns\":%lld,\"total_cpu_ns\":%llu,\"cycle_cpu_ns\":%llu}\n",
      (unsigned long long)e->ns,(unsigned long long)now(),(unsigned long long)e->cgid,e->kind,e->cpu,e->blocked,
      (unsigned long long)e->quota_ns,(unsigned long long)e->period_ns,(unsigned long long)e->global_runtime_ns,
      (long long)e->local_runtime_ns,(long long)e->next_refill_ns,(unsigned long long)e->total_cpu_ns,(unsigned long long)e->cycle_cpu_ns);
    fflush(stdout);return 0;
}
int main(int argc,char **argv) {
    if(argc<3) { fprintf(stderr,"Usage: observer object.bpf.o cgroup-id ...\n");return 2; }
    signal(SIGINT,halt);signal(SIGTERM,halt);
    struct bpf_object *o=bpf_object__open_file(argv[1],NULL);
    if(libbpf_get_error(o)) return 3;
    if(bpf_object__load(o)) { bpf_object__close(o);return 4; }
    char *control_path=NULL;
    int fd=bpf_object__find_map_fd_by_name(o,"targets");
    for(int i=2;i<argc;i++) { if(argv[i][0]=='@') { control_path=argv[i]+1;continue; } uint64_t id=strtoull(argv[i],NULL,10);uint8_t one=1;
        if(bpf_map_update_elem(fd,&id,&one,BPF_ANY)) return 5; }
    struct bpf_link *links[8];int count=0;struct bpf_program *p;
    bpf_object__for_each_program(p,o) {
        struct bpf_link *link=bpf_program__attach(p);
        if(libbpf_get_error(link)) { for(int j=0;j<count;j++) bpf_link__destroy(links[j]);bpf_object__close(o);return 6; }
        links[count++]=link;
    }
    struct ring_buffer *r=ring_buffer__new(bpf_object__find_map_fd_by_name(o,"events"),consume,NULL,NULL);
    if(!r) return 7;
    printf("{\"ready\":true,\"protocol_version\":2,\"received_ns\":%llu}\n",(unsigned long long)now());fflush(stdout);
    uint64_t heartbeat=0;int monitoring=1;
    while(!stop) {
        int result=ring_buffer__poll(r,20); if(result<0&&result!=-4) break;
        uint64_t stamp=now();
        if(control_path) {
            char mode[8]={};FILE *f=fopen(control_path,"r");if(f) { fgets(mode,sizeof(mode),f);fclose(f); }
            if(strncmp(mode,"quit",4)==0) { stop=1;continue; }
            int desired=strncmp(mode,"off",3)!=0;
            if(desired!=monitoring) {
                if(!desired) { for(int j=0;j<count;j++)bpf_link__destroy(links[j]);count=0; }
                else { bpf_object__for_each_program(p,o) { struct bpf_link *link=bpf_program__attach(p);if(libbpf_get_error(link))return 8;links[count++]=link; } }
                monitoring=desired;
            }
        }
        if(stamp-heartbeat>200000000) {
            struct timespec cpu;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&cpu);
            printf("{\"heartbeat\":true,\"received_ns\":%llu,\"process_cpu_ns\":%llu,\"monitoring\":%d}\n",
              (unsigned long long)stamp,(unsigned long long)cpu.tv_sec*1000000000+cpu.tv_nsec,monitoring);
            fflush(stdout);heartbeat=stamp;
        }
    }
    uint32_t zero=0;uint64_t dropped=0;
    bpf_map_lookup_elem(bpf_object__find_map_fd_by_name(o,"drops"),&zero,&dropped);
    fprintf(stderr,"ringbuf_drops=%llu\n",(unsigned long long)dropped);
    ring_buffer__free(r);for(int j=0;j<count;j++) bpf_link__destroy(links[j]);bpf_object__close(o);return 0;
}
