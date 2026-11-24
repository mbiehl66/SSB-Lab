#!/usr/bin/env python3
"""Recompute fallback/deadline totals across server DSP monitor resets."""
import csv, json
from pathlib import Path

ROOT=Path(__file__).parent/'raw'/'mac-full-server'
d=json.loads((ROOT/'summary.json').read_text())

def cumulative_runs(timeline, field):
    total=0; previous=0; epoch=0; events=[]; current=[]
    def close():
        nonlocal current
        if current:
            events.append({'start_seq':current[0][0], 'end_seq':current[-1][0],
                           'samples':sum(v for _,v in current)})
            current=[]
    prior_seq=None
    for p in timeline:
        value=p.get(field)
        if value is None: continue
        seq=int(p['seq']); value=int(value)
        if prior_seq is not None and seq!=prior_seq+1: close()
        if value < previous:
            close(); epoch+=1; increment=value
        else: increment=value-previous
        total+=increment
        if increment>0:current.append((seq,increment))
        else:close()
        previous=value;prior_seq=seq
    close()
    return total,epoch,events

rows=[]
for t in d['trials']:
    mon=t['dry_fallback']['timeline']
    missing,epochs,fallback_runs=cumulative_runs(mon,'missingSamples')
    late,late_epochs,_=cumulative_runs(mon,'latePackets')
    drops,drop_epochs,_=cumulative_runs(mon,'dropoutRuns')
    t['recomputed']={'missing_neural_samples_across_resets':missing,
        'dry_availability_total_ms':round(missing/48,3),
        'late_packets_across_resets':late,'dropout_runs_across_resets':drops,
        'monitor_reset_epochs':epochs,
        'longest_fallback_run_samples':max((r['samples'] for r in fallback_runs),default=0),
        'longest_fallback_run_ms':round(max((r['samples'] for r in fallback_runs),default=0)/48,3),
        'fallback_runs':fallback_runs}
    t['dry_fallback']['missing_neural_samples']=missing
    t['dry_fallback']['missing_neural_ms']=round(missing/48,3)
    t['dry_fallback']['late_packets']=late
    t['dry_fallback']['dropout_runs']=drops
    t['fallback_runs_recomputed']={
        'sample_resolution_ms':round(256/48,4),
        'monitor_counter_reset_epochs':epochs,
        'total_missing_neural_samples':missing,
        'longest_run_ms':t['recomputed']['longest_fallback_run_ms'],
        'runs':fallback_runs}
    t['fallback_runs']=t['fallback_runs_recomputed']
    t['counts']['missed_neural_deadlines_across_resets']=late
    t['counts']['missed_vad_deadlines_total']=t['scheduler'].get('vad_missed',0)+t['scheduler'].get('vad_late',0)+t['scheduler'].get('vad',{}).get('overflows',0)
    rows.append({
      'policy':t['policy'],'capacity':t['queue_capacity'],'stall_ms':t['stall_ms'],'replicate':t['replicate'],
      'actual_stall_ms':round(t['injection_events'][0]['actual_stall_ms'],3) if t['injection_events'] else None,
      'injection_confirmed':t['injection_confirmed'],
      'hard_inference_overflows':t['counts']['inference_hard_overflows'],
      'recovery_faults':t['counts']['recovery_faults'],
      'model_reset_attempts':t['counts']['recovery_attempts_model_resets'],
      'gap_inference_resets':t['counts']['gap_resets'],
      'expired_skipped_inputs':t['counts']['expired_skipped_inputs'],
      'skipped_samples':t['counts']['state_preserving_skipped_samples'],
      'stride_fallbacks':t['counts']['stride_fallbacks'],
      'late_neural_packets':late,'missing_neural_samples':missing,'dry_availability_total_ms':round(missing/48,3),
      'longest_fallback_run_ms':t['recomputed']['longest_fallback_run_ms'],
      'dropout_runs':drops,
      'vad_missed':t['scheduler'].get('vad_missed',0),'vad_late':t['scheduler'].get('vad_late',0),
      'vad_overflows':t['scheduler'].get('vad',{}).get('overflows',0),
      'capture_worker_input_evicted':t['dsp_worker'].get('input_evicted',0),
      'capture_worker_delivery_expired':t['dsp_worker'].get('delivery_expired',0),
      'processed_packet_sequences_missing':len(t['missing_processed_packet_sequences']),
      'radio_receiver_resets':t['counts']['receiver_resets'],
      'alignment_lag_from_expected_ms':t['waveform_vs_baseline']['speech_alignment']['lag_from_expected_ms'],
      'alignment_correlation':t['waveform_vs_baseline']['speech_alignment']['normalized_correlation'],
      'changed_sample_pct':t['waveform_vs_baseline']['changed_sample_pct'],
      'wrr_first_replicate':None,
    })

# Attach matched one-utterance WRR from first replicate outputs.
wrr={r['condition']:r for r in d.get('wrr',{}).get('paired_rows',[])}
for r in rows:
    name=f"{r['policy']}-q{r['capacity']}-{r['stall_ms']}ms"
    q=wrr.get(name)
    if q:r['wrr_first_replicate']=q['score']['WRR_percent'];r['wer_first_replicate']=q['score']['WER_percent']

with (ROOT/'trial-summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

groups={}
for r in rows:
    k=(r['policy'],r['capacity'],r['stall_ms'])
    groups.setdefault(k,[]).append(r)
summary=[]
for (policy,capacity,stall),g in groups.items():
    def stats(key):
        xs=[x[key] for x in g if x[key] is not None]
        return round(sum(xs)/len(xs),3) if xs else None
    summary.append({'policy':policy,'capacity':capacity,'stall_ms':stall,'n':len(g),
        'injections_confirmed':sum(x['injection_confirmed'] for x in g),
        'hard_overflows':sum(x['hard_inference_overflows'] for x in g),
        'model_reset_attempts':sum(x['model_reset_attempts'] for x in g),
        'mean_skipped_inputs':stats('expired_skipped_inputs'),
        'mean_late_neural_packets':stats('late_neural_packets'),
        'mean_dry_availability_ms':stats('dry_availability_total_ms'),
        'mean_longest_fallback_run_ms':stats('longest_fallback_run_ms'),
        'mean_capture_input_evictions':stats('capture_worker_input_evicted'),
        'mean_delivery_expired':stats('capture_worker_delivery_expired'),
        'mean_missing_processed_packet_sequences':stats('processed_packet_sequences_missing'),
        'mean_alignment_lag_ms':stats('alignment_lag_from_expected_ms'),
        'first_rep_wrr':next((x['wrr_first_replicate'] for x in g if x['wrr_first_replicate'] is not None),None),
        'first_rep_wer':next((x['wer_first_replicate'] for x in g if x.get('wer_first_replicate') is not None),None)})
with (ROOT/'policy-summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
(ROOT/'analysis.json').write_text(json.dumps({'trial_count':len(rows),'groups':summary},indent=2)+'\n')
(ROOT/'summary.json').write_text(json.dumps(d,indent=2)+'\n')
print(json.dumps(summary,indent=2))
