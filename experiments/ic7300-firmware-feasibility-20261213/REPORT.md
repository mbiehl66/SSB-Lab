# IC-7300 firmware feasibility — 2026-12-13

## Decision
Pause all filter optimization until a repeatable DSP deployment and recovery path is established. Research evidence supports feasibility, not a release authorization. No physical radio accessed, no firmware generated or flashed, no changes to main.

## Inputs and blocker
Library metadata identifies 7300_142.zip, ic7300-homebrew-master.zip, IC7300_NR_stage1/2/3.zip. All five raw materialization requests returned "This Project file does not have an authorized raw-byte materialization path." Container /mnt/data was initially empty; git ls-remote failed DNS. Therefore no genuine firmware bytes or earlier disassembly were available to this run. Re-upload original ZIP and stage3 ZIP directly to current chat to resume. No new physical or binary reverse-engineering results claimed.

## Independently reviewed upstream source
jeskko/ic7300-homebrew, master head 84fb65b457f00bddcf5fb3d044e9f29dad3be48b. Relevant files:
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/status.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/firmware-update.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/tools/icom_fw/dsp_chunks.py
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/tools/icom_fw/container.py
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/dsp-protocol.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/civ-dsp-fpga-catalogue.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/hardware-debug-access.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/ic7300-hardware.md
- https://www.icomjapan.com/support/firmware_driver/4102/

Upstream reports main CPU modification accepted and booted through genuine updater in QEMU; no real hardware modified flash test. DSP is behavioral model in emulator, not actual C6745 instruction execution. Upstream pack() explicitly preserves DSP components; no evidence that it already repacks edited DSP Program. Outer checksums are unkeyed MD5 on stored payloads. Separate size table and MD5 per DSP/FPGA component. DSP program is TI AIS boot image. The DSP reprograms its own SPI NOR, IC902 (32 Mbit), under SCIF5 commands; main CPU has separate IC391 (64 Mbit). Main CPU A/B slots not proven fallback, shared boot region; no proof of independent DSP A/B. DSP flash map reported: program starts 0, CPU-writable area 0x28000–0x4ffff, data from 0x50000, FPGA from 0x100000. Preserve calibration/settings; obtain both complete flash backups and validate independent restore before any hardware change. J491 ARM JTAG is candidate, not validated recovery; DSP flash also requires independent access, hardware wiring/power isolation unverified. Stock settings backup is not full flash backup.

NR CI-V 16 40 corresponds to 0x00 bit13; 14 06 maps to 0x4c level command. DSP addresses previously reported are shared control handlers (0x1180a030 mode/reset and 0x118055e0 preset), not demonstrated processing entry. Upstream rates: 96kHz frames, 48kHz CPU-facing payloads, 12kHz demod block cadence, 8kHz recorder/playback; actual NR rate unknown. Do not infer sample rate from recorder.

## Local experiment
python audit_container.py (Python environment, 2026-12-13). Read-only verifier, no actual firmware. Synthetic fixture uses upstream v1.42 documented dimensions:
main offset 0x2c size 2436080; DSP program offset 0x252c2c compressed 97862 decoded 163592; DSP data offset 0x26aa82 compressed 721836 decoded 720648; FPGA offset 0x31ae3e compressed 698201 decoded 859412. Four MD5 trailers. Synthetic bytes are repeated constants, not LZSS or firmware. No flashable artifact created.
Initial test expected 3954089 (upstream repack narrative) and failed: these documented lengths sum to 3954087. Corrected synthetic fixture expectation only. Difference of two bytes between upstream stated total and documented fields unresolved; strict verifier rejects extra bytes until original examined. Neither a real-file failure nor proof of trailer.
Final console:
```
PASS synthetic layout: total 3954087 offsets ['0x2c', '0x252c2c', '0x26aa82', '0x31ae3e']
PASS corruption rejected: main
PASS corruption rejected: dsp_program
PASS corruption rejected: dsp_data
PASS corruption rejected: fpga
PASS four invalid lengths rejected; 9 assertions groups total (synthetic only)
```
No decompression, AIS validation, device signature proof, DSP repack or emulator run in this session.

## Gates
1. Obtain genuine stock bytes and prior stages; validate whole file, each component MD5, decompress and parse AIS, map DSP update component selection and any inner integrity checks. Resolve 2-byte discrepancy against bytes.
2. Establish read-only acquisition and independently validated recovery of both flash chips (including board-specific calibration). Investigate live RAM-only DSP test first if accessible.
3. Develop nonfunctional/receive-only observable minimal DSP test, preserve main/boot/FPGA/data and calibration; verify update selection and transport offline. QEMU main CPU alone cannot prove DSP execution.
4. Physical test only with recovery, isolated RF/receive-only safeguards, and owner participation; demonstrate stock restore.
5. Only then resume NR integration, native sampling rate and weighted WRR comparisons. No WRR scored in this feasibility task.
