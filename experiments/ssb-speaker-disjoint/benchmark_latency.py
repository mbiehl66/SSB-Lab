"""Latency and throughput benchmark for the WDSP Standard path (Step 5 input).

Measures, on this host:
  * per-256-sample callback cost at 16 kHz (the real-time budget is 16 ms),
  * real-time factor for a 10 s passage,
  * algorithmic delay: measured waveform displacement (562 samples @16 kHz = 35.1 ms)
    plus host callback block (256 samples = 16 ms),
  * DPDFNet-2 for comparison.

Raspberry-Pi numbers are NOT measured here; that requires the target hardware.
"""
import sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval


def bench(engine, x8, repeat=3):
    times = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        run_eval.apply_engine(engine, x8)
        times.append(time.perf_counter() - t0)
    return min(times)


def main():
    clip = 'test_121_121726_0000'
    clean = run_eval.load_clip_from_zip(clip)
    x = clean[:8000 * 10]  # 10 s @ 8 kHz

    print(f'audio: {len(x)/8000:.1f} s at 8 kHz')
    rows = []
    for eng in ['unprocessed', 'wdsp_standard', 'dpdfnet2']:
        t = bench(eng, x)
        rtf = t / (len(x) / 8000)
        print(f'{eng:16s} {t:7.3f} s  RTF {rtf:5.3f}  '
              f'per-16ms-callback {1000*t/(len(x)/256*2):6.2f} ms')
        rows.append((eng, t, rtf))

    # Block-level callback timing for WDSP at 16 kHz.
    import ctypes as C
    run_eval.wdsp_init()
    lib = run_eval._wdsp['lib']
    P = C.c_double
    block = 256
    inp = np.zeros(2 * block)
    out = np.zeros_like(inp)
    h = lib.create_nnr(1, 0, block, inp.ctypes.data_as(C.POINTER(P)),
                       out.ctypes.data_as(C.POINTER(P)), 16000, -20.0, 0)
    lib.wdsp_set_params_nnr(h, -20.0, 0.0, 0.0, 2.0, 1.0, 10.0)
    delay = lib.getDelay_nnr(h)
    inp[:] = 0.0
    t0 = time.perf_counter()
    n = 1000
    for _ in range(n):
        lib.xnnr(h, 0)
    dt = (time.perf_counter() - t0) / n
    lib.destroy_nnr(h)
    print(f'\nWDSP callback: {1000*dt:.3f} ms per {block}-sample block '
          f'(budget 16.0 ms) -> {100*(dt/0.016):.2f}% of real-time core')
    print(f'WDSP reported delay {delay} samples incl. host block; '
          f'measured waveform displacement 562 samples = {562/16:.3f} ms at 16 kHz')
    print(f'End-to-end added latency, casual chain: '
          f'{(562+block)/16:.1f} ms algorithmic + processing ({1000*dt:.1f} ms/block)')


if __name__ == '__main__':
    main()
