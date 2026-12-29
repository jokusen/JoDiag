import json
from collections import defaultdict
import math
import tempfile
import unittest
from pathlib import Path
from jodiag import kwp_long_logger as l, kwp_live
from jodiag.kwp_lab import frame
from jodiag.simulator import SimTransport


class LongTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"test"
        self.t=[0.]
        self.replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATPC")}
        self.replies.update({"ATI":"ELM327 v2.3","STDI":"vLinker FS r2",
                             "VTVERS":"MIC3322 V2.3.04","ATRV":"14.2V"})
        pids={"010C":"41 0C 0C 80","010D":"41 0D 00","0105":"41 05 5A"}
        mask=sum(1<<(32-int(c[2:],16)) for c in pids)
        self.replies.update({k:frame(v,0x7A) for k,v in pids.items()})
        self.replies["0100"]=frame("41 00 "+mask.to_bytes(4,"big").hex(),0x7A)

    def capture(self,**kw):
        self.a=SimTransport(self.replies)
        def sleep(n):self.t[0]+=n
        return l.capture("SIM","7A",self.p,confirmed=True,seconds=20,kind="simulation",
                         factory=lambda *_:self.a,clock=lambda:self.t[0],sleep=sleep,**kw)

    def test_schedule_and_scope(self):
        r=self.capture()
        self.assertEqual(r["status"],"duration_limit")
        self.assertTrue(r["close_confirmed"])
        self.assertEqual(self.a.commands[-1],"ATPC")
        reads=[c for c in self.a.commands if c.startswith("01")]
        self.assertEqual(reads[:2],["0100","010D"])
        self.assertEqual(set(reads),{"0100","010C","010D","0105"})
        self.assertGreater(reads.count("010C"),reads.count("0105"))
        rows=kwp_live.replay(self.p/"measurements.jsonl")
        self.assertTrue(all(b["elapsed_s"]-a["elapsed_s"]>=.3-1e-8 for a,b in zip(rows,rows[1:])))
        result,_=l.analyze(self.p)
        self.assertEqual(result["requests"],len(reads))
        self.assertEqual(result["kind"],"simulation")

    def test_motion_stops(self):
        self.replies["010D"]=frame("41 0D 01",0x7A)
        self.assertEqual(self.capture()["status"],"motion_detected")
        self.assertNotIn("010C",self.a.commands)

    def test_other_ecu_stops(self):
        self.replies["010D"]=frame("41 0D 00",0x6E)
        self.assertEqual(self.capture()["status"],"communication_stop")
        self.assertEqual(self.a.commands.count("010D"),1)

    def test_unsupported_disables_only_one(self):
        self.replies["0105"]=frame("7F 01 12",0x7A)
        r=self.capture()
        self.assertEqual(r["status"],"duration_limit")
        self.assertEqual(r["disabled"],{"0105":"12"})
        self.assertEqual(self.a.commands.count("0105"),1)
        self.assertGreater(self.a.commands.count("010C"),1)

    def test_no_data_no_retry(self):
        self.replies["010C"]="NO DATA"
        r=self.capture()
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(self.a.commands.count("010C"),1)

    def test_close_failure(self):
        self.replies["ATPC"]="?"
        self.assertEqual(self.capture()["status"],"session_close_unconfirmed")

    def test_voltage_gate(self):
        self.replies["ATRV"]="10.5V"
        self.assertEqual(self.capture()["status"],"adapter_or_voltage_unqualified")
        self.assertNotIn("0100",self.a.commands)

    def test_missing_speed(self):
        self.replies["0100"]=frame("41 00 08 10 00 00",0x7A)
        self.assertEqual(self.capture()["status"],"stationary_speed_unavailable")
        self.assertNotIn("010C",self.a.commands)

    def test_confirmation_and_provenance(self):
        with self.assertRaises(ValueError):
            l.capture("SIM","7A",self.p,factory=lambda *_:self.fail())
        with self.assertRaises(ValueError):
            l.capture("SIM","7A",self.p,confirmed=True,factory=lambda *_:self.fail())
        self.assertFalse(self.p.exists())

    def test_demo(self):
        l.demo(self.p,"6E",12)
        report,series=l.analyze(self.p)
        self.assertEqual(report["kind"],"simulation")
        self.assertEqual(report["target"],"6E")
        self.assertGreater(len(series),0)

    def test_disconnect_and_unconfirmed_close(self):
        self.replies["010C"]=None
        self.replies["ATPC"]=None
        r=self.capture(profile="dynamik")
        self.assertEqual(r["status"],"session_close_unconfirmed")
        self.assertFalse(r["close_confirmed"])
        self.assertTrue(self.a.closed)
        self.assertEqual(self.a.commands[-2:],["010C","ATPC"])
        self.assertEqual(self.a.commands.count("010C"),1)

    def test_interrupting_vehicle_request_preserves_cancelled_recording(self):
        from unittest.mock import patch
        original=l.elm_probe._exchange
        def interrupted(t,cmd,**kw):
            if cmd=="010C":
                t.commands.append(cmd)
                raise KeyboardInterrupt
            return original(t,cmd,**kw)
        with patch.object(l.elm_probe,"_exchange",side_effect=interrupted):
            r=self.capture(profile="dynamik",segmented=True)
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(self.a.commands[-2:],["010C","ATPC"])
        self.assertTrue(self.a.closed)
        rows,_=l.read_measurements(self.p)
        self.assertEqual(r["requests"],len(rows))
        self.assertEqual(rows[-1]["command"],"010C")
        self.assertEqual(rows[-1]["status"],"error")
        self.assertEqual(rows[-1]["error"],"KeyboardInterrupt")
        report,_=l.analyze(self.p)
        self.assertEqual(report["requests"],r["requests"])

    def test_interrupting_discovery_keeps_single_file_replayable(self):
        from unittest.mock import patch
        original=l.elm_probe._exchange
        def interrupted(t,cmd,**kw):
            if cmd=="0100":
                t.commands.append(cmd)
                raise KeyboardInterrupt
            return original(t,cmd,**kw)
        with patch.object(l.elm_probe,"_exchange",side_effect=interrupted):
            r=self.capture()
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(r["requests"],1)
        rows=kwp_live.replay(self.p/"measurements.jsonl")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["error"],"KeyboardInterrupt")
        self.assertEqual(self.a.commands[-2:],["0100","ATPC"])
        l.analyze(self.p)

    def test_interrupting_close_never_claims_confirmed_close(self):
        from unittest.mock import patch
        original=l.elm_probe._exchange
        def interrupted(t,cmd,**kw):
            if cmd=="ATPC":
                t.commands.append(cmd)
                raise KeyboardInterrupt
            return original(t,cmd,**kw)
        with patch.object(l.elm_probe,"_exchange",side_effect=interrupted):
            r=self.capture()
        self.assertEqual(r["status"],"session_close_unconfirmed")
        self.assertFalse(r["close_confirmed"])
        self.assertTrue(self.a.closed)
        self.assertEqual(self.a.commands.count("ATPC"),1)
        l.analyze(self.p)

    def test_timeout_does_not_retry_vehicle_request(self):
        from unittest.mock import patch
        original=l.elm_probe._exchange
        def delayed(t,cmd,**kw):
            if cmd=="010C":
                t.commands.append(cmd)
                raise TimeoutError("simulated missing prompt")
            return original(t,cmd,**kw)
        with patch.object(l.elm_probe,"_exchange",side_effect=delayed):
            r=self.capture(profile="dynamik")
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(self.a.commands[-2:],["010C","ATPC"])
        self.assertTrue(self.a.closed)


