#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <linux/bpf.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sched.h>

static uint64_t now(void) { struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec; }
static int mode(const char *path) {
    char text[12]={};FILE *f=fopen(path,"r");if(f){fgets(text,sizeof(text),f);fclose(f);}
    return strncmp(text,"quit",4)==0?-1:strncmp(text,"on",2)==0?1:0;
}
int main(int argc,char **argv) {
    if(argc!=2) { fprintf(stderr,"Usage: observer-stats control-file\n");return 2; }
    cpu_set_t cpus;CPU_ZERO(&cpus);CPU_SET(0,&cpus);CPU_SET(2,&cpus);sched_setaffinity(0,sizeof(cpus),&cpus);
    printf("{\"waiting\":true,\"ns\":%llu}\n",(unsigned long long)now());fflush(stdout);
    uint64_t deadline=now()+1800ULL*1000000000;
    while(mode(argv[1])==0&&now()<deadline)usleep(200000);
    if(mode(argv[1])!=1)return 0;
    int stats=bpf_enable_stats(BPF_STATS_RUN_TIME);
    if(stats<0) { perror("bpf_enable_stats");return 3; }
    const char *names[]={"on_throttle","on_unthrottle","on_refill","on_runtime"};
    int fds[4]={-1,-1,-1,-1};uint32_t ids[4]={},id=0,next=0;
    while(bpf_prog_get_next_id(id,&next)==0) {
        id=next;int fd=bpf_prog_get_fd_by_id(id);if(fd<0)continue;
        struct bpf_prog_info info={};uint32_t length=sizeof(info);
        if(bpf_obj_get_info_by_fd(fd,&info,&length)==0) {
            for(int i=0;i<4;i++)if(strcmp(info.name,names[i])==0) {
                if(fds[i]>=0){fprintf(stderr,"Ambiguous observer program name\n");close(fd);close(stats);return 4;}
                fds[i]=fd;ids[i]=id;fd=-1;break;
            }
        }
        if(fd>=0)close(fd);
    }
    for(int i=0;i<4;i++)if(fds[i]<0){fprintf(stderr,"Observer program missing: %s\n",names[i]);close(stats);return 5;}
    printf("{\"stats_enabled\":true,\"ns\":%llu}\n",(unsigned long long)now());fflush(stdout);
    deadline=now()+60ULL*1000000000;
    do {
        uint64_t stamp=now();
        for(int i=0;i<4;i++) {
            struct bpf_prog_info info={};uint32_t length=sizeof(info);
            if(bpf_obj_get_info_by_fd(fds[i],&info,&length)) {perror("bpf_obj_get_info_by_fd");close(stats);return 6;}
            printf("{\"ns\":%llu,\"id\":%u,\"name\":\"%s\",\"run_time_ns\":%llu,\"run_cnt\":%llu}\n",
                (unsigned long long)stamp,ids[i],names[i],(unsigned long long)info.run_time_ns,(unsigned long long)info.run_cnt);
        }
        fflush(stdout);usleep(100000);
    } while(now()<deadline&&mode(argv[1])!=-1);
    for(int i=0;i<4;i++) { close(fds[i]); }
    close(stats);
    printf("{\"stats_fd_released\":true,\"ns\":%llu}\n",(unsigned long long)now());fflush(stdout);return 0;
}
