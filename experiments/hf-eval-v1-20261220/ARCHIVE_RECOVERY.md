# HF-EVAL v1 archive recovery

2026-12-20: Rebuilt the missing full component archive locally from the frozen generator and original audio sources. All 896 FLAC components (640 interference-only, 256 clean/channel-impaired speech) match original pairs.csv SHA256 hashes exactly. Seven regenerated metadata files are byte-identical. Dataset unchanged. Each split archive includes original metadata; extract all three into one directory for full verification. Archive containers differ from original combined ZIP. All six files below were copied into a separate personal Library folder, independently materialized and verified in the originating project context. Cross-project permission behavior has not been tested. Audio bytes not pushed to GitHub.

SHA256  Filename
ec09bf7a31bee3b44dab99c0545998da54f1452646c30c77779c8cf0fd31af1b  HF_Eval_v1_Components_Development.zip
b833c64b06f6e80c049c433250dc3ce0b689cb993238fb0c713e579318ca3298  HF_Eval_v1_Components_Supplementary.zip
73797d9107e3bf9fd9382d5b4acba475e3b32201cf1f1bf698073c8b44da0bed  HF_Eval_v1_Components_Primary.zip
dfd86ad84185c28e7aa23aef17ba7fc3f3c5353bc5fc93785dfdbd4df7980633  HF_Eval_v1_Original_Recordings.zip
34c3373d5a454593a3cd9e72903b1dece989ddd98dbe769bec117a7421087de6  HF_Eval_v1_Ready_Test.zip
696148dbddc8e4c2437b0b926770e37652fb4e3e321419c71b4600fe97708e5f  HF_Eval_v1_metadata.bundle
