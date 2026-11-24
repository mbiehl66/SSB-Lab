#!/usr/bin/env python3
"""Flatten hardware trial JSON into one reviewable CSV row per completed run."""
import argparse
import csv
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def get(obj, *path):
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def row_for(directory):
    summary = load(directory / "summary.json")
    if not summary:
        return None
    history = []
    state_log = directory / "state.jsonl"
    if state_log.exists():
        with state_log.open() as stream:
            for line in stream:
                try:
                    history.append(json.loads(line).get("state", {}))
                except json.JSONDecodeError:
                    continue
    raw = load(directory / "raw_probe.json")
    processed = load(directory / "processed_probe.json")
    playback = load(directory / "playback.json")
    state = summary.get("final_state", {})
    audio = state.get("audio", {})
    worker = audio.get("dsp_worker", {})
    legacy = state.get("legacy_dsp", {}) or {}
    scheduler = legacy.get("scheduler") or {}
    neural = scheduler.get("neural") or {}
    scheduled_vad = scheduler.get("vad") or {}
    vad = legacy.get("vad") or {}
    monitor = legacy.get("monitor") or scheduler.get("monitor") or {}
    cpu = get(summary, "process_monitor", "cpu_pct_sampled") or {}
    rss = get(summary, "process_monitor", "rss_sum_kb_sampled") or {}
    # Some counters are cleared when the DSP pipeline resets after a dropped
    # capture block. Accumulate scheduler-monitor counters by generation so
    # the final post-shutdown state cannot hide earlier fallback intervals.
    monitor_keys = ("latePackets", "lateSamples", "missingSamples", "playedSamples",
                    "dropoutRuns", "receivedPackets", "checked", "missing")
    monitor_totals = {key: 0 for key in monitor_keys}
    monitor_epoch = {key: 0 for key in monitor_keys}
    current_generation = None
    worker_p95_peak = worker_p99_peak = worker_max_peak = None
    neural_p95_peak = neural_p99_peak = neural_max_peak = None
    vad_p95_peak = vad_p99_peak = vad_max_peak = None
    generation_peak = 0
    for sample in history:
        sample_audio = sample.get("audio", {})
        sample_worker = sample_audio.get("dsp_worker") or {}
        sample_legacy = sample.get("legacy_dsp") or {}
        sample_scheduler = sample_legacy.get("scheduler") or {}
        sample_neural = sample_scheduler.get("neural") or {}
        sample_vad = sample_scheduler.get("vad") or sample_legacy.get("vad") or {}
        generation = sample_neural.get("generation", 0)
        generation_peak = max(generation_peak, generation or 0)
        if current_generation is not None and generation != current_generation:
            for key in monitor_keys:
                monitor_totals[key] += monitor_epoch[key]
            monitor_epoch = {key: 0 for key in monitor_keys}
        current_generation = generation
        sample_monitor = sample_scheduler.get("monitor") or sample_legacy.get("monitor") or {}
        for key in monitor_keys:
            value = sample_monitor.get(key)
            if isinstance(value, (int, float)):
                monitor_epoch[key] = max(monitor_epoch[key], value)
        for prefix, metrics, names in (
            ("worker", sample_worker.get("processing_ms") or {}, ("p95_ms", "p99_ms", "max_ms")),
            ("neural", sample_neural.get("processing_ms") or {}, ("p95_ms", "p99_ms", "max_ms")),
            ("vad", sample_vad.get("processing_ms") or {}, ("p95_ms", "p99_ms", "max_ms")),
        ):
            for name in names:
                value = metrics.get(name)
                if not isinstance(value, (int, float)):
                    continue
                slot = f"{prefix}_{name.removesuffix('_ms')}_peak"
                previous = locals().get(slot)
                updated = value if previous is None else max(previous, value)
                if prefix == "worker":
                    if name == "p95_ms": worker_p95_peak = updated
                    elif name == "p99_ms": worker_p99_peak = updated
                    else: worker_max_peak = updated
                elif prefix == "neural":
                    if name == "p95_ms": neural_p95_peak = updated
                    elif name == "p99_ms": neural_p99_peak = updated
                    else: neural_max_peak = updated
                else:
                    if name == "p95_ms": vad_p95_peak = updated
                    elif name == "p99_ms": vad_p99_peak = updated
                    else: vad_max_peak = updated
    for key in monitor_keys:
        monitor_totals[key] += monitor_epoch[key]
    return {
        "name": summary.get("name"),
        "mode": summary.get("mode"),
        "block_samples": summary.get("block_samples"),
        "seconds": summary.get("requested_seconds"),
        "exit_code": summary.get("server_exit"),
        "input_mode": summary.get("input_mode"),
        "callback_ms_p50": get(raw, "estimated_adc_to_callback_ms", "median"),
        "callback_ms_p95": get(raw, "estimated_adc_to_callback_ms", "p95"),
        "callback_ms_p99": get(raw, "estimated_adc_to_callback_ms", "p99"),
        "callback_ms_max": get(raw, "estimated_adc_to_callback_ms", "max"),
        "reported_input_latency_ms": get(state, "audio", "reported_input_latency_ms"),
        "raw_packets": raw.get("packets"),
        "raw_missing_packets": raw.get("missing_packets"),
        "raw_overflow_packets": raw.get("overflow_packets"),
        "processed_packets": processed.get("packets"),
        "processed_missing_packets": processed.get("missing_packets"),
        "capture_overflows": audio.get("overflows"),
        "capture_evictions": audio.get("evictions"),
        "capture_expired": audio.get("expired"),
        "worker_completed": worker.get("completed"),
        "worker_dropped": worker.get("dropped"),
        "worker_p95_ms": get(worker, "processing_ms", "p95_ms"),
        "worker_p99_ms": get(worker, "processing_ms", "p99_ms"),
        "worker_max_ms": get(worker, "processing_ms", "max_ms"),
        "worker_worst_window_p95_ms": worker_p95_peak,
        "worker_worst_window_p99_ms": worker_p99_peak,
        "worker_max_observed_ms": worker_max_peak,
        "neural_submitted": neural.get("submitted"),
        "neural_completed": neural.get("completed"),
        "neural_discarded": neural.get("discarded"),
        "neural_overflows": neural.get("overflows"),
        "neural_p50_ms": get(neural, "processing_ms", "p50_ms"),
        "neural_p95_ms": get(neural, "processing_ms", "p95_ms"),
        "neural_p99_ms": get(neural, "processing_ms", "p99_ms"),
        "neural_max_ms": get(neural, "processing_ms", "max_ms"),
        "neural_worst_window_p95_ms": neural_p95_peak,
        "neural_worst_window_p99_ms": neural_p99_peak,
        "neural_max_observed_ms": neural_max_peak,
        "neural_generations": generation_peak + 1,
        "dpdf_late_packets": monitor_totals["latePackets"],
        "dpdf_late_samples": monitor_totals["lateSamples"],
        "dpdf_missing_samples": monitor_totals["missingSamples"],
        "dpdf_missing_sample_pct": (100 * monitor_totals["missingSamples"] /
                                     monitor_totals["playedSamples"]
                                     if monitor_totals["playedSamples"] else None),
        "dpdf_dropout_runs": monitor_totals["dropoutRuns"],
        "dpdf_played_samples": monitor_totals["playedSamples"],
        "vad_completed": scheduled_vad.get("completed", vad.get("completed")),
        "vad_discarded": scheduled_vad.get("discarded", vad.get("dropped")),
        "vad_missed": scheduler.get("vad_missed"),
        "vad_late": scheduler.get("vad_late"),
        "vad_p95_ms": get(scheduled_vad or vad, "processing_ms", "p95_ms"),
        "vad_worst_window_p95_ms": vad_p95_peak,
        "vad_worst_window_p99_ms": vad_p99_peak,
        "vad_max_observed_ms": vad_max_peak,
        "playback_underruns": playback.get("underruns"),
        "playback_overruns": playback.get("overruns"),
        "playback_gaps": playback.get("gaps"),
        "output_underflows": playback.get("output_underflows"),
        "playback_buffer_ms_final": playback.get("buffer_ms"),
        "reported_output_latency_ms": playback.get("reported_output_latency_ms"),
        "cpu_p95_pct": cpu.get("p95"),
        "cpu_max_pct": cpu.get("max"),
        "rss_p95_sum_kb": rss.get("p95"),
        "rss_max_sum_kb": rss.get("max"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).with_name("runs"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = [r for directory in sorted(args.root.iterdir()) if directory.is_dir()
            if (r := row_for(directory)) is not None]
    if not rows:
        raise SystemExit(f"No completed summaries found under {args.root}")
    output = args.out or args.root.parent / "trial-metrics.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} completed trial rows to {output}")


if __name__ == "__main__":
    main()