class AdaptiveScheduleTests(unittest.TestCase):
    def simulate(self, adaptive, service_times, duration=60):
        # Synthetic clock; no adapter or vehicle. Fixed comparator mirrors v1.
        due=dict.fromkeys(l.PERIODS,0.)
        scheduler=l.CapacitySchedule(l.PERIODS,0.)
        times=defaultdict(list)
        now=l.MIN_PAUSE
        costs=[]
        i=0
        while now<duration:
            if adaptive:
                cmd,deadline=scheduler.next(now)
            else:
                cmd=min(due,key=lambda k:(due[k],list(l.PERIODS).index(k)))
                deadline=due[cmd]
            now=max(now,deadline)
            if now>=duration:break
            cost=service_times[i%len(service_times)]
            times[cmd].append(now)
            costs.append((now,cost))
            if adaptive:
                scheduler.observe(cmd,now,cost)
            else:
                slots=max(1,math.floor((now+cost-l.MIN_PAUSE-due[cmd])/l.PERIODS[cmd])+1)
                due[cmd]+=slots*l.PERIODS[cmd]
            now+=cost
            i+=1
        self.assertTrue(all(b[0]>=a[0]+a[1]-1e-8 for a,b in zip(costs,costs[1:])))
        return times,scheduler

    def test_capacity_budget_prioritizes_fast_channels(self):
        for service in ((.58,),(.7,),(.51,.58,.68,.59),(1.2,)):
            old,_=self.simulate(False,service)
            new,s=self.simulate(True,service)
            self.assertEqual(set(new),set(l.PERIODS))
            self.assertGreater(len(new["010D"]),len(old["010D"]))
            self.assertGreater(len(new["010C"]),len(old["010C"]))
            self.assertLessEqual(sum(map(len,new.values())),sum(map(len,old.values())))
            self.assertLessEqual(sum(1/s.period(k) for k in s.active)*s.service_s,l.UTILIZATION+1e-8)

    def test_slow_reply_immediately_increases_budget(self):
        s=l.CapacitySchedule(l.PERIODS,0)
        first=s.period("010D")
        s.observe("010D",0,1.3)
        slower=s.period("010D")
        self.assertGreater(slower,first)
        s.observe("010C",1.3,.5)
        self.assertGreater(s.period("010D"),first)
        self.assertLess(s.period("010D"),slower)
        self.assertAlmostEqual(s.due("010D"),s.period("010D"))
        before=s.scale
        s.disable("0115")
        self.assertNotIn("0115",s.active)
        self.assertLess(s.scale,before)

    def test_legacy_recording_still_readable(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"old"
            l.demo(p,"7A",12)
            head=json.loads((p/"session.json").read_text())
            head.pop("scheduler")
            (p/"session.json").write_text(json.dumps(head))
            rows=[json.loads(line) for line in (p/"measurements.jsonl").read_text().splitlines()]
            for row in rows:row.pop("effective_period_s",None)
            (p/"measurements.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
            report,series=l.analyze(p)
            self.assertEqual(report["scheduler"],"fixed_v1")
            self.assertEqual(report["requests"],len(rows))
            self.assertTrue(series)

    def test_invalid_new_period_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad"
            l.demo(p,"7A",12)
            rows=[json.loads(line) for line in (p/"measurements.jsonl").read_text().splitlines()]
            rows[1]["effective_period_s"]=0
            (p/"measurements.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
            with self.assertRaises(ValueError):l.analyze(p)

class ProfileTests(unittest.TestCase):
    def test_all_profiles_bound_and_speed(self):
        for key in l.PROFILES:
            plan=l.profile_periods(key)
            self.assertIn("010D",plan)
            self.assertLessEqual(set(plan),set(l.PERIODS))
            self.assertGreater(len(plan),1)
        self.assertEqual(l.profile_periods("gesamt"),l.PERIODS)
        self.assertEqual(set(l.profile_periods("custom",["0114"])),{"010D","0114"})
        for key,custom in [("bad",None),("custom",[]),("custom",["010D"]),("custom",["04"]),("custom",["010C","010C"]),("gesamt",["010C"])]:
            with self.assertRaises(ValueError):l.profile_periods(key,custom)

    def test_profiles_full_simulated_capture(self):
        with tempfile.TemporaryDirectory() as d:
            for profile in l.PROFILE_LABELS:
                p=Path(d)/profile
                custom=["0114","0105"] if profile=="custom" else None
                plan=l.profile_periods(profile,custom)
                result=l.demo(p,"7A",60,profile=profile,custom=custom)
                report,series=l.analyze(p)
                rows=kwp_live.replay(p/"measurements.jsonl")
                self.assertEqual(result["status"],"duration_limit")
                self.assertTrue(result["close_confirmed"])
                self.assertFalse(result["road_qualified"])
                self.assertEqual(report["profile"],profile)
                self.assertEqual(report["kind"],"simulation")
                self.assertEqual(rows[1]["command"],"010D")
                self.assertEqual({r["command"] for r in rows[1:]},set(plan))
                self.assertTrue(all(b["elapsed_s"]-a["response_elapsed_s"]>=l.MIN_PAUSE-1e-8 for a,b in zip(rows,rows[1:])))

    def test_lambda_does_not_poll_unadvertised(self):
        case=LongTests()
        case.setUp()
        try:
            r=case.capture(profile="lambda")
            self.assertEqual(r["status"],"duration_limit")
            self.assertIn("0114",r["unavailable"])
            self.assertNotIn("0114",case.a.commands)
        finally:case.tmp.cleanup()

    def test_profile_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"lambda"
            l.demo(p,"7A",30,profile="lambda")
            scope=json.loads((p/"session.json").read_text())
            scope["profile"]="gesamt"
            (p/"session.json").write_text(json.dumps(scope))
            with self.assertRaises(ValueError):l.analyze(p)

    def test_lambda_prioritization_at_observed_service_cost(self):
        def simulate(profile):
            s=l.CapacitySchedule(l.profile_periods(profile),0.)
            now=l.MIN_PAUSE
            n=defaultdict(int)
            while now<60:
                cmd,due=s.next(now)
                now=max(due,now)
                if now>=60:break
                n[cmd]+=1
                s.observe(cmd,now,.58)
                now+=.58
            return n
        baseline=simulate("gesamt")
        lam=simulate("lambda")
        self.assertGreater(lam["0114"],baseline["0114"])
        self.assertGreater(lam["0115"],baseline["0115"])
        self.assertLessEqual(sum(lam.values()),math.ceil(60/.58))
        print("PROFILE_MODEL",dict(baseline),dict(lam))


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"prep"
        self.t=[0.]
        self.replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATPC")}
        self.replies.update({"ATI":"ELM327 v2.3","STDI":"vLinker FS r2",
                             "VTVERS":"MIC3322 V2.3.04","ATRV":"14.2V"})
        pids={"010D":"41 0D 00","010C":"41 0C 0C 80","0104":"41 04 10",
              "010B":"41 0B 24","0111":"41 11 20","0105":"41 05 5A"}
        self.replies.update({k:frame(v,0x7A) for k,v in pids.items()})
        mask=sum(1<<(32-int(c[2:],16)) for c in pids)
        self.replies["0100"]=frame("41 00 "+mask.to_bytes(4,"big").hex(),0x7A)

    def capture(self,voltage="14.2V",**kwargs):
        case=self
        class Transport(SimTransport):
            def write(self,data):
                cmd=data.decode("ascii").removesuffix("\r")
                if cmd=="ATRV" and "ATRV" in self.commands:
                    self.replies[cmd]=voltage
                return super().write(data)
        self.a=Transport(self.replies)
        def sleep(n):self.t[0]+=n
        return l.capture("SIM","7A",self.p,confirmed=True,seconds=60,kind="simulation",
                         factory=lambda *_:self.a,clock=lambda:self.t[0],sleep=sleep,
                         profile=l.PREP_PROFILE,**kwargs)

    def test_voltage_monitor_and_limits(self):
        r=self.capture()
        self.assertEqual(r["status"],"duration_limit")
        self.assertGreaterEqual(r["voltage_checks"],4)
        self.assertLessEqual(r["requests"],l.PREP_REQUESTS)
        self.assertEqual(r["last_adapter_voltage_v"],14.2)
        self.assertEqual(self.a.commands.count("ATRV"),r["voltage_checks"]+1)
        self.assertFalse(r["road_qualified"])
        report,_=l.analyze(self.p)
        self.assertEqual(report["profile"],l.PREP_PROFILE)
        self.assertTrue(report["result"]["close_confirmed"])

    def test_interrupting_periodic_voltage_check_preserves_cancelled_recording(self):
        from unittest.mock import patch
        original=l.elm_probe._exchange
        def interrupted(t,cmd,**kw):
            if cmd=="ATRV" and "ATRV" in t.commands:
                t.commands.append(cmd)
                raise KeyboardInterrupt
            return original(t,cmd,**kw)
        with patch.object(l.elm_probe,"_exchange",side_effect=interrupted):
            r=self.capture(segmented=True)
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(r["voltage_checks"],1)
        self.assertIsNone(r["last_adapter_voltage_v"])
        self.assertEqual(self.a.commands[-2:],["ATRV","ATPC"])
        checks=[json.loads(line) for line in (self.p/"events.jsonl").read_text().splitlines()]
        observed=[e for e in checks if e["event"]=="voltage_check"]
        self.assertEqual(len(observed),1)
        self.assertFalse(observed[0]["accepted"])
        self.assertEqual(observed[0]["error"],"KeyboardInterrupt")
        l.analyze(self.p)

    def test_voltage_drop_ends_capture(self):
        r=self.capture("10.9V")
        self.assertEqual(r["status"],"adapter_voltage_out_of_range")
        self.assertEqual(r["voltage_checks"],1)
        self.assertEqual(self.a.commands[-2:],["ATRV","ATPC"])
        self.assertTrue(r["close_confirmed"])
        l.analyze(self.p)

    def test_voltage_missing_ends_capture(self):
        r=self.capture(None)
        self.assertEqual(r["status"],"adapter_voltage_unavailable")
        self.assertEqual(self.a.commands[-2:],["ATRV","ATPC"])
        self.assertIsNone(r["last_adapter_voltage_v"])
        l.analyze(self.p)

    def test_candidate_remains_stationary(self):
        self.replies["010D"]=frame("41 0D 01",0x7A)
        r=self.capture()
        self.assertEqual(r["status"],"motion_detected")
        self.assertNotIn("010C",self.a.commands)
        self.assertEqual(r["voltage_checks"],0)
        l.analyze(self.p)

    def test_reject_out_of_scope_before_io(self):
        for target,seconds in (("6E",60),("7A",61)):
            with self.assertRaises(ValueError):
                l.capture("SIM",target,self.p,confirmed=True,seconds=seconds,kind="simulation",
                          factory=lambda *_:self.fail("Unexpected I/O"),profile=l.PREP_PROFILE)
        self.assertFalse(self.p.exists())

    def test_reject_negative_in_candidate_without_retry(self):
        self.replies["010C"]=frame("7F 01 12",0x7A)
        r=self.capture()
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(self.a.commands[-2:],["010C","ATPC"])
        self.assertEqual(r["disabled"],{})
        l.analyze(self.p)
