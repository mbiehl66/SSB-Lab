# Offline integration validation 2026-11-25
Source tested: 8aefee32b68be63f9d09dfed7dd2cbab554d96af. Actual generated worklets executed in isolated JavaScript with mock AudioWorkletProcessor ports. Actual UI functions tested with DOM and audio graph doubles (20 checks), not a real browser. Full six-second synthetic input chain uses actual receiver/CF DSP and shared output; neural transport fixture returns attenuated PCM instead of actual DPDF inference. Results below are not ASR or listening-quality results. Found and fixed independent legacy browser output booster and RMS matching stage, preserved legacy digital behavior and isolated gate/volume state. No GitHub Actions triggered. Full application startup, real browser audio device/API, real DPDF transport and LAN synchronization still need a checkout and runtime validation. Container could not resolve github.com; connector provides text but cannot transfer repository checkout. Do not treat these as production end-to-end verification.

```json
[
  {
    "engine": "cf",
    "gate": false,
    "contest": false,
    "bypass": false,
    "speechRms": 0.039278778577587686,
    "quietRms": 0.00004705951540739885,
    "peak": 0.07912439852952957,
    "packets": 0,
    "extraDelayMs": 0
  },
  {
    "engine": "cf",
    "gate": true,
    "contest": false,
    "bypass": false,
    "speechRms": 0.039278778577587686,
    "quietRms": 0.000015040937455476978,
    "peak": 0.07912439852952957,
    "packets": 0,
    "extraDelayMs": 0
  },
  {
    "engine": "cf",
    "speechDeltaDb": 0,
    "quietAttenuationDb": 9.90745090798961
  },
  {
    "engine": "cf",
    "gate": false,
    "contest": true,
    "bypass": true,
    "speechRms": 0.042968051979041105,
    "quietRms": 0.0005415383907157149,
    "peak": 0.08229001611471176,
    "packets": 0,
    "extraDelayMs": 0
  },
  {
    "engine": "cf",
    "gate": true,
    "contest": true,
    "bypass": true,
    "speechRms": 0.042968051979041105,
    "quietRms": 0.0005415383907157149,
    "peak": 0.08229001611471176,
    "packets": 0,
    "extraDelayMs": 0
  },
  {
    "engine": "neural",
    "gate": false,
    "contest": false,
    "bypass": false,
    "speechRms": 0.02255762866643654,
    "quietRms": 0.00028479285089170656,
    "peak": 0.07887867093086243,
    "packets": 300,
    "extraDelayMs": 0
  },
  {
    "engine": "neural",
    "gate": true,
    "contest": false,
    "bypass": false,
    "speechRms": 0.02255762866643654,
    "quietRms": 0.00009133415950038767,
    "peak": 0.07887867093086243,
    "packets": 300,
    "extraDelayMs": 0
  },
  {
    "engine": "neural",
    "speechDeltaDb": 0,
    "quietAttenuationDb": 9.877916930611153
  },
  {
    "engine": "neural",
    "gate": false,
    "contest": true,
    "bypass": true,
    "speechRms": 0.042966911671124645,
    "quietRms": 0.0005424625718296316,
    "peak": 0.08229001611471176,
    "packets": 300,
    "extraDelayMs": 0
  },
  {
    "engine": "neural",
    "gate": true,
    "contest": true,
    "bypass": true,
    "speechRms": 0.042966911671124645,
    "quietRms": 0.0005424625718296316,
    "peak": 0.08229001611471176,
    "packets": 300,
    "extraDelayMs": 0
  }
]
```
