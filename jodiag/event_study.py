"""Offline-only event-priority extension for adaptive_study.

Events are measurement changes, not fault codes or verified component faults.
Never request live data. Preserve only observations actually revealed by replay.
"""
from collections import deque
import math

PRE_S=10.
POST_S=20.
BOOST_S=15.
COOLDOWN_S=20.
# Experimental delta thresholds in displayed engineering units.
RULES={"010B":(15.,12.,"pressure_change"),"0105":(4.,15.,"temperature_change")}
PERIODS={
    "pressure_change":{"010D":3,"010C":3,"0104":4,"010B":2,"0111":5,"0105":12},
    "temperature_change":{"010D":4,"010C":4,"0104":8,"010B":8,"0111":10,"0105":3},
}
# Scheduling preference, not a hard sampling or safety guarantee.
AGE_PREFERENCE_S={"010D":10.,"010C":10.,"0104":22.,"010B":22.,"0111":25.,"0105":30.}


class EventPlanner:
    def __init__(self):
        self.history=deque()
        self.previous={}
        self.events=[]
        self.active=None
        self.next_trigger=0.
        self.suppressed=0
        self.age_preferences=0

    def observe(self,cmd,value,started,ended):
        if not (math.isfinite(started) and math.isfinite(ended) and 0<=started<=ended):
            raise ValueError("Invalid observation time")
        if value is not None and (type(value) not in (int,float) or not math.isfinite(value)):
            raise ValueError("Invalid observed value")
        row={"pid":cmd,"requested_s":started,"available_s":ended,"value":value}
        while self.history and self.history[0]["available_s"]<ended-PRE_S:
            self.history.popleft()
        if self.active is not None and ended<=self.active["end_s"]:
            self.active["observations"].append(row)
        old=self.previous.get(cmd)
        if value is None:self.previous.pop(cmd,None)
        else:self.previous[cmd]=(ended,value)
        if cmd in RULES and value is not None and old is not None:
            threshold,age,name=RULES[cmd]
            if 0<ended-old[0]<=age and abs(value-old[1])>=threshold:
                if ended<self.next_trigger:
                    self.suppressed+=1
                else:
                    event={"kind":name,"pid":cmd,"trigger_s":ended,
                           "start_s":max(0.,ended-PRE_S),"end_s":ended+POST_S,
                           "boost_until_s":ended+BOOST_S,"delta":value-old[1],
                           "previous_available_s":old[0],"previous_value":old[1],"trigger_value":value,
                           "observations":[*self.history,row]}
                    self.events.append(event)
                    self.active=event
                    self.next_trigger=ended+POST_S+COOLDOWN_S
        self.history.append(row)

    def priority(self,now,base,context):
        event=self.active
        # A stale or stopped motor context cannot activate an event boost.
        if (event is not None and now<event["boost_until_s"]
                and all(k in context and 0<=now-context[k][0]<=age
                        for k,age in (("010D",10.),("010C",10.),("0105",45.)))
                and context["010C"][1]>0):
            return "event_"+event["kind"],PERIODS[event["kind"]]
        return base,None

    def choose(self,schedule,now,default):
        # Prefer the most overdue channel by normalized age. Retain the
        # scheduler's initial speed check and never issue parallel requests.
        if not schedule.last:return default
        overdue=[k for k,t in schedule.last.items()
                 if k in schedule.active and now-t>=AGE_PREFERENCE_S[k]]
        if not overdue:return default
        cmd=max(overdue,key=lambda k:(now-schedule.last[k])/AGE_PREFERENCE_S[k])
        if cmd!=default[0]:self.age_preferences+=1
        return cmd,min(now,schedule.due(cmd))

    def report(self,end):
        return {"events":[{**e,"post_window_complete":end>=e["end_s"],
                           "pre_window_available_s":e["trigger_s"]-e["observations"][0]["available_s"]}
                          for e in self.events],
                "suppressed_triggers":self.suppressed,
                "age_preference_changes":self.age_preferences,
                "pre_window_s":PRE_S,"post_window_s":POST_S,
                "boost_window_s":BOOST_S,"cooldown_s":COOLDOWN_S}


def synthetic_trace(seconds=900):
    from .adaptive_study import Trace, synthetic_trace as base
    source=base(seconds)
    frames=[]
    for t,values in source.frames:
        row=dict(values)
        # Artificial transients for testing, not actual vehicle behavior.
        if 90<=t%180<112:row["010B"]+=30
        if 240<=t%360<270:row["0105"]+=9
        frames.append((t,row))
    return Trace(frames,"synthetic_event_trace")
