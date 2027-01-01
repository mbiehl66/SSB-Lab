"""Offline SSB processing and comparison. The neural stage runs locally if installed."""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import numpy as np
import soundfile as sf
from .broadband_chain import run_chain, validate_chain, STAGE_IDS
from .level_restore import restore_rms
from .dsp import (read_mono, to_rate, impulse_blank, stft_process, bandpass,
                  match_level, write_audio, PROC_FS, time_gate)

@dataclass
class Settings:
    blank_threshold: float = 11.0
    blank_max_ms: float = 2.0
    notch: float = 0.70
    notch_width: float = 8.0
    notch_threshold: float = 14.0
    max_notches: int = 8
    nr: float = 0.40
    nr_method: str = 'spectral'
    chain_order: list | None = None
    chain_enabled: dict | None = None
    chain_strength: dict | None = None
    enable_gate: bool = False
    gate_threshold: float = -34.0
    gate_depth: float = 16.0
    gate_hold: float = 80.0
    gate_release: float = 140.0
    fft: int = 4096
    gain: float = 1.0
    level_match: bool = True
    suppression_level: int = 5
    enable_blanker: bool = True
    enable_notch: bool = True
    enable_nr: bool = True
    enable_bandpass: bool = True
    band_low: float = 250.0
    band_high: float = 2950.0
    band_order: int = 4
    adjacent_enable: bool = False
    adjacent_frequency: float = 3100.0
    adjacent_width: float = 300.0
    notch_manual: bool = False
    notch_frequency: float = 1200.0

    @classmethod
    def from_json(cls, obj):
        if not isinstance(obj, dict):
            raise ValueError('Settings must be a JSON object')
        def numeric(name, lo, hi):
            raw = obj.get(name, getattr(cls(), name))
            if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not np.isfinite(raw):
                raise ValueError(f'Invalid value for {name}')
            val = float(raw)
            if not lo <= val <= hi:
                raise ValueError(f'{name}: allowed range {lo}–{hi}')
            return val
        vals = {
            'blank_threshold': numeric('blank_threshold', 0, 30),
            'blank_max_ms': numeric('blank_max_ms', 0.2, 5),
            'notch': numeric('notch', 0, 1),
            'notch_width': numeric('notch_width', 2, 60),
            'notch_threshold': numeric('notch_threshold', 5, 35),
            'max_notches': int(numeric('max_notches', 0, 16)),
            'nr': numeric('nr', 0, 1),
            'nr_method': obj.get('nr_method', 'spectral'),
            'chain_order': obj.get('chain_order', ['spectral','multi','mask']),
            'chain_enabled': obj.get('chain_enabled', {'spectral':True,'mask':False,'multi':False}),
            'chain_strength': obj.get('chain_strength', {'spectral':0.3,'mask':0.3,'multi':0.3}),
            'enable_gate': obj.get('enable_gate', False),
            'gate_threshold': numeric('gate_threshold', -65, -10),
            'gate_depth': numeric('gate_depth', 0, 40),
            'gate_hold': numeric('gate_hold', 0, 240),
            'gate_release': numeric('gate_release', 20, 400),
            'fft': int(numeric('fft', 2048, 8192)),
            'suppression_level': int(numeric('suppression_level', 1, 10)),
            'gain': numeric('gain', 0.2, 8),
            'level_match': obj.get('level_match', True),
            'enable_blanker': obj.get('enable_blanker', True),
            'enable_notch': obj.get('enable_notch', True),
            'enable_nr': obj.get('enable_nr', True),
            'enable_bandpass': obj.get('enable_bandpass', True),
            'band_low': numeric('band_low', 80, 1800),
            'band_high': numeric('band_high', 1200, 3800),
            'band_order': int(numeric('band_order', 4, 8)),
            'adjacent_enable': obj.get('adjacent_enable', False),
            'adjacent_frequency': numeric('adjacent_frequency', 150, 4200),
            'adjacent_width': numeric('adjacent_width', 60, 800),
            'notch_manual': obj.get('notch_manual', False),
            'notch_frequency': numeric('notch_frequency', 150, 3700),
        }
        if vals['nr_method'] not in ('spectral', 'gate', 'both'):
            raise ValueError('nr_method must be spectral, gate or both')
        if vals['band_order'] not in (4, 8):
            raise ValueError('band_order must be 4 or 8')
        if type(vals['adjacent_enable']) is not bool:
            raise ValueError('adjacent_enable must be true or false')
        if vals['band_high'] - vals['band_low'] < 400:
            raise ValueError('Bandpass upper cutoff must be at least 400 Hz above lower cutoff')
        if type(vals['notch_manual']) is not bool:
            raise ValueError('notch_manual must be true or false')
        if vals['fft'] not in (2048, 4096, 8192):
            raise ValueError('FFT length must be 2048, 4096 or 8192')
        if type(vals['level_match']) is not bool:
            raise ValueError('level_match must be true or false')
        if obj.get('ai', False):
            raise ValueError('Legacy offline DeepFilterNet mode is removed; use RNNoise or DPDFNet-8 in live preview')
        for name in ('enable_blanker','enable_notch','enable_nr','enable_bandpass','enable_gate'):
            if type(vals[name]) is not bool:
                raise ValueError(f'{name} must be true or false')
        validate_chain(vals['chain_order'], vals['chain_enabled'], vals['chain_strength'])
        return cls(**vals)


