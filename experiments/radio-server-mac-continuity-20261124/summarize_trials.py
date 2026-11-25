#!/usr/bin/env python3
"""Flatten preserved per-run state/probe/playback/process records into CSV."""
import csv,json
from pathlib import Path
ROOT=Path(__file__).parent/'runs'
OUT=ROOT.parent/'trial-summary.csv'
rows=[]
for d in sorted(p for p in ROOT.iterdir() if p.is_dir() and (p/'summary.json').exists() and (p/'raw_probe.json').exists()):
 s=json.loads((d/'summary.json').read_text()); f=s.get('final_state',{}); a=f.get('audio',{}); w=a.get('dsp_worker') or {}; legacy=f.get('legacy_dsp') or {}; sched=legacy.get('scheduler') or {}; mon=sched.get('monitor') or {}; nn=sched.get('neural') or {}; vv=sched.get('vad') or {}; pp=legacy.get('output') or {}
 def read(name):
  p=d/name
  return json.loads(p.read_text()) if p.exists() else {}
 playback=read('playback.json'); raw=read('raw_probe.json'); processed=read('processed_probe.json'); cpu=s.get('process_monitor',{}).get('cpu_pct_sampled',{}); mem=s.get('process_monitor',{}).get('rss_sum_kb_sampled',{})
 levels=[]
 p=d/'state.jsonl'
 if p.exists():
  for line in p.read_text().splitlines():
   try: levels.append(json.loads(line)['state']['audio']['input_rms_dbfs']['p50_dbfs'])
   except (KeyError,ValueError,TypeError): pass
 rows.append({
  'run':d.name,'mode':s.get('mode'),'seconds_requested':s.get('requested_seconds'),'block_samples':s.get('block_samples'),'neural_buffer_ms':legacy.get('model',{}).get('buffer_ms'),'transport_age_ms':s.get('transport_age_ms'),'dsp_backlog_ms':s.get('dsp_backlog_ms'),
  'input_rms_state_min_p50_dbfs':min(levels) if levels else None,'input_rms_state_max_p50_dbfs':max(levels) if levels else None,'final_input_rms_p50_dbfs':a.get('input_rms_dbfs',{}).get('p50_dbfs'),'final_input_rms_min_dbfs':a.get('input_rms_dbfs',{}).get('min_dbfs'),'final_input_rms_max_dbfs':a.get('input_rms_dbfs',{}).get('max_dbfs'),'final_input_peak_p50_dbfs':a.get('input_peak_dbfs',{}).get('p50_dbfs'),
  'portaudio_reported_input_latency_ms':a.get('reported_input_latency_ms'),'adc_to_callback_p50_ms':(processed.get('estimated_adc_to_callback_ms') or {}).get('median'),'adc_to_callback_p95_ms':(processed.get('estimated_adc_to_callback_ms') or {}).get('p95'),'adc_to_callback_p99_ms':(processed.get('estimated_adc_to_callback_ms') or {}).get('p99'),'callback_to_processed_p50_ms':(processed.get('callback_to_client_ms') or {}).get('median'),'callback_to_processed_p95_ms':(processed.get('callback_to_client_ms') or {}).get('p95'),'callback_to_processed_p99_ms':(processed.get('callback_to_client_ms') or {}).get('p99'),'adc_to_processed_p99_ms':(processed.get('estimated_adc_to_client_ms') or {}).get('p99'),
  'event_loop_lag_p50_ms':(a.get('event_loop_lag_ms') or {}).get('p50_ms'),'event_loop_lag_p95_ms':(a.get('event_loop_lag_ms') or {}).get('p95_ms'),'event_loop_lag_p99_ms':(a.get('event_loop_lag_ms') or {}).get('p99_ms'),'event_loop_lag_max_ms':a.get('event_loop_max_lag_ms'),'raw_handoff_age_p99_ms':(a.get('raw_handoff_age_ms') or {}).get('p99_ms'),'raw_send_p99_ms':((a.get('send_ms') or {}).get('raw') or {}).get('p99_ms'),'processed_send_p99_ms':((a.get('send_ms') or {}).get('processed') or {}).get('p99_ms'),
  'dsp_processing_p50_ms':(w.get('processing_ms') or {}).get('p50_ms'),'dsp_processing_p95_ms':(w.get('processing_ms') or {}).get('p95_ms'),'dsp_processing_p99_ms':(w.get('processing_ms') or {}).get('p99_ms'),'dsp_processing_max_ms':(w.get('processing_ms') or {}).get('max_ms'),'dsp_queue_wait_p99_ms':(w.get('queue_wait_ms') or {}).get('p99_ms'),'dsp_finish_age_p99_ms':(w.get('finish_age_ms') or {}).get('p99_ms'),'dsp_state_only':w.get('state_only'),'dsp_input_evicted':w.get('input_evicted'),'dsp_input_expired':w.get('input_expired'),'dsp_delivery_expired':w.get('delivery_expired'),'dsp_output_mailbox_evicted':(w.get('output_handoff') or {}).get('evicted'),'dsp_queue_high_water':w.get('queue_high_water'),
  'capture_overflows':a.get('overflows'),'receiver_resets':a.get('receiver_resets'),'input_gap_resets':a.get('input_gap_resets'),'input_missing_packets':a.get('input_missing_packets'),'raw_handoff_evicted':(a.get('raw_handoff') or {}).get('evicted'),'raw_delivery_expired':a.get('raw_delivery_expired'),'client_evictions_raw':(a.get('client_evictions') or {}).get('raw'),'client_evictions_processed':(a.get('client_evictions') or {}).get('processed'),'raw_probe_missing':raw.get('missing_packets'),'processed_probe_missing':processed.get('missing_packets'),
  'neural_late_packets':mon.get('latePackets'),'neural_missing_samples':mon.get('missingSamples'),'neural_dropout_runs':mon.get('dropoutRuns'),'neural_processed_p50_ms':(nn.get('processing_ms') or {}).get('p50_ms'),'neural_processed_p95_ms':(nn.get('processing_ms') or {}).get('p95_ms'),'neural_processed_p99_ms':(nn.get('processing_ms') or {}).get('p99_ms'),'neural_processed_max_ms':(nn.get('processing_ms') or {}).get('max_ms'),'neural_overflows':nn.get('overflows'),'neural_error':nn.get('error'),'vad_missed':sched.get('vad_missed'),'vad_late':sched.get('vad_late'),'vad_discarded':vv.get('discarded'),'vad_processing_p50_ms':(vv.get('processing_ms') or {}).get('p50_ms'),'vad_processing_p95_ms':(vv.get('processing_ms') or {}).get('p95_ms'),'vad_processing_p99_ms':(vv.get('processing_ms') or {}).get('p99_ms'),'vad_processing_max_ms':(vv.get('processing_ms') or {}).get('max_ms'),
  'playback_buffer_ms':playback.get('buffer_ms'),'playback_underruns':playback.get('underruns'),'playback_overruns':playback.get('overruns'),'playback_gaps':playback.get('gaps'),'coreaudio_output_underflows':playback.get('output_underflows'),'reported_output_latency_ms':playback.get('reported_output_latency_ms'),'cpu_p50_pct':cpu.get('median'),'cpu_p99_pct':cpu.get('p99'),'cpu_max_pct':cpu.get('max'),'rss_p50_kb':mem.get('median'),'rss_max_kb':mem.get('max'),'ci_v_connected':(f.get('radio') or {}).get('connected'),'ci_v_hz':(f.get('radio') or {}).get('hz'),'runner_error':s.get('error')})
if rows:
 with OUT.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n'); w.writeheader(); w.writerows(rows)
 print(OUT)
 for r in rows: print(r['run'], 'input',r['input_rms_state_min_p50_dbfs'],r['input_rms_state_max_p50_dbfs'],'late',r['neural_late_packets'],'VAD',r['vad_missed'],r['vad_late'],'playback',r['playback_underruns'],r['playback_overruns'],r['playback_gaps'],'resets',r['receiver_resets'])
