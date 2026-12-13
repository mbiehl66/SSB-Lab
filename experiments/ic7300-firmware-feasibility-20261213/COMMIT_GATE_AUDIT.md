# Main CPU slot commit audit — 2026-12-13

Scope: one NR algorithm at a time, preserve DSP Data/FPGA/bootloader, paired main/DSP versions, independently recoverable deployment. Full upstream QEMU remains unavailable: qemu-system-arm absent, Unicorn/Capstone absent, direct git ls-remote to github.com failed DNS. Instead performed local original binary control-flow audit and bounded execution of two commit gates. No complete updater or flash execution.

Reproduced using mounted 1.12, 1.40–1.43 ZIPs, verify_stage3.decode, LLVM objdump ARM target on main bodies rebased at 0x20005000. All 20 MD5 checks passed. All five shared bootloader regions [0x2c,0x1002c) have identical SHA256 b2ceddd6d7ead39b7e20645dd1ef168482ba5fcf19b0ed53d47b70fe5628252a. This does not establish what is currently on the physical radio. 1.42/1.43 have the same relevant gate addresses; several called routines relocate (e.g. memcmp and MD5). 

## Control flow evidence
- 0x20025db8 calls 0x20024db8 for the shared 64 KiB boot block. This writer compares each block against XIP flash before erasing/programming (0x20024e80–94), sets changed byte after writes (0x20024ebc–c0).
- 0x20025dc0–cc sets r10=1 if the bootloader writer reports changed. 0x20025dd0–d4 exits on write error. Main body write to inactive slot is 0x20025e08, followed by error check.
- 0x20025e18–38: if r10=1, invokes marker writer 0x20024d60 at 0x20025e2c BEFORE second main MD5 finalization/comparison at 0x20025e40–60. That is an early commit path. If bootloader unchanged, skips early marker. 0x20025e64–6c and 0x20025eec–f0 then invert pending marker state.
- 0x20026090 calls DSP transfer, 0x20026094–a4 records transfer failure and exits loop. 0x200260b8–bc jumps to exit on failure, before reload/late marker.
- 0x200260c0–d8 requests reload at 0x20025288 when component 0 or 2 is selected (DSP Program or FPGA, not DSP Data). 0x200260dc–fc invokes late marker only if pending; then progress completes. Reload call itself is not verified as successful DSP boot or version handshake.
- Marker writer 0x20024d60 erases 64 KiB at flash 0x7f0000 (call 0x20024d9c), programs 16 bytes (0x20024dac). It is not atomic against power loss. Input MD5 is not independent readback of programmed flash.

## Executed tests
commit_gate.py executes actual words in [0x20025e18,0x20025e3c) and [0x200260b8,0x20026108) with a restricted ARM interpreter, injecting bootloader changed, transfer failed, DSP Program selected and FPGA selected booleans. Main MD5 success assumed in middle; latch assigned from static analysis. Marker/reload calls recorded but not executed; other peripheral/memory/stack data simulated, unmapped reads zero. All 16 combinations on each 1.42 and 1.43 pass; 444 instruction steps including conditional skips. 17/16 static machine word assertions (one relocated BLX omitted for 1.43). This validates gate control flow only, not the whole updater. Exact local stdout in commit_gate.log. Run python commit_gate.py /path/to/7300_112.zip /path/to/7300_140.zip /path/to/7300_141.zip /path/to/7300_142.zip /path/to/7300_143.zip with verify_stage3.py alongside.

## Recovery implications
Keep original boot block unchanged and verify against physical dump; avoids early marker path only if installed bytes match. Failure of DSP transfer normally leaves previous main slot selected, but DSP flash may already be partially rewritten. Power failure after successful DSP write and before marker can leave old main paired with new DSP. A/B main slots are not an atomic cross-chip transaction; no DSP fallback established. Independent recovery of both physical chips remains mandatory. Do not emit or flash a candidate before backup/restore path validated. Full QEMU execution can provide main updater integration evidence but cannot prove physical C6745 boot if DSP modeled. Next physical gate: identify IC902 and IC391 board access, obtain full independent readbacks, validate recovery on spare compatible flash. No production software change, no NR change, no WRR experiment.

Upstream cross-reference: https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/firmware-update.md .
