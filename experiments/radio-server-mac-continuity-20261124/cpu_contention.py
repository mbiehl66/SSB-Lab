#!/usr/bin/env python3
"""Bounded synthetic single-core contention for a documented stress window."""
import argparse,time
p=argparse.ArgumentParser();p.add_argument('--seconds',type=float,default=60);p.add_argument('--duty-cycle',type=float,default=.25);p.add_argument('--period-ms',type=float,default=100);a=p.parse_args()
if not 0<=a.duty_cycle<=1:raise SystemExit('duty-cycle must be 0..1')
end=time.monotonic()+a.seconds; period=a.period_ms/1000; busy=period*a.duty_cycle; cycles=0
while time.monotonic()<end:
 start=time.monotonic(); target=start+busy
 while time.monotonic()<target: cycles+=1
 time.sleep(max(0,period-(time.monotonic()-start)))
print({'elapsed_s':a.seconds,'duty_cycle':a.duty_cycle,'period_ms':a.period_ms,'loop_iterations':cycles})
