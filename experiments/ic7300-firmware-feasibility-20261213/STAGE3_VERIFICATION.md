# Stage 3 archive recovery and verification — 2026-12-13

Original IC7300_NR_stage3.zip preserved byte-for-byte (15,875 bytes; SHA256 00384e7ecb73d9b2b1bf0b956f3b0c0ecbd41f4c34147bd0a03dc7eadfe36428; Git blob 7f780d47d7282c27473ab62ebab3e42327df4d04). Contains README.md, lms_reference.py, nr_coefficients.csv, nr_handler.dis, nr_init.dis, nr_processing.dis, nr_xrefs.txt, sha256.txt, test_results.txt. The user provided both original ZIPs.

Read-only verification executed locally on original firmware:
- Firmware bytes 3954089 SHA256 8cf5324a126f105cd2307c30b191b9dd8183f86b2c8bf229e61bf9a6a8c32f32; agrees with archive.
- Main 0x2c 2436080 MD5 PASS
- DSP Program 0x252c2c 97862 MD5 PASS; expanded 163592 SHA256 3093818ec5716abb00c16dd686a980c00812c88e73d0753b3c19e9f1d15429a1 (matches Stage 3).
- DSP Data 0x26aa82 721836 MD5 PASS; expanded 720648 SHA256 c27f381f0355c731dacd6b4d6f27adce925900ce82efbef923329bd0f889a2cc.
- FPGA 0x31ae3e 698201 MD5 PASS; expanded 859412 SHA256 1f007133672d8c3eb038ef4ed98ad99815b371fa464422b0e6e8259d06150147.
- Trailing bytes 3765; outside four documented checksum regions; their purpose remains unknown. Prior strict auditor rejects real firmware due to these two bytes; do not discard them.
- AIS opcode 0x58535963 (upstream assumes no arguments), function 5 with three args; seven load sections:
  0x11800000 size 0x17b20
  0x1181ee30 size 0x64c8
  0x1182f2f8 size 0x281c
  0x11832158 size 0x1a0
  0x118322f8 size 0x98
  0x11832390 size 0x2c
  0x11832400 size 0x1a0
- Entry 0x118177a0, AIS script ends at offset 0x20c80; 29320 subsequent bytes, last eight ASCII 31101070. Do not assume remainder is disposable; needs investigation.
- Matched machine code in excerpt lines against AIS load sections: nr_handler.dis 96, nr_init.dis 375, nr_processing.dis 489, nr_xrefs.txt 74; total 1034, zero mismatches/unmapped. This validates bytes not mnemonic decoding or functional interpretation. Counts include repeated entries.

No flashing, modified executable image, or recovery test. No new WRR experiments. Stage 3 source remains provisional with unknown SSB mode/state, rate, scaling and caller. Next: analyze remainder of AIS, confirm actual DSP-side update and recovery, and establish non-destructive verification. Original Icom firmware not committed; user-supplied Stage 3 archive is committed.
