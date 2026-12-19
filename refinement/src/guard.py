"""Avoid false precision in quota-aware placement; compact equivalent service work."""
import statistics


def compact_jobs(jobs):
    # A lane runs continuously until all its already-queued CPU work is done.
    # Internal FIFO completion boundaries do not alter its resource consumption.
    return [[sum(lane)] if lane else [] for lane in jobs]


def guarded_choice(scores,counts,rng,tolerance=.005):
    best=min(scores)
    eligible=[i for i,s in enumerate(scores) if s<=best+tolerance]
    return min(eligible,key=lambda i:(counts[i],rng.random())),eligible


def observed_choice(counts,ewma,history,now,rng):
    estimates=[]
    for i in range(len(counts)):
        recent=[h for h in history[i] if now-h[0]<=.2]
        if recent:
            distance=min(abs(h[1]-(counts[i]+1)) for h in recent)
            estimates.append(statistics.median(h[2] for h in recent if abs(h[1]-(counts[i]+1))==distance))
        else:estimates.append(ewma[i])
    threshold=sorted(counts)[int(.75*(len(counts)-1))]
    cold=[i for i in range(len(counts)) if counts[i]<=threshold]
    return min(cold,key=lambda i:(estimates[i],counts[i],rng.random()))
