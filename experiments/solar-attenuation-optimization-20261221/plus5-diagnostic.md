# Post-hoc +5 dB WRR diagnostic

Re-read archived counts.csv and validation_acoustic.csv. No new ASR or waveform generation. Four val4 speakers, same input SHA256 at +5dB for off/dynamic/K45W12D100/K60W8D100. Counts:
speaker,N,off,dynamic,K45W12,K60W8
121,17,16,14,14,14
237,30,27,28,27,27
5639,24,12,13,9,8
8230,24,23,23,23,23
Total 95 words, 78/78/73/72 hits. Five of six lost hits vs dynamic attributable to 5639. Excluding that speaker as a sensitivity diagnostic only gives dynamic 65/71, K60W8 64/71, off 66/71. Do not exclude from official WRR. Development speakers 61/1284 at +5: K45W12 30/52, K60W8 37/52, not independent confirmation because selected on development and no matched original in this table.

New K60W8 validation mean component acoustic metrics at 0/+5/+10dB: pause 6.346265/6.311776/6.238018dB, speech attenuation 1.060580/.865561/.629742dB, noise attenuation 5.654480/4.529588/3.055938dB, bandpass-reference SI-SDR 2.660082/6.127316/9.145579dB. No acoustic discontinuity at +5 in these aggregates. Actual WRR increases monotonically across these anchors; relative advantage reverses at +5/+10. Plausible speech coloration vs diminishing noise benefit and small sample/ASR sensitivity; cause not established. No basis for a special +5dB rule. Independent speakers and recordings and paired human intelligibility tests needed. No production changes.
