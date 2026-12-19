#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_core_read.h>
#include <bpf/bpf_tracing.h>

struct event {
    __u64 ns, cgid, quota_ns, period_ns, global_runtime_ns;
    __s64 local_runtime_ns, next_refill_ns;
    __u64 total_cpu_ns, cycle_cpu_ns;
    __u32 kind, cpu, blocked, reserved;
};
struct { __uint(type,BPF_MAP_TYPE_HASH); __uint(max_entries,128);
    __type(key,__u64); __type(value,__u8); } targets SEC(".maps");
struct { __uint(type,BPF_MAP_TYPE_RINGBUF); __uint(max_entries,1<<20); } events SEC(".maps");
struct { __uint(type,BPF_MAP_TYPE_ARRAY); __uint(max_entries,1);
    __type(key,__u32); __type(value,__u64); } drops SEC(".maps");

struct cpu_usage { __u64 total, cycle, refill, emitted; };
struct { __uint(type,BPF_MAP_TYPE_HASH); __uint(max_entries,512);
    __type(key,__u64); __type(value,struct cpu_usage); } usage SEC(".maps");
static __always_inline struct cpu_usage *get_usage(__u64 id) {
    struct cpu_usage *u=bpf_map_lookup_elem(&usage,&id);
    if(!u) { struct cpu_usage zero={}; bpf_map_update_elem(&usage,&id,&zero,BPF_NOEXIST);u=bpf_map_lookup_elem(&usage,&id); }
    return u;
}
static __always_inline int emit(struct task_group *tg, struct cfs_rq *rq, __u32 kind) {
    struct cgroup *cg=BPF_CORE_READ(tg,css.cgroup);
    __u64 id=BPF_CORE_READ(cg,kn,id);
    int wanted=0;
    #pragma unroll
    for(int depth=0;depth<12;depth++) {
        if(!cg) break;
        __u64 ancestor=BPF_CORE_READ(cg,kn,id);
        if(bpf_map_lookup_elem(&targets,&ancestor)) { wanted=1;break; }
        cg=BPF_CORE_READ(cg,self.parent,cgroup);
    }
    if(!wanted) return 0;
    struct event *e=bpf_ringbuf_reserve(&events,sizeof(*e),0);
    if(!e) { __u32 zero=0; __u64 *n=bpf_map_lookup_elem(&drops,&zero); if(n) __sync_fetch_and_add(n,1); return 0; }
    __builtin_memset(e,0,sizeof(*e));
    e->ns=bpf_ktime_get_ns(); e->cgid=id;
    struct cpu_usage *u=get_usage(id);
    if(u) {
        if(kind==3) { u->refill=e->ns;u->cycle=0; }
        e->total_cpu_ns=u->total;e->cycle_cpu_ns=u->cycle;
    } e->kind=kind; e->cpu=bpf_get_smp_processor_id();
    e->quota_ns=BPF_CORE_READ(tg,cfs_bandwidth.quota);
    e->period_ns=BPF_CORE_READ(tg,cfs_bandwidth.period);
    e->global_runtime_ns=BPF_CORE_READ(tg,cfs_bandwidth.runtime);
    e->next_refill_ns=BPF_CORE_READ(tg,cfs_bandwidth.period_timer.node.expires);
    if(rq) {
        e->cpu=BPF_CORE_READ(rq,rq,cpu);
        e->blocked=BPF_CORE_READ_BITFIELD_PROBED(rq,throttled);
        e->local_runtime_ns=BPF_CORE_READ(rq,runtime_remaining);
    }
    bpf_ringbuf_submit(e,0); return 0;
}
SEC("fexit/throttle_cfs_rq")
int BPF_PROG(on_throttle,struct cfs_rq *rq) { return emit(BPF_CORE_READ(rq,tg),rq,1); }
SEC("fexit/unthrottle_cfs_rq")
int BPF_PROG(on_unthrottle,struct cfs_rq *rq) { return emit(BPF_CORE_READ(rq,tg),rq,2); }
SEC("fexit/sched_cfs_period_timer")
int BPF_PROG(on_refill,struct hrtimer *timer) {
    struct cfs_bandwidth *b=(void *)timer-bpf_core_field_offset(struct cfs_bandwidth,period_timer);
    struct task_group *tg=(void *)b-bpf_core_field_offset(struct task_group,cfs_bandwidth);
    return emit(tg,0,3);
}

SEC("raw_tp/sched_stat_runtime")
int on_runtime(struct bpf_raw_tracepoint_args *ctx) {
    struct task_struct *task=(void *)ctx->args[0];
    __u64 delta=ctx->args[1];
    struct task_group *tg=BPF_CORE_READ(task,sched_task_group);
    __u64 ids[12]={};int count=0,wanted=0;
    for(int depth=0;depth<12;depth++) {
        if(!tg) break;
        __u64 id=BPF_CORE_READ(tg,css.cgroup,kn,id);
        ids[depth]=id;count=depth+1;
        if(bpf_map_lookup_elem(&targets,&id)) { wanted=1;break; }
        tg=BPF_CORE_READ(tg,parent);
    }
    if(!wanted) return 0;
    __u64 stamp=bpf_ktime_get_ns();
    for(int i=0;i<12;i++) {
        if(i>=count) break;
        __u64 id=ids[i];struct cpu_usage *u=get_usage(id);
        if(!u) continue;
        __sync_fetch_and_add(&u->total,delta);
        __u64 cycle_delta=delta;
        if(u->refill && stamp-u->refill<delta) cycle_delta=stamp-u->refill;
        __sync_fetch_and_add(&u->cycle,cycle_delta);
        if(stamp-u->emitted<5000000) continue;
        u->emitted=stamp;
        struct event *e=bpf_ringbuf_reserve(&events,sizeof(*e),0);
        if(!e) { __u32 z=0;__u64 *n=bpf_map_lookup_elem(&drops,&z);if(n)__sync_fetch_and_add(n,1);continue; }
        __builtin_memset(e,0,sizeof(*e));
        e->ns=stamp;e->cgid=id;e->kind=4;e->cpu=bpf_get_smp_processor_id();
        e->total_cpu_ns=u->total;e->cycle_cpu_ns=u->cycle;
        bpf_ringbuf_submit(e,0);
    }
    return 0;
}

char LICENSE[] SEC("license")="GPL";
