"""Offline-only comparison of channel priorities with unchanged request pause.

A virtual-time model of the existing scheduler including serialized voltage
queries. No serial transport, no hardware requests, no live configuration.
Service times are explicit assumptions; output is not ECU refresh-rate evidence.
"""
import argparse
import json
import math
import statistics
from . import kwp_long_logger as l

PROFILES={
    "baseline":l.profile_periods(l.PREP_PROFILE),
    "dynamics_priority":{"010D":2,"010C":2,"0104":7,"010B":7,"0111":8,"0105":20},
    "temperature_priority":{"010D":4,"010C":4,"0104":8,"010B":8,"0111":10,"0105":3},
}
SCENARIOS=("nominal","variable_latency")


class OfflineSchedule(l.CapacitySchedule):
    """Stable floating-point demand for offline comparisons on Python 3.11+.

    Python's built-in float sum changed in 3.12. A one-ULP difference in
    capacity can change virtual deadlines and later event-window boundaries.
    Keep the real recording scheduler and its policy unchanged.
    """
    def _budget(self):
        demand=math.fsum(1/p for p in self.active.values())
        self.scale=max(1.,self.service_s*demand/l.UTILIZATION)


def model(profile,scenario,seconds=900):
    if profile not in PROFILES or scenario not in SCENARIOS or type(seconds) is not int or not 60<=seconds<=14400:
        raise ValueError("Choose known offline profile, scenario and 60–14400 seconds")
    requested=PROFILES[profile]
    schedule=OfflineSchedule(requested,0.)
    now=0.;next_allowed=l.PREP_PAUSE;next_voltage=l.PREP_VOLTAGE_INTERVAL
    times={k:[] for k in requested}
    requests=0;voltage_checks=0;previous_end=0.;min_pause=None
    while now<seconds:
        cmd,due=schedule.next(now)
        earliest=max(due,next_allowed,now)
        check_voltage=max(next_voltage,next_allowed,now)<=earliest and bool(schedule.last)
        started=max(next_voltage,next_allowed,now) if check_voltage else earliest
        if started>=seconds:break
        gap=started-previous_end
        min_pause=gap if min_pause is None else min(min_pause,gap)
        if check_voltage:
            end=started+.110
            voltage_checks+=1
            next_voltage=end+l.PREP_VOLTAGE_INTERVAL
        else:
            latency=.450 if scenario=="variable_latency" and requests%12==11 else .218
            end=started+latency
            requests+=1
            times[cmd].append(started)
            schedule.observe(cmd,started,latency+l.PREP_PAUSE)
        next_allowed=end+l.PREP_PAUSE
        previous_end=end
        now=end
    channels={}
    for cmd,points in times.items():
        gaps=[b-a for a,b in zip(points,points[1:])]
        channels[cmd]={"desired_period_s":requested[cmd],"samples":len(points),
                       "mean_interval_s":statistics.mean(gaps) if gaps else None,
                       "max_interval_s":max(gaps,default=None)}
    return {"profile":profile,"scenario":scenario,"virtual_seconds":seconds,
            "requests":requests,"voltage_checks":voltage_checks,
            "minimum_observed_pause_s":min_pause,"channels":channels,
            "kind":"simulation","vehicle_requests_sent":0,"road_qualified":False}


def compare(seconds=900):
    return [model(profile,scenario,seconds) for scenario in SCENARIOS for profile in PROFILES]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds",type=int,default=900)
    args=parser.parse_args()
    print(json.dumps(compare(args.seconds),indent=2,allow_nan=False))

if __name__=="__main__":main()