def run(input_file: Path, target_dir: Path, cfg: Settings, progress=lambda s: None):
    target_dir.mkdir(parents=True, exist_ok=True)
    progress('Reading input audio')
    raw, sr = read_mono(input_file)
    x = to_rate(raw, sr, PROC_FS)
    if len(x) < PROC_FS // 2:
        raise ValueError('Recording must be at least 0.5 seconds long.')
    tracks = []
    measured = []
    def matched(arr):
        # Default is matched-level A/B listening. This can hide a uniform
        # amplitude reduction; users can disable it for an attenuation test.
        if cfg.level_match:
            return restore_rms(arr, x, cfg.gain)[0]
        y = np.asarray(arr, dtype=np.float32) * cfg.gain
        peak = float(np.max(np.abs(y)))
        return np.asarray(y * (0.96 / peak) if peak > 0.96 else y, dtype=np.float32)
    def add(name, filename, array, diagnostic=False):
        a = np.asarray(array, dtype=np.float32)
        write_audio(target_dir / filename, a, PROC_FS)
        if not diagnostic:
            # Level-insensitive waveform change: optimal scalar fit of source
            # to processed; a pure gain adjustment reports zero change.
            denom = float(np.dot(x.astype(np.float64),x.astype(np.float64)))
            fit = float(np.dot(x.astype(np.float64),a.astype(np.float64))) / max(denom, 1e-12)
            resid = a - fit*x
            rms_resid = np.sqrt(np.mean(resid.astype(np.float64)**2))
            rms_x = np.sqrt(np.mean(x.astype(np.float64)**2))
            change = round(float(100*rms_resid/max(rms_x,1e-9)),1)
            gain_db = round(float(20*np.log10(max(np.sqrt(np.mean(a.astype(np.float64)**2)),1e-9)/max(rms_x,1e-9))),1)
        else:
            change,gain_db = None,None
        tracks.append({'name':name, 'file':filename,
                       'change_pct':change, 'gain_db':gain_db,
                       'diagnostic':diagnostic})

    add('Original', '00_original.wav', x)
    # Blank raw AF samples before the IIR speech bandpass, preventing a short
    # high-amplitude impulse from exciting a long filter ring. The downstream
    # notches and broadband stages operate on this same conditioned reference.
    progress('Detecting impulsive noise before the input bandpass')
    blank, nblanks = (impulse_blank(x, PROC_FS, cfg.blank_threshold, cfg.blank_max_ms)
                      if cfg.enable_blanker else (x.copy(), 0))
    add('Impulse blanker', '01_blanker.wav', matched(blank))
    progress('Input bandpass after impulse blanking')
    front = bandpass(blank, PROC_FS, cfg.band_low, cfg.band_high, cfg.band_order) if cfg.enable_bandpass else blank.copy()
    add('Blanker + input bandpass', '00_bandpass.wav', matched(front))
    progress('Tracking narrowband interferers')
    if cfg.notch_manual and cfg.enable_notch:
        from scipy import signal as scipy_signal
        center = min(cfg.notch_frequency, .45 * PROC_FS)
        b, a = scipy_signal.iirnotch(center, center / cfg.notch_width, fs=PROC_FS)
        filtered = scipy_signal.filtfilt(b, a, front).astype(np.float32)
        notched = (front + cfg.notch * (filtered - front)).astype(np.float32)
        diag = {'peak_candidates': 1, 'notch_frames': 0}
    else:
        notched, diag = stft_process(front, PROC_FS, cfg.notch if cfg.enable_notch else 0, 0, cfg.fft,
                                     cfg.notch_threshold, cfg.notch_width, cfg.max_notches)
    # Independent adjacent-channel bandstop; does not replace automatic notches.
    if cfg.adjacent_enable and cfg.enable_notch:
        from scipy import signal as scipy_signal
        bw, center = cfg.adjacent_width, cfg.adjacent_frequency
        b, a = scipy_signal.iirnotch(center, center / bw, fs=PROC_FS)
        adjacent = scipy_signal.sosfiltfilt(scipy_signal.tf2sos(b, a), notched).astype(np.float32)
        notched = (notched + cfg.notch * (adjacent - notched)).astype(np.float32)
    add('Blanker + notches', '02_notches.wav', matched(notched))
    progress('Applying reorderable broadband speech-enhancement chain')
    sequence = cfg.chain_order or ['spectral','multi','mask']
    flags = cfg.chain_enabled or {'spectral': True, 'mask': False, 'multi': False}
    strengths = cfg.chain_strength or {'spectral': cfg.nr, 'mask': .3, 'multi': .3}
    enabled = {k: bool(cfg.enable_nr and flags[k]) for k in STAGE_IDS}
    classic = run_chain(notched, PROC_FS, sequence, enabled, strengths)
    if cfg.enable_nr and cfg.enable_gate:
        classic = time_gate(classic, PROC_FS, cfg.gate_threshold,
                            cfg.gate_depth, cfg.gate_hold, cfg.gate_release)
    processed = matched(classic)
    level_stats = restore_rms(classic, x, cfg.gain)[1] if cfg.level_match else None
    add('All conventional DSP · ordered chain', '03_conventional.wav', processed)
    progress('Generating each broadband algorithm on its own')
    solo = {}
    for name in STAGE_IDS:
        one = run_chain(x, PROC_FS, [name]+[k for k in STAGE_IDS if k!=name],
                        {k:(k==name) for k in STAGE_IDS},strengths)
        solo[name] = one
        add({'spectral':'Spectral ONLY','mask':'Time-frequency mask ONLY',
             'multi':'Multi-frame Wiener ONLY'}[name], '03a_'+name+'_only.wav',matched(one))
    gated_only = (time_gate(x, PROC_FS, cfg.gate_threshold,
                            cfg.gate_depth, cfg.gate_hold, cfg.gate_release)
                  if cfg.enable_nr and cfg.enable_gate else x.copy())
    add('Time gate ONLY', '03b_time_gate_only.wav', matched(gated_only))
    nr_diag={'mean_spectral_gain': None}

    # A diagnostic audition of the waveform components altered by processing.
    # We use matched-level subtraction so simple output gain is not presented
    # as 'noise removed'. Amplify for inspection, not an intelligibility test.
    normalized = match_level(classic, x, 1.0)
    changed = x - normalized
    rms_orig = float(np.sqrt(np.mean(x.astype(np.float64)**2)))
    rms_changed = float(np.sqrt(np.mean(changed.astype(np.float64)**2)))
    if rms_changed > 0.01*rms_orig:
        peak = float(np.max(np.abs(changed)))
        diagnostic = changed * min(20.,0.75/max(peak,1.e-8))
        add('Changes only (amplified diagnostic)', '99_changes_only.wav', diagnostic, diagnostic=True)
    return {'tracks':tracks, 'duration':round(len(raw)/sr,1), 'input_rate':sr,
            'interpolated_impulses':nblanks, 'notch_candidates':diag['peak_candidates'],
            'notch_frames':diag['notch_frames'],
            'mean_spectral_gain':diag.get('mean_spectral_gain',None),
            'level_restoration':level_stats,
            'settings_applied':{'suppression_level':cfg.suppression_level,'blank_threshold':cfg.blank_threshold,'notch':cfg.notch,
                                'noise_reduction':cfg.nr,'nr_method':cfg.nr_method,'chain_order':sequence,'chain_enabled':enabled,'chain_strength':strengths,'enable_gate':cfg.enable_gate,'gate_threshold':cfg.gate_threshold,'gate_depth':cfg.gate_depth,'gate_hold':cfg.gate_hold,'gate_release':cfg.gate_release,'level_match':cfg.level_match,
                                'enable_blanker':cfg.enable_blanker,
                                'enable_notch':cfg.enable_notch,
                                'enable_nr':cfg.enable_nr,
                                'enable_bandpass':cfg.enable_bandpass,},
            'neural_status':'Not requested (offline processing is conventional only)',
            'noise_only_mean_spectral_gain':nr_diag.get('mean_spectral_gain'),
            'note':'Experimental processing; fewer audible noise components do not prove better word intelligibility.'}
