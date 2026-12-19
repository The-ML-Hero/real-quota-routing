#!/usr/bin/env python3
"""Audit raw workload parity and timing before interpreting a quota study."""
import argparse
import collections
import json
import pathlib


def audit(directory):
    directory=pathlib.Path(directory)
    metadata=json.loads((directory/'metadata.json').read_text())
    summaries=json.loads((directory/'summaries.json').read_text())
    errors=[];reference={};total=0;budget_decisions=0;predicted=0
    for s in summaries:
        rows=[json.loads(line) for line in (directory/f"seed{s['seed']}-{s['policy']}-requests.jsonl").read_text().splitlines()]
        total+=len(rows)
        if len(rows)!=s['offered']:errors.append(f"{s['policy']}: summary count differs")
        if sum(r['ok'] for r in rows)!=s['completed']:errors.append(f"{s['policy']}: completion count differs")
        signature=[(r['id'],r['indices'],round(r['intended']-rows[0]['intended'],6)) for r in rows]
        if s['seed'] in reference and signature!=reference[s['seed']]:errors.append(f"seed {s['seed']}: unequal workload")
        reference[s['seed']]=signature
        for r in rows:
            if r['finished']<r['http_start'] or r['http_start']<r['dispatched']:errors.append('invalid request time ordering')
            if s['policy'] not in ['budget','budget_no_shared','budget_compact','budget_guard','budget_guard_no_shared','ready_gate']:continue
            budget_decisions+=1
            d=r['diagnostic']
            if d.get('reason')=='no_enforced_quota':continue
            cutoff=d['observation_cutoff_ns']
            for state in d['observations'].values():
                if state and any(state[k]>cutoff for k in ['ns','received_ns','delivered_ns']):errors.append('future observation')
            if r['scores'] is not None:
                predicted+=1
                if min(r['scores'])<0:errors.append('negative predicted latency')
                tolerance=.005 if s['policy'].startswith('budget_guard') else 0
                if r['scores'][r['replica']]-min(r['scores'])>tolerance+1e-9:errors.append('selected score outside permitted band')
        if metadata['arguments']['layout']!='none':
            throttles=sum(v.get('nr_throttled',0) for v in s['limiting_counter_deltas'].values())
            # Zero throttles is a valid negative control, not proof of a broken setup.
            s['audited_actual_throttles']=throttles
    if metadata['status']!='complete':errors.append('experiment incomplete')
    result=dict(passed=not errors,errors=errors,requests=total,runs=len(summaries),
                budget_decisions=budget_decisions,predicted_decisions=predicted,
                seeds=len(reference),scope=metadata['scope'])
    (directory/'audit.json').write_text(json.dumps(result,indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('directory')
    result=audit(parser.parse_args().directory);print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
