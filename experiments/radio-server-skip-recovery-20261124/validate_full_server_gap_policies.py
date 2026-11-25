#!/usr/bin/env python3
"""Paced recorded LSB IF through Capture, DSPWorker, Pipeline, DPDF and CNN-GRU VAD."""
import argparse
import asyncio
import hashlib
import json
import math
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, correlate, correlation_lags, hilbert, resample_poly, sosfilt

from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.legacy import LegacyPipeline
from ssb.radio_server.profiles import HEADER, PROFILES, RATE
from ssb.radio_server.dpdf import DpdfPackets

SPEECH_START_S = 2.0
SNR_DB = 0
BLOCK = 256
DURATION_S = 8.0
FAULT_CALL_INDEX = 200
REPS = 3
WEIGHTS = {-10: .05, -5: .325, 0: .325, 5: .20, 10: .10}
EVENTS = []
CALLS = 0
EVENT_LOCK = threading.Lock()
ORIGINAL_PROCESS = DpdfPackets.process


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def words(s):
    import re
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", s.lower())


def score(reference, hypothesis):
    a, b = words(reference), words(hypothesis)
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    back = [[None] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(1, len(a) + 1): dp[i][0] = i; back[i][0] = 'D'
    for j in range(1, len(b) + 1): dp[0][j] = j; back[0][j] = 'I'
    for i, x in enumerate(a, 1):
        for j, y in enumerate(b, 1):
            choices = [(dp[i-1][j-1] + (x != y), 'S' if x != y else 'E'),
                       (dp[i-1][j] + 1, 'D'), (dp[i][j-1] + 1, 'I')]
            dp[i][j], back[i][j] = min(choices, key=lambda z: z[0])
    i, j = len(a), len(b); sub = dele = ins = 0
    while i or j:
        op = back[i][j]
        if op == 'S': sub += 1; i -= 1; j -= 1
        elif op == 'D': dele += 1; i -= 1
        elif op == 'I': ins += 1; j -= 1
        else: i -= 1; j -= 1
    return {'words': len(a), 'S': sub, 'D': dele, 'I': ins,
            'WRR_percent': 100 * (len(a)-sub-dele) / max(1, len(a)),
            'WER_percent': 100 * (sub+dele+ins) / max(1, len(a))}


def make_input(flac, transcript_path):
    speech16, sr = sf.read(flac, dtype='float32')
    if sr != 16000 or speech16.ndim != 1:
        raise RuntimeError('Expected mono 16 kHz LibriSpeech FLAC')
    ident = Path(flac).stem
    ref = next(line.split(' ', 1)[1] for line in Path(transcript_path).read_text().splitlines()
               if line.startswith(ident + ' '))
    speech = resample_poly(speech16, 3, 1).astype('<f4')
    band = butter(4, [250, 2700], btype='bandpass', fs=RATE, output='sos')
    speech = sosfilt(band, speech).astype('<f4')
    speech *= .08 / max(float(np.sqrt(np.mean(speech.astype(np.float64)**2))), 1e-8)
    speech_len = len(speech)
    pre = round(SPEECH_START_S * RATE)
    total = round(DURATION_S * RATE)
    if pre + speech_len > total:
        raise RuntimeError('Speech clip longer than fixed recorded trial duration')
    rng = np.random.default_rng(20261124)
    noise = sosfilt(band, rng.normal(size=total)).astype('<f4')
    speech_rms = float(np.sqrt(np.mean(speech.astype(np.float64)**2)))
    noise_window = noise[pre:pre+speech_len]
    noise_rms = float(np.sqrt(np.mean(noise_window.astype(np.float64)**2)))
    noise *= speech_rms * 10 ** (-SNR_DB / 20) / max(noise_rms, 1e-8)
    baseband = noise.copy()
    baseband[pre:pre+speech_len] += speech
    # Form a real 12 kHz LSB IF waveform. Capture performs the production IF
    # FIR, product detector, AF filters, DPDF scheduler, VAD and output stage.
    t = np.arange(total, dtype=np.float64) / RATE
    analytic = hilbert(baseband.astype(np.float64))
    if_pcm = (analytic.real * np.cos(2*np.pi*12000*t) +
              analytic.imag * np.sin(2*np.pi*12000*t)).astype('<f4')
    if_pcm *= .6 / max(float(np.max(np.abs(if_pcm))), 1e-8)
    if len(if_pcm) % BLOCK:
        if_pcm = np.pad(if_pcm, (0, BLOCK-len(if_pcm)%BLOCK))
    refhash = hashlib.sha256(Path(flac).read_bytes()).hexdigest()
    return if_pcm, speech, ref, pre, speech_len, {
        'speech_path': str(flac), 'speech_sha256': refhash,
        'speech_reference': ref, 'speech_samples_48k': speech_len,
        'if_input_sha256': sha256_bytes(if_pcm.tobytes()), 'if_input_samples': len(if_pcm),
        'sample_rate_hz': RATE, 'if_carrier_hz': 12000, 'sideband': 'lsb',
        'target_snr_db': SNR_DB, 'speech_start_sample': pre,
        'input_duration_s': len(if_pcm)/RATE,
    }


def injected_process(self, audio):
    global CALLS, EVENTS
    with EVENT_LOCK:
        index = CALLS
        CALLS += 1
        target = index == FAULT_CALL_INDEX
    if target:
        stall_ms = CURRENT_STALL_MS
        start = time.monotonic_ns()
        time.sleep(stall_ms / 1000)
        with EVENT_LOCK:
            EVENTS.append({'call_index': index, 'intended_stall_ms': stall_ms,
                           'actual_stall_ms': (time.monotonic_ns()-start)/1e6,
                           'input_shape': list(audio.shape)})
    return ORIGINAL_PROCESS(self, audio)


CURRENT_STALL_MS = 80


def policies():
    rows = []
    for stall in (80, 120):
        for policy in ('reset', 'contiguous', 'stride3', 'stride4'):
            for rep in range(1, REPS+1):
                rows.append((policy, 8, stall, rep))
    for stall in (80, 120):
        for rep in range(1, REPS+1):
            rows.append(('stride3', 24, stall, rep))
    return rows


async def trial(if_pcm, cfg_base, policy, capacity, stall_ms, rep, baseline=False):
    global CALLS, EVENTS, CURRENT_STALL_MS
    CALLS = 0; EVENTS = []; CURRENT_STALL_MS = stall_ms
    cfg = dict(cfg_base)
    cfg.update(dpdf_state_queue_packets=capacity, dpdf_gap_policy=policy,
               recover_inference=True)
    if not baseline:
        DpdfPackets.process = injected_process
    else:
        DpdfPackets.process = ORIGINAL_PROCESS
    pipeline = LegacyPipeline(Receiver('if', carrier=12000, side='lsb'), 'dpdfnet', True, cfg)
    pipeline.filters.configure({'bandpass': True, 'low': 250, 'high': 2950,
                                'notch': False, 'frequency': 1000, 'width': 8})
    profile = replace(PROFILES['contest'], block=BLOCK)
    cap = Capture(profile, pipeline)
    cap.running = True
    cap.worker = DSPWorker(cap, 80)
    processed = cap.subscribe(processed=True)
    cap.worker.start()
    output = np.zeros(len(if_pcm), dtype='<f4')
    present = np.zeros(math.ceil(len(if_pcm)/BLOCK), dtype=bool)
    timeline = []
    current_seq = [-1]
    original_packet = cap.process_packet

    def observed_packet(packet):
        result = original_packet(packet)
        state = pipeline.legacy.schedule_state()
        monitor = state.get('monitor') or {}
        current_seq[0] = HEADER.unpack_from(packet)[0]
        timeline.append({'seq': current_seq[0],
                         'missingSamples': monitor.get('missingSamples', 0),
                         'latePackets': monitor.get('latePackets', 0),
                         'dropoutRuns': monitor.get('dropoutRuns', 0),
                         'receivedPackets': monitor.get('receivedPackets', 0),
                         'effective_wet_pct': monitor.get('effective_wet_pct')})
        return result
    cap.process_packet = observed_packet

    async def collector():
        while True:
            item = await processed.get()
            if item is None: return
            packet, _at = item
            seq = HEADER.unpack_from(packet)[0]
            begin = seq * BLOCK
            samples = np.frombuffer(packet, dtype='<f4', offset=HEADER.size)
            end = min(begin+BLOCK, len(output))
            if begin < end:
                output[begin:end] = samples[:end-begin]
                present[seq] = True

    collect_task = asyncio.create_task(collector())
    start = time.monotonic(); next_due = start
    seq = 0
    try:
        for off in range(0, len(if_pcm), BLOCK):
            x = if_pcm[off:off+BLOCK]
            now_ns = time.monotonic_ns()
            packet = HEADER.pack(seq, now_ns, now_ns, 0) + x.astype('<f4', copy=False).tobytes()
            cap.publish(packet, now_ns)
            seq += 1
            next_due += len(x) / RATE
            pause = next_due-time.monotonic()
            if pause > 0: await asyncio.sleep(pause)
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            ws = cap.worker.state()
            ns = pipeline.legacy.schedule_state()['neural']
            complete = (ws['state_processed'] + ws['input_expired'] + ws['input_evicted'] >= seq and
                        ws['queue_depth'] == 0 and ws['output_handoff']['depth'] == 0 and
                        ns['pending'] == 0 and ns['ready'] == 0)
            if complete: break
            await asyncio.sleep(.02)
        await asyncio.sleep(.05)
        await processed.put(None)
        await collect_task
        elapsed = time.monotonic()-start
        worker_state = cap.worker.state()
        neural = pipeline.legacy.schedule_state()
        legacy_monitor = pipeline.legacy.monitor or {}
        scheduler_monitor = neural.get('monitor') or {}
        capture_stats = cap.state()
        return {
            'policy': policy, 'queue_capacity': capacity, 'stall_ms': stall_ms,
            'replicate': rep, 'baseline': baseline, 'injection_events': list(EVENTS),
            'injection_confirmed': baseline or (len(EVENTS)==1 and EVENTS[0]['call_index']==FAULT_CALL_INDEX and
                                                  abs(EVENTS[0]['actual_stall_ms']-stall_ms)<stall_ms*.5),
            'elapsed_s': round(elapsed, 3), 'input_packets': seq,
            'processed_packets': int(present.sum()), 'missing_processed_packet_sequences': np.flatnonzero(~present).tolist(),
            'output_samples': int(present.sum())*BLOCK,
            'input_sample_continuity': {'receiver_resets': capture_stats['receiver_resets'],
                'input_missing_packets': capture_stats['input_missing_packets'],
                'input_overflows': capture_stats['overflows']},
            'dsp_worker': worker_state,
            'scheduler': neural,
            'legacy_monitor': legacy_monitor,
            'dry_fallback': {
                'missing_neural_samples': scheduler_monitor.get('missingSamples', 0),
                'missing_neural_ms': scheduler_monitor.get('missingSamples', 0)/48,
                'late_packets': scheduler_monitor.get('latePackets', 0),
                'dropout_runs': scheduler_monitor.get('dropoutRuns', 0),
                'withheld_neural_results': neural['neural'].get('withheld_results', 0),
                'timeline': timeline,
            },
            'counts': {
                'inference_hard_overflows': neural['neural'].get('overflows', 0),
                'recovery_faults': neural['neural'].get('recovery', {}).get('faults', 0),
                'recovery_attempts_model_resets': neural['neural'].get('recovery', {}).get('attempts', 0),
                'receiver_resets': capture_stats['receiver_resets'],
                'gap_resets': (neural.get('gap') or {}).get('resets', 0),
                'expired_skipped_inputs': neural['neural'].get('skipped_inputs', 0),
                'state_preserving_skipped_samples': (neural.get('gap') or {}).get('skipped_samples', 0),
                'stride_fallbacks': neural['neural'].get('stride_fallbacks', 0),
                'missed_neural_deadlines': scheduler_monitor.get('latePackets', 0),
                'missed_vad_deadlines': neural.get('vad', {}).get('overflows', 0) +
                    neural.get('vad', {}).get('recovery', {}).get('faults', 0),
                'vad_missed': neural.get('vad_missed', 0), 'vad_late': neural.get('vad_late', 0),
                'inference_recovered': neural['neural'].get('recovery', {}).get('recovered', 0),
                'neural_pending': neural['neural'].get('pending', 0),
                'neural_ready': neural['neural'].get('ready', 0),
            },
            'output_pcm_f32': output, 'output_present': present,
        }
    finally:
        DpdfPackets.process = ORIGINAL_PROCESS
        cap.running = False
        await cap.worker.stop()
        pipeline.close()


def monitor_fallback_runs(timeline, block_duration_ms=BLOCK/RATE*1000):
    points = [p for p in timeline if p.get('missingSamples') is not None]
    missing = []
    previous = 0
    for p in points:
        cur = int(p.get('missingSamples') or 0)
        missing.append((p['seq'], max(0, cur-previous)))
        previous = cur
    runs = []; current = []
    for seq, delta in missing:
        if delta > 0:
            if current and seq == current[-1][0]+1: current.append((seq, delta))
            else:
                if current: runs.append(current)
                current = [(seq, delta)]
        elif current:
            runs.append(current); current=[]
    if current:runs.append(current)
    return {'sampled_block_resolution_ms': round(block_duration_ms, 4),
            'runs': [{'start_ms': round(r[0][0]*block_duration_ms,3),
                      'end_ms': round((r[-1][0]+1)*block_duration_ms,3),
                      'duration_ms': round((r[-1][0]-r[0][0]+1)*block_duration_ms,3),
                      'fallback_samples': sum(x[1] for x in r)} for r in runs],
            'longest_run_ms': max((len(r)*block_duration_ms for r in runs), default=0.)}


def alignment(output, speech, speech_start, expected_delay):
    expected = speech_start + expected_delay
    radius = round(.1*RATE)
    left = max(0, expected-radius)
    right = min(len(output), expected+len(speech)+radius)
    segment = output[left:right].astype(np.float64)
    ref = speech.astype(np.float64)
    c = correlate(segment, ref, mode='valid', method='fft')
    lags = correlation_lags(len(segment), len(ref), mode='valid')
    if not len(c): return {'lag_from_expected_ms': None, 'correlation': None}
    k = int(np.argmax(np.abs(c)))
    start = left + int(lags[k])
    obs = output[start:start+len(speech)].astype(np.float64)
    denom = math.sqrt(float(np.dot(obs,obs)*np.dot(ref,ref))+1e-30)
    return {'lag_from_expected_ms': round((start-expected)/48,3),
            'normalized_correlation': round(float(np.dot(obs,ref)/denom),6),
            'expected_delay_ms': round(expected_delay/48,3)}


async def main(args):
    global DpdfPackets, ORIGINAL_PROCESS
    flac = args.speech
    transcript = args.transcript
    if_pcm, speech, ref, speech_start, speech_len, input_info = make_input(flac, transcript)
    model_hash = hashlib.sha256(args.model.read_bytes()).hexdigest()
    vad_hash = hashlib.sha256(args.vad.read_bytes()).hexdigest()
    cfg_base = {'dpdf_path': str(args.model), 'dpdf_profile': 'dpdfnet8',
        'dpdf_packet_ms': 10, 'dpdf_buffer_ms': 30, 'dpdf_lag_samples': 2654,
        'scheduled_neural': True, 'async_tracking': False, 'furnace': False,
        'solar': False, 'auto_notch': False, 'params': {}, 'output': {},
        'vad': {'mode':'cnn_gru','model_path':str(args.vad),'attack_ms':40,'hold_ms':120,
                'release_ms':300,'threshold':.5}, 'vad_control_ms':40,
        'reference_buffer_ms':30, 'recover_inference':True}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/'input-if.wav').write_bytes(b'') if False else None
    sf.write(args.out/'input-if.wav', if_pcm, RATE, subtype='FLOAT')
    input_info.update({'dpdf_sha256':model_hash,'vad_sha256':vad_hash,
        'configuration':cfg_base, 'queue_capacity_baseline':8,
        'fault_call_index':FAULT_CALL_INDEX,'replicates_per_condition':REPS,
        'policies':policies()})
    (args.out/'input.json').write_text(json.dumps(input_info,indent=2)+'\n')
    baseline = await trial(if_pcm, cfg_base, 'reset', 8, 0, 0, baseline=True)
    delay = 2654 + 30*48
    base_alignment = alignment(baseline['output_pcm_f32'], speech, speech_start, delay)
    summary = {'input':input_info,'baseline':{k:v for k,v in baseline.items() if not k.startswith('output_')},
               'baseline_alignment':base_alignment,'trials':[]}
    baseline_output=baseline.pop('output_pcm_f32');baseline.pop('output_present')
    (args.out/'listening').mkdir(exist_ok=True)
    sf.write(args.out/'listening'/'baseline-speech.wav',
             baseline_output[speech_start+delay:speech_start+delay+speech_len],RATE,subtype='FLOAT')
    results=[]
    for policy,capacity,stall,rep in policies():
        row=await trial(if_pcm,cfg_base,policy,capacity,stall,rep)
        if not row['injection_confirmed']:
            raise RuntimeError(f'Intended {stall} ms injection did not occur: {policy}/{capacity}/rep{rep}')
        out=row.pop('output_pcm_f32');present=row.pop('output_present')
        aligned=alignment(out,speech,speech_start,delay)
        compare_len=min(len(out),len(baseline_output));delta=out[:compare_len]-baseline_output[:compare_len]
        row['waveform_vs_baseline']={'rms_difference_dbfs':round(20*math.log10(max(float(np.sqrt(np.mean(delta.astype(np.float64)**2))),1e-8)),3),
             'changed_sample_pct':round(float(np.mean(np.abs(delta)>1e-7))*100,4),
             'max_abs_difference':float(np.max(np.abs(delta))), 'sequence_presence_pct':round(float(present.mean())*100,4),
             'speech_alignment':aligned}
        row['fallback_runs']=monitor_fallback_runs(row['dry_fallback']['timeline'])
        results.append(row)
        if rep==1:
            start=speech_start+delay;end=start+speech_len
            sf.write(args.out/'listening'/f'{policy}-q{capacity}-{stall}ms.wav',out[start:end],RATE,subtype='FLOAT')
        summary['trials']=results
        (args.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(policy,capacity,stall,rep,'inject',row['injection_events'][0]['actual_stall_ms'],
              'overflow',row['counts']['inference_hard_overflows'],'skipped',row['counts']['expired_skipped_inputs'],
              'late',row['counts']['missed_neural_deadlines'],'fallback_ms',row['dry_fallback']['missing_neural_ms'],
              'reset',row['counts']['recovery_attempts_model_resets'],flush=True)
    # One paired, one-utterance 0 dB WRR screen. The waveform excerpt is the
    # complete speech interval after calibrated model+buffer delay.
    sys.path.append(str(args.asr_deps))
    from faster_whisper import WhisperModel
    whisper = WhisperModel(str(args.whisper),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
    wrr=[]
    clips=[('baseline',baseline_output)]
    for row in results:
        if row['replicate']==1:
            name=f"{row['policy']}-q{row['queue_capacity']}-{row['stall_ms']}ms"
            wav=args.out/'listening'/f'{name}.wav'
            heard,_=whisper.transcribe(resample_poly(sf.read(wav,dtype='float32')[0],1,3).astype('float32'),
                  language='en',beam_size=1,temperature=0,vad_filter=False,
                  condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
            hyp=' '.join(s.text.strip() for s in heard)
            wrr.append({'condition':name,'reference':ref,'hypothesis':hyp,'score':score(ref,hyp),
                        'mixture_sha256':input_info['if_input_sha256'],'audio_path':str(wav),
                        'limitations':'One speaker, one 0 dB SNR mixture, descriptive paired WRR only.'})
    baseline_wav=args.out/'listening'/'baseline-speech.wav'
    heard,_=whisper.transcribe(resample_poly(sf.read(baseline_wav,dtype='float32')[0],1,3).astype('float32'),
          language='en',beam_size=1,temperature=0,vad_filter=False,
          condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
    hyp=' '.join(s.text.strip() for s in heard)
    wrr.insert(0,{'condition':'baseline','reference':ref,'hypothesis':hyp,'score':score(ref,hyp),
                  'mixture_sha256':input_info['if_input_sha256'],'audio_path':str(baseline_wav)})
    summary['wrr']={'weights_available_but_not_applied':WEIGHTS,'paired_rows':wrr,
                    'method':'Whisper base.en int8 CPU, beam 1; complete delay-aligned speech segment; one 0 dB mixture and speaker.'}
    summary['limitations']=['One synthetic LSB IF modulation of a recorded LibriSpeech utterance; not live RF.',
        'Full local Capture/DSPWorker/IF demod/AF filter/DPDF/output/VAD server processing, but no HTTP socket, remote client, or speaker playback.',
        'Fallback run boundaries sampled at the 256-sample capture-block resolution; missing-neural sample counts are sample-clock counters with the production 22 ms availability blend.',
        'Listening excerpts are provided for human paired review; no human perceptual rating was collected.',
        'One-utterance WRR is descriptive, not inferential.']
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')


def parse():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--speech',type=Path,required=True)
    p.add_argument('--transcript',type=Path,required=True)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--vad',type=Path,required=True)
    p.add_argument('--whisper',type=Path,required=True)
    p.add_argument('--asr-deps',type=Path,default=Path('/private/tmp/ssb-radio-wrr-deps'))
    p.add_argument('--out',type=Path,required=True)
    return p.parse_args()

if __name__=='__main__':
    asyncio.run(main(parse()))
