# Phase 18: capture/DSP continuity and bounded transport

2026-11-24. Implementation 2e72a1144a22d40af145cd5ee610dc7238fe45c3; prior hardware source 1f11c758b865778977e4c5eb00f386383c18d006. Corrected original Mac report in 8ccd80b7870e0d6711d4e78c02dfb8376e16f864; raw hardware metrics unchanged.

Previously the callback posted each PCM block through the asyncio event loop, and capture admission, DSP processing and client delivery all used the same freshness limit. A transient delay could unnecessarily reset the entire receiver. This is a demonstrated structural mechanism, not proof of the cause of every Mac scheduling stall.

The new legacy-DSP path sends capture samples directly to a bounded serial DSP owner thread. Raw and processed delivery use separate bounded coalescing mailboxes. DSP input backlog defaults to 80/120 ms, not a fixed buffering delay. Available ordered input advances state within this bound even when its output is stale. Genuine input loss/overflow still resets the receiver; subscriber eviction and transport-only loss do not. Nonlegacy AF/IF retains loop-side DSP. Default transport ages remain 15/50 ms; --transport-age-ms accepts 5–200 ms, recalculates queue capacity; --dsp-backlog-ms controls input age (at least transport age, at most 250 ms). No neural, VAD, suppression or playback buffer target changes. Feature branch only.

Added separate raw handoff, event loop lag, queue wait/start/finish age, lifetime processing maximum, state-only blocks, input/transport/subscriber loss, send duration/timeout and reset counters. Older aggregates retained for compatibility. LatencyWindow sorts outside its producer lock.

## Validation
Linux Python 3.13.5, mock DSP, not actual model or hardware. Old capture/dsp_worker/profiles/metrics source verified against previous Git blobs f7a03653c9675ed9bd4b3eabfa6f9e944fbe24af, a1b8e7344fb772a551533b2056112b76df34195f, fb219bb4e64f1aa7afffa117943c64f8ca23e160 and 3f57515af4059ca912cc6eaaf4666ba5390add94. New core modules and tests verified against local tested hashes. 12 targeted tests passed (6 existing, 6 new); not full model suite nor integrated hardware/browser tests.

27 short runs, 80 blocks each, 256 samples/48 kHz, three repetitions per scenario/policy. Mock computation .3 ms/block except injected 45 ms DSP stall. Loop stall also 45 ms; both use sleep rather than GIL contention. In-process delivery subscribers, no sockets or jitter buffer.

| Scenario | Policy | Processed / sent | Resets | Missing delivered processed blocks | Median run p99 delivery age ms | Maximum age ms |
|---|---|---:|---:|---:|---:|---:|
| Steady | old | 240/240 | 0 | 0 | 1.070 | 2.246 |
| Steady | new 15 | 240/240 | 0 | 0 | .961 | 1.143 |
| Steady | new 50 | 240/240 | 0 | 0 | .995 | 2.476 |
| Loop stall | old | 221/240 | 3 | 19 | 7.567 | 11.276 |
| Loop stall | new 15 | 240/240 | 0 | 21 | 2.472 | 6.164 |
| Loop stall | new 50 | 240/240 | 0 | 0 | 39.299 | 44.008 |
| DSP stall | old | 222/240 | 3 | 21 | 5.074 | 8.710 |
| DSP stall | new 15 | 240/240 | 0 | 21 | 7.163 | 10.823 |
| DSP stall | new 50 | 240/240 | 0 | 0 | 41.378 | 45.333 |

Strict 15 ms removes mock receiver resets but does not eliminate delivery loss. 50 ms eliminates simulated delivery gaps at cost of transient delivery age; not a guarantee of uninterrupted playback. Real neural inference catch-up may overload bounded neural FIFO, and an event-loop stall can still exhaust client-side buffer. Actual hardware and LAN tests remain outstanding. No WRR or physical latency conclusion.

## Reproduce
In a temporary directory, copy benchmark_continuity.py and create old/ containing capture.py, dsp_worker.py, profiles.py, metrics.py from commit 1f11c758b865778977e4c5eb00f386383c18d006 under app/SSB_Speech_Lab_v4_2_0/ssb/radio_server/. Set PYTHONPATH to current app directory and run python benchmark_continuity.py --repeats 3. Targeted tests: python -m unittest discover -s tests -p 'test_radio_server_continuity.py' -v.

## Next hardware validation
Run full trained-checkpoint suite. Repeat 10-minute or longer IF tests with nonzero representative audio throughout, 256/512 blocks, 30/25–35 ms neural buffers, contest transport age 15/30/50 ms and normal 50/80 ms. Poll new stage diagnostics. Test local and LAN/iPad playback concurrently with a slow client and waterfall; controlled stalls; measure actual playback interruptions and neural fallback. Compare quality against the existing aligned activation-based weighted WRR method. No promotion until hardware reliability and intelligibility are validated. Client jitter buffer and short-gap playback recovery are not yet changed.
