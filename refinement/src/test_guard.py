import collections
import random
import unittest
from budget import finish_time
from guard import compact_jobs,guarded_choice


class GuardTests(unittest.TestCase):
    def test_compaction_preserves_joint_completion_time(self):
        rng=random.Random(21)
        for shared in [False,True]:
            paths=[[i//2] for i in range(4)] if shared else [[i] for i in range(4)]
            for _ in range(150):
                jobs=[[rng.uniform(.001,.015) for _ in range(rng.randrange(9))] for _ in range(4)]
                groups={g:dict(quota=.05,period=.1,remaining=rng.uniform(.001,.05),next=rng.uniform(.01,.1)) for path in paths for g in path}
                for lane in range(4):
                    cost=rng.uniform(.001,.015)
                    for ablated in [False,True]:
                        exact=finish_time(0,jobs,paths,groups,lane,cost,ignore_shared=ablated)
                        compact=finish_time(0,compact_jobs(jobs),paths,groups,lane,cost,ignore_shared=ablated)
                        self.assertAlmostEqual(exact,compact,places=8)
    def test_small_idle_cost_differences_do_not_concentrate_traffic(self):
        rng=random.Random(1);counts=collections.Counter()
        for _ in range(1000):
            selected,eligible=guarded_choice([.0031,.0032,.0033,.0034],[0]*4,rng)
            counts[selected]+=1;self.assertEqual(len(eligible),4)
        self.assertTrue(all(150<counts[i]<350 for i in range(4)))
    def test_large_predicted_quota_stall_is_excluded(self):
        selected,eligible=guarded_choice([.003,.080,.020,.030],[1,0,0,0],random.Random(2))
        self.assertEqual(selected,0);self.assertEqual(eligible,[0])
    def test_shortest_queue_breaks_uncertain_forecast_ties(self):
        selected,eligible=guarded_choice([.003,.004,.005],[1,0,2],random.Random(2))
        self.assertEqual(selected,1)


if __name__=='__main__':unittest.main()
