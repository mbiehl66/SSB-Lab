# Independent flash recovery plan — 2026-12-13

Physical recovery is the next gate. No attached programmer, USB device, or physical radio access in execution environment; flashrom and qemu-system-arm absent. No physical read, erase, write or recovery claimed.

## Hardware evidence
Service manual parts list identifies IC391 EN25Q64-104HIP (8 MiB) and IC902 EN25QH32A-104HIP (4 MiB). Later board variants may substitute EN25QH64A for IC391; inspect actual chip markings and PCB revision. Datasheet ordering codes specify SOP-8 200-mil packages; supply 2.7–3.6 V. Actual physical clearance not checked. Upstream schematic analysis establishes separate dedicated SPI bus from DSP to IC902. Main CPU J491 JTAG is a secondary route, not proven DSP recovery. Sources:
- https://www.manualslib.com/manual/1144592/Icom-Ic-7300.html?page=22
- https://esmt.com.tw/upload/pdf/ESMT/datasheets/EN25QH32A_Ver.C.pdf
- https://www.alldatasheet.fr/html-pdf/458187/EON/EN25Q64-104HIP/3880/58/EN25Q64-104HIP.html
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/ic7300-hardware.md
- https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/hardware-debug-access.md
- https://manpages.debian.org/trixie/flashrom/flashrom.8.en.html
- https://spiflash.readthedocs.io/en/latest/chips/1c7016.html

## Bench procedure, proposed (not executed)
1. Record radio model, PCB revision, installed public component versions, settings backup and chip markings. Photograph IC391/IC902 surroundings. Confirm package clearance and actual voltage.
2. Choose 3.3 V SPI programmer with verified support for actual JEDEC IDs, wide SOP-8 clip/socket as appropriate. Measure VCC and signal levels before attachment. Do not assume an inexpensive programmer's signal levels are safe. Test read/write/erase/verify on spare compatible chip off-board.
3. With radio disconnected from power and external connections, evaluate circuit isolation with qualified electronics assistance. Avoid back-powering other rails or simultaneous drivers. In-circuit access is conditional; if isolation cannot be established, use professionally removed chip in socket. Do not attempt a write to radio during this step.
4. Obtain two independently acquired full reads of each chip (8 MiB and 4 MiB). Record JEDEC ID, status/protection and OTP/security region metadata where supported without altering it. Preserve all unknown/calibration/configuration bytes. Store separate offline copies, hash each, and never use an official update .dat as a raw flash replacement. Two equal reads are necessary, not sufficient.
5. Run validator against corresponding stock release. Check full dump lengths, byte identity and SHA256. Compare shared boot region, both candidate main slots and three DSP regions. Report slot marker without guessing active-slot interpretation. Mismatch requires investigation; do not auto-correct or overwrite. Actual main slots and unknown regions can vary; this is a stock-match diagnostic, not a complete recovery authorization.
6. Verify restoration on spare device using saved images and full independent readback, and confirm recovery access to actual board before any experimental firmware installation. Recovery on spare is not proof of in-circuit recovery. No original chip erase/write merely to test a backup.

## Executed offline experiment
Created recovery_audit.py in container and ran python recovery_audit.py /mnt/data/7300_143.zip --self-test. Actual stock components decoded after four MD5 checks. Synthetic 8 MiB/4 MiB fixtures only: nine tests passed, including alternate slot, wrong size, mismatch, uniform data, three known-region single-byte corruptions and unknown-region change (full hash changes but known regions still match). Console output in recovery_audit.log. Actual validator usage:
python recovery_audit.py 7300_143.zip IC391_read1.bin IC391_read2.bin IC902_read1.bin IC902_read2.bin
Use matching installed reference ZIP, not automatically 1.43. No output firmware or flash writes; no production software changes; no WRR measurement. No actual dump obtained. Cannot authenticate physical independent acquisition, marker semantics, status/OTP, or validate recoverability from duplicate bytes alone. physical_recovery_validated is always false. 
