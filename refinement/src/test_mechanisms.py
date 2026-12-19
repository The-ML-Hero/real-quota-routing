import unittest
from budget import finish_time,group_estimates,EventFeed
from prequal import Prequal
import time


class BudgetTests(unittest.TestCase):
    def test_shared_budget_not_duplicated_for_siblings(self):
        groups={1:dict(quota=.05,period=.1,remaining=.01,next=.1)}
        # Two simultaneous .01 jobs have only .01 total shared CPU before refill.
        end=finish_time(0,[[.01],[]],[[1],[1]],groups,1,.01)
        self.assertAlmostEqual(end,.105)
        wrong=finish_time(0,[[.01],[]],[[1],[1]],groups,1,.01,ignore_shared=True)
        self.assertAlmostEqual(wrong,.01)
    def test_budget_exhaustion_requires_refill(self):
        groups={1:dict(quota=.05,period=.1,remaining=0,next=.03)}
        self.assertAlmostEqual(finish_time(0,[[]],[[1]],groups,0,.01),.04)
    def test_cannot_reuse_one_budget_for_two_dispatches(self):
        groups={1:dict(quota=.05,period=.1,remaining=.01,next=.1)}
        first=finish_time(0,[[]],[[1]],groups,0,.008)
        second=finish_time(0,[[.008]],[[1]],groups,0,.008)
        self.assertAlmostEqual(first,.008);self.assertAlmostEqual(second,.106)

    def test_parent_and_child_limits_both_apply(self):
        groups={1:dict(quota=.02,period=.1,remaining=.02,next=.1),
                2:dict(quota=.05,period=.1,remaining=.05,next=.1)}
        self.assertAlmostEqual(finish_time(0,[[]],[[1,2]],groups,0,.03),.11)

    def test_unlimited_completion_and_queue_order(self):
        self.assertAlmostEqual(finish_time(4,[[.02,.01],[.5]],[[],[]],{},0,.03),4.06)

    def test_budget_increases_cannot_delay_single_lane(self):
        for remaining in [0,.001,.005,.01,.02]:
            small={1:dict(quota=.025,period=.1,remaining=remaining,next=.1)}
            large={1:dict(quota=.025,period=.1,remaining=remaining+.001,next=.1)}
            self.assertLessEqual(finish_time(0,[[]],[[1]],large,0,.04),
                                 finish_time(0,[[]],[[1]],small,0,.04)+1e-9)

    def test_missing_and_stale_events_cannot_be_used(self):
        cfg={1:dict(quota_ns=50_000_000,period_ns=100_000_000)}
        self.assertIsNone(group_estimates(100_000_000,{},cfg)[0])
        state={1:dict(next_refill_ns=50_000_000,delivered_ns=0,cycle_cpu_ns=0)}
        self.assertIsNone(group_estimates(100_000_000,state,cfg)[0])

    def test_replayed_old_heartbeat_is_not_live(self):
        feed=EventFeed('/not-used');feed.ready=True
        feed.heartbeat=dict(delivered_ns=time.monotonic_ns(),received_ns=0)
        self.assertFalse(feed.alive())


class PrequalTests(unittest.TestCase):
    def test_cold_prefers_latency_even_if_another_cold_has_lower_rif(self):
        p=Prequal(4,seed=7);p.q=1
        p.receive(0,0,.02,1);p.receive(1,1,.005,1)
        selected,_=p.choose(1.01);self.assertEqual(selected,1)
    def test_hot_uses_lowest_rif(self):
        p=Prequal(4,seed=7);p.rifs.extend([0]*100)
        p.receive(0,5,.001,1);p.receive(1,2,.02,1)
        selected,_=p.choose(1.01);self.assertEqual(selected,1)
    def test_expired_pool_falls_back(self):
        p=Prequal(4,seed=7);p.receive(0,0,.01,1);p.receive(1,0,.02,1)
        p.choose(3);self.assertEqual(p.fallbacks,1)


if __name__=='__main__':unittest.main()
