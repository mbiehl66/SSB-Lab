"""Version 2 five-SNR weighted WRR for SSB experiments (percent)."""
import math

WEIGHTS = {-10: .10, -5: .325, 0: .325, 5: .20, 10: .05}


def weighted_summary(rows):
    """Input one pooled row per SNR, with N, S, D, I (counts).
    Optional noise_att_db and speech_att_db must be present for every
    weighted SNR to be aggregated. Other SNRs are separate diagnostics.
    Raises ValueError for duplicate or missing required SNRs.
    """
    selected = {}
    for row in rows:
        snr = float(row["snr"])
        if snr not in WEIGHTS:
            continue
        if snr in selected:
            raise ValueError(f"Duplicate SNR {snr}")
        selected[snr] = row
    if set(selected) != set(WEIGHTS):
        raise ValueError(f"Missing required SNRs: {set(WEIGHTS)-set(selected)}")
    wrr = wer = 0.0
    for snr, w in WEIGHTS.items():
        r = selected[snr]
        n, s, d, i = (int(r[k]) for k in ("N", "S", "D", "I"))
        if n <= 0 or min(s,d,i)<0 or s+d>n:
            raise ValueError(f"Invalid counts at {snr}")
        wrr += w * 100*(n-s-d)/n
        wer += w * 100*(s+d+i)/n
    out = {"weighted_WRR_pct": wrr, "weighted_WER_pct": wer}
    for key in ("noise_att_db", "speech_att_db"):
        if all(selected[x].get(key) not in (None,"") for x in WEIGHTS):
            values = [float(selected[x][key]) for x in WEIGHTS]
            if all(math.isfinite(v) for v in values):
                out["weighted_"+key] = sum(w*v for w,v in zip(WEIGHTS.values(),values))
    return out
