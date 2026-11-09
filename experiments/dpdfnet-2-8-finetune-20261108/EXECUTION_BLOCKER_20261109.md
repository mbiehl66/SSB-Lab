# DPDFNet-2/8 8-kHz training execution audit — 2026-11-09

## Outcome
**0 optimizer steps executed. No training run started and no fine-tuned model exists.** Do not claim the 1000-step milestone has been reached.

## Local execution checks
- The uploaded v4 training kit was extracted and `python -m pytest -q tests` returned **38 passed**.
- This runtime has Python 3.13.5, CPU-only PyTorch 2.10.0, five logical cores, about 5.8 GiB RAM and no CUDA GPU.
- Only the supplied stock `dpdfnet2_8khz(1).onnx` is mounted; no trainable DPDFNet 8-kHz `.pth` models or checked-out CEVA PyTorch source are present.
- Outbound network is unavailable: `curl` cannot resolve `huggingface.co` or `github.com`; no way to download model weights or source in this execution container.
- The publicly accessible publisher checkpoint listing inspected on 2026-11-09 at https://huggingface.co/Ceva-IP/DPDFNet/tree/1a80d48e150711322f84cb9d4c91b3520045cf64/checkpoints lists only `baseline.pth`, `dpdfnet2.pth`, `dpdfnet4.pth`, `dpdfnet8.pth` (16 kHz), and `dpdfnet2_48khz_hr.pth`. Neither `dpdfnet2_8khz.pth` nor `dpdfnet8_8khz.pth` appears in that inspected revision. Current distribution must be verified before assuming those links exist.
- DPDFNet-2 stock ONNX is an inference graph and is **not** a drop-in PyTorch checkpoint. We must not confuse the 16-kHz `dpdfnet2.pth` and `dpdfnet8.pth` with the requested 8-kHz architectures.

## Prespecified training evaluation retained
Five SNR anchors -10 / -5 / 0 / +5 / +10 dB; WRR weights 0.05 / 0.35 / 0.35 / 0.20 / 0.05. **Primary checkpoint selection metric is held-out weighted WRR**, with WER and insertions reported alongside. SNR-dependent suppression ceilings, 40 speaker-disjoint validation and 40 independent final-test clips are already packaged in the v4 kit; these are not new training results.

## Remaining execution prerequisites
Obtain verified *8-kHz* PyTorch pretrained weights for both variants (from model authors, a separate release, or a validated ONNX-weight recovery process), and run on a network-enabled environment with compatible model source. Validate weights/key shapes before allowing optimizer steps. Preserve existing model 05 and stock ONNX; do not overwrite either. No unsupported claims of convergence or improvement.
