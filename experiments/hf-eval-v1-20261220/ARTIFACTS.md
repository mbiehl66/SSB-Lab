# Frozen HF-EVAL v1 artifact record

Executed locally on 2026-12-20. 38 recording files characterized, 25 assigned as source recordings. 32 speakers, 64 utterances, 640 matched target/noise pairs, 3200 five-anchor cases. Dev 16 speakers/1600 cases; supplementary heldout_dev 8 speakers/800 cases; primary test-clean validation 8 speakers/800 cases. 896 unique FLAC component files. All mixture SNRs verified from stored components: maximum absolute error 0.0000017661 dB, maximum peak 0.596399 full scale; no overlap of assigned source filenames between dev and validation, no overlapping speakers. 800 primary mixtures rendered and verified; maximum prequantization SNR discrepancy 0.000001 dB. No ASR evaluation or production changes.

Complete source code, manifests, protocol and audit are preserved in the downloadable local Git bundle, commit 1c736c2481a484f67e6891a6e5eaef0dbd1005c0. Remote branch records the protocol and hashes; the large audio assets are not pushed to GitHub because source redistribution permissions have not been verified. Obtain artifacts from the project conversation.

SHA256:
81636443722e3bda64f6e406237af9a20b80850390d4dea87474ee6ee5201271  HF_Eval_v1_Components.zip
34c3373d5a454593a3cd9e72903b1dece989ddd98dbe769bec117a7421087de6  HF_Eval_v1_Ready_Test.zip
696148dbddc8e4c2437b0b926770e37652fb4e3e321419c71b4600fe97708e5f  HF_Eval_v1_metadata.bundle

Manifest hashes:
c2f579a31c32ce4798e75f4889b9f9d19ce57cae9ca855e654e6e5e7d3514916  manifest.csv
d34ef860071b3f087af8abf99e1993c80e1995179ffed2f6eed19537703a7b8c  pairs.csv
e38452b007410d71840770ce3d48c962a26f69e88dbcd454b6f5fae75545d9b3  speech.csv
ab56bc7616bc89624a0149f03cdef593346608d1757f1baea9013f3e18a16c42  noise_metrics.csv
c309f4ffb5bf9230929125cfd77827193cd3c3e40a0147d6aa5a4802335024bf  recording_inventory.csv
def49fffa38b5fbe6721b432e8297eb6973d3ca28be0a02b0b3ddaddcf4e6940  primary_render_manifest.csv
9edd0e0897f681085fc4913c552b08191985a69f83a9d686ae81c7be1c27642b  protocol.json
1cabc7cc14d30ad19abd8d2b528ea8f6c1f7b25e4b42f5407c3dcd5966f66fa3  audit.json
7d50cf4382a572c7fb0e6f1b7b08bb328505e0c2dfabd768a65f3cf3e5053682  build_dataset.py
c01e108181809001aebaec83c7b0683e2842b543c25233046e789d73db4ee937  render.py
00e3e2f45353c6094bc0ac95687430d780e5840dc2c967e1d124571b8837bf60  verify_dataset.py
