#!/usr/bin/env python3
"""Read-only host interference/fan diagnostics; no process command lines."""
import json
import os
import pathlib
import time

ROOT=pathlib.Path(__file__).resolve().parents[1]


def sample():
    rows={}
    for p in pathlib.Path('/proc').iterdir():
        if not p.name.isdecimal():continue
        try:
            text=(p/'stat').read_text();name=text.split('(',1)[1].rsplit(')',1)[0]
            fields=text.rsplit(') ',1)[1].split()
            rows[int(p.name)]=(name,int(fields[11])+int(fields[12]),int(fields[19]))
        except (OSError,ValueError,IndexError):pass
    return rows


def main():
    os.sched_setaffinity(0,{0,2});before=sample();start=time.monotonic();deadline=start+3600
    with (ROOT/'results/host-diagnostics.jsonl').open('w') as f:
        while time.monotonic()<deadline and not (ROOT/'results/host-monitor-stop').exists():
            time.sleep(2);after=sample();end=time.monotonic();hot=[]
            for pid,(name,ticks,born) in after.items():
                if pid not in before or before[pid][2]!=born:continue
                cores=(ticks-before[pid][1])/os.sysconf('SC_CLK_TCK')/(end-start)
                if cores<.05:continue
                try:group=pathlib.Path(f'/proc/{pid}/cgroup').read_text().strip()
                except OSError:group='exited'
                hot.append(dict(pid=pid,name=name,cores=cores,cgroup=group))
            hardware={}
            for p in list(pathlib.Path('/sys/class/thermal').glob('thermal_zone*/temp'))+list(pathlib.Path('/sys/devices/platform/hp-wmi/hwmon').glob('hwmon*/fan*_input'))+list(pathlib.Path('/sys/devices/platform/hp-wmi/hwmon').glob('hwmon*/pwm1_enable')):
                try:hardware[str(p)]=int(p.read_text())
                except OSError:pass
            row=dict(monotonic_ns=time.monotonic_ns(),interval_seconds=end-start,
                     diagnostic_cpu_seconds=time.process_time(),hardware=hardware,active_processes=sorted(hot,key=lambda r:-r['cores']))
            f.write(json.dumps(row)+'\n');f.flush();before=after;start=end


if __name__=='__main__':main()
