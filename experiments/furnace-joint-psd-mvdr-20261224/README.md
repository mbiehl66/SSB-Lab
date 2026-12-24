Executed in container Dec 24; local commit 1f26bb0e00343b190cd072da7f7468700088acf7, verified bundle furnace_joint_screen.bundle. 22 scores completed before 200s timeout, 20 matched scores speaker 260, 16 words per anchor, -10/-5/0/+5, weights normalized by .95. Recovered exact steering bundle, fixed 3-frame MVDR loading .1, 26dB PSD floor, exponent multipliers as below. Furnace source SHA256 345ee029b7e579152fdb4766e81c8859c01f7fde89aac5d4f81c1a8874d411d4. Results method,partial WRR%,mean noise attenuation,mean speech loss,mean SNR gain,mean pause attenuation:
ref,70.888,14.113,3.353,10.760,20.365
psd08,51.645,12.807,3.047,9.760,17.755
mv25_08,65.954,13.769,3.963,9.806,18.689
mv50_08,67.270,14.834,4.978,9.855,19.693
mv75_06,62.993,14.146,5.724,8.422,17.419
Hits /16: ref 5/9/14/14; psd08 5/5/9/14; mv25_08 4/7/14/14; mv50_08 4/7/14/15; mv75_06 6/5/14/14. Coherence blend .5*clip((coherence-.5)/.5,0,1) with PSD .8: hits 5 and 14 at -10 and 0 only. No full weighted benchmark, no independent validation, no production change. Seven-arm 70-score subset of proposed factorial, incomplete. Local bundle contains actual source and raw rows; remote report only.