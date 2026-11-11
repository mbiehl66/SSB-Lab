# Decode and scoring policy

## Objective

The target is what a listener can understand, not what maximises a metric. WER is
only a stand-in. Two consequences follow.

**Insertions are worse than deletions for a listener.** A dropped word is a gap the
ear papers over; an inserted word is false content the listener tries to decode.
Plain WER counts them equally, so the primary readout here is an
**insertion-weighted WER**

    WER_i2 = 100 · (S + D + 2·I) / N

Plain WER is still reported so numbers stay comparable with earlier work.

**Decoding must not be tuned per method.** Every condition is decoded with the same
settings; otherwise differences measure the decoder, not the denoiser.

## Beam width

Measured on identical confirmation samples (8 per bucket, worst dropped):

| Condition | SNR | beam 1 | beam 2 | beam 3 | beam 5 |
|---|---|---|---|---|---|
| DPDFNet-8 | 0 | 51.0/57.9 | 53.2/59.9 | **50.3/57.4** | 50.9/57.8 |
| DPDFNet-8 | −5 | 78.0/84.7 | 74.6/84.2 | 75.2/84.6 | **72.8/83.3** |
| specbleach | 0 | 61.2/67.6 | **58.3/64.9** | 59.4/66.4 | 60.9/69.8 |
| specbleach | −5 | **86.9/94.4** | 87.8/99.7 | 89.7/103.4 | 102.7/124.8 |
| raw | 0 | 66.3/73.4 | 63.7/72.4 | 63.6/73.0 | **61.6/69.3** |
| raw | −5 | 96.8/101.9 | **90.1/96.2** | 94.4/99.1 | 122.2/159.4 |

Cells are plain / insertion-weighted WER. Summing the weighted column over the
three methods:

| SNR | beam 1 | beam 2 | beam 3 | beam 5 |
|---|---|---|---|---|
| 0 dB | 199.0 | 197.2 | 196.8 | 196.9 |
| −5 dB | 281.0 | **280.1** | 287.1 | 367.5 |
| both | 479.9 | **477.3** | 484.0 | 564.4 |

At 0 dB every beam is within 2.2 points of every other — the differences are
inside bucket noise and carry no signal. At −5 dB beam 5 loses ~87 points to the
others through insertion storms, and beam 2 is marginally the best.

**Decision: beam = 2 at every SNR.** It is equal-best at 0 dB and best at −5 dB.
A per-SNR or per-method beam table was rejected: switching on 0 dB differences of
≤2 points would fit noise, and the one real effect (beam-5 storms below −5 dB) is
already avoided by beam 2 at all levels.

Beam 1 stays as the confirmatory decode (it is the cheap sanity check that a
ranking is not a search artifact); beam 5 is retired from decision-making and
reported only for continuity with the earlier WDSP study.

## Cost of the policy

Measured on the same buckets, the policy costs the cleanest condition a little:
DPDFNet-8 scores 53.2 at 0 dB and 74.6 at -5 dB under beam=2, versus 50.9 and
72.8 under beam=5. That ~2 pp is the price of one setting that does not saturate
on the noisy paths (raw and specbleach lose 15-32 pp to beam-5 insertion storms
at -5 dB). The decoder here is a measuring instrument, not a product setting, so
it is chosen to stay linear across the material being compared.

## Noise-only sanity

A denoiser that mutes speech-free input is suspect regardless of WER. Reported
alongside: attenuation and burstiness on speech-free Gaussian noise.

## Consequences for earlier results

The WDSP study used beam 5, which inflates absolute WER at low SNR. Its
*rankings* were checked at beam 1 and beam 2 and did not change, so the
integration verdict stands; the absolute numbers in that report are beam-5
numbers and are labelled as such.
