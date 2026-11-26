# Native modem integration staging

Base 082350634761240eb4ac80453c7fa96fa9843267; selected modules from 8f947fb1bc7e0cd704bcfb647364c47199c20e16 and 624a62516398d80f0d21f2225ec4c35d1a7d26e0.
Preserve current receiver/front-end and DeepCW implementation. Integrate native BPSK31/63, experimental QPSK31/63, corrected native RTTY plus experimental pair/selective/locked variants, native transmitters with fail-closed radio output selection. fldigi follows external modem. Existing GPL-3.0-or-later notices retained. This is a selective import, not a merge of the unrelated experiments. Backend only in this commit; matching frontend and runtime tests required before release. No CI jobs requested.
