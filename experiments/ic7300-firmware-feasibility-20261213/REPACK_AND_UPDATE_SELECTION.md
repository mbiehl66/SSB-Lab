# DSP repack and update-selection investigation — 2026-12-13

## Measured offline results
Source: user-supplied original 7300_142.zip, verified firmware SHA256 in STAGE3_VERIFICATION.md. Python tests executed locally. No output .dat, no modified executable code, no physical operation. No WRR evaluation (deployment-only experiment).

The post-AIS region is exactly 29,312 bytes of 0xFF, then ASCII 31101070 (8 bytes). AIS script ends 0x20c80, entry 0x118177a0. 134,152 bytes actually loaded across seven sections. Padding is a flash capacity observation, NOT evidence of available runtime DSP RAM. The version tag and partition boundary must be preserved. TI SPRABB1C section 4.8 identifies opcode 0x58535963 as Sequential Read Enable, no arguments; sections 4.3–4.6 describe CRC and Jump & Close. No CRC enable/validate opcodes in the actual script. Application-specific integrity logic remains unverified. Source https://www.ti.com/lit/an/sprabb1c/sprabb1c.pdf

Repack_test.py: original compressed streams reassembled byte-exact; independent greedy LZSS re-encoding gives 97,927 bytes (original 97,862), total 3,954,154; decoded DSP exactly stock. A one-byte change in flash padding gives 97,930 compressed / 3,954,157 total; decoded difference exactly one byte; all loaded sections and version tag unchanged. Main, DSP Data and FPGA stored bytes unchanged and all four MD5s correct for both. Corruption rejected in both tests. These are in-memory format experiments, NOT radio execution. New compressed length changes downstream offsets; actual updater support for changed lengths is inferred from upstream offset tracing, not tested here.

## Original binary analysis: update-selection flag writer found
Decompressed main body from file offset 0x10030; 1,676,645 stored bytes consumed; 3,738,392 output bytes, SHA256 4686728c9d1f7249b6278a29686a40b8fa5e527bd2428a76a33cd9395178c9a4. Rebased raw ARM binary to 0x20005000 via clang --target=arm-none-eabi / ld.lld -Ttext=0x20005000; LLVM 17 objdump -D --triple=armv7a-none-eabi. Thumb helper decoded with --triple=thumbv7a-none-eabi. Upstream notes had searched for literal-pool address 0x2002217c, rather than actual array address. Direct dereference yields 0x2039013a; second pointer occurrence at 0x20025648 leads to writer.

Evidence from actual disassembly:
- 0x20021ff0 cmp r0,#3; 0x20021ff8 ldr r1,[pc,#0x17c] -> literal at 0x2002217c = 0x2039013a; 0x20021ffc ldrb r0,[r1,r0].
- 0x200253f4 preflight function; 0x20025400 ldr r0,[pc,#0x23c] -> 0x20025644 = 0x203def00. 0x20025404/0c/14 save pointers at increments 13. These are runtime identity record addresses 0x203def00,0x203def0d,0x203def1a (contents not captured on device).
- 0x20025444–54 reads first four file bytes, 0x20025484 checks identifier using 0x200247e4. 0x2002549c ldr r7,[pc,#0x1a4] -> 0x20025648 = 0x2039013a.
- 0x200254a0–b0 reads four bytes from file in each loop iteration; valid four-byte count checked at 0x200254cc; character validation 0x200254e8; 0x200254f4 ldr r1,[sp,r5,lsl #2]; 0x200254f8 mov r2,#4; 0x200254fc add r0,sp,#12; 0x20025500 blx 0x2017c81e.
- Thumb 0x2017c81e–36 implements bytewise memcmp: ldrb 0x2017c82e and 0x2017c830, subtract 0x2017c832, loop if equal, return difference. 0x20025504 cmp r0,#0; if unequal 0x2002550c mov r0,#1, 0x20025510 strb r0,[r7,r5]; equal 0x20025520 mov r0,#0, 0x20025524 strb r0,[r7,r5]. 0x20025528–34 increments index, loops to 0x200254a0 while <3. No code patch performed.
- 0x2002765c calls 0x200253f4; nearby dispatcher calls validation 0x20025650 and firmware_update_main 0x20025ae4 at 0x20027664/6c. Updater reads flags at 0x20025e88 and 0x20025f30.
- File header literal 3wfU3.112.003.16: 4-byte magic, then three 4-byte version fields 3.11 / 2.00 / 3.16. They are container values, not verified live device identities. 0x20025550 seeks -2 from end, reads two bytes at 0x2002557c, then 0x200255ac calls 0x200247e4. This helper compares 4-byte magic at 0x20024a40 (3wfU) and optional two-byte trailer at 0x20024a44 (7e). Trailer discrepancy resolved: fixed format marker, not checksum.
- Runtime record formatting corroboration: 0x200b23e0 formats reply word into digit-dot-two-digit and additional fields. 0x200b2934 and 0x200b288c use address 0x203def1a; no live values available.
- gate_audit.py checks instruction words and separately runs a high-level semantic comparison model: same three version strings -> [0,0,0]; one mismatch at index i -> flag i only. NOT ARM emulation. No alteration of version fields in actual firmware.

Upstream comparison: https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/firmware-update-history.md (unresolved writer); https://github.com/jeskko/ic7300-homebrew/blob/84fb65b457f00bddcf5fb3d044e9f29dad3be48b/notes/dsp-protocol.md and notes/firmware-update.md. Component selection likely permits isolated DSP program update when other runtime identity strings match. Need reconcile actual DSP Data identity and check version compatibility/handshake and flash page verification before hardware testing. No guarantee that main flash writes are skipped just because same component is present (inactive slot can differ).

## Remaining go/no-go gates
- Confirm real installed component versions and exact identity handshake; trace DSP updater flash erase/page checksum/reload and compatibility constraints.
- Independent physical recovery: full verified read-back backups of both IC391 and IC902, including calibration, and validated restore procedure. J491 is main CPU JTAG, not proved DSP recovery. No hardware access from this environment.
- Prefer RAM-only receive-side proof if DSP debug access exists. No modified executable built or flashed until recovery is established. No test of modified C6745 program execution.
- Offline proof of packaging and selection is substantial but not proof of successful installation. Pause NR optimization.
- Earlier audit_container.py synthetic fixture rejects trailing data; superseded for real v1.42 by repack_test.parse, which checks fixed trailer 7e.

## Reproduce
Place both scripts beside verify_stage3.py in this branch's experiment directory. Run python repack_test.py /path/to/7300_142.zip and python gate_audit.py /path/to/7300_142.zip. Exact console logs included. Original firmware copyrighted binary not uploaded to Git.
