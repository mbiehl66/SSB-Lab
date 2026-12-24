43 fresh recognition evaluations, 32 fully matched across eight arms, speaker 260 at -10/-5/0/+5 dB; partial weights .10/.325/.325/.20 normalized by .95. Original Furnace Noise 1.mp4 SHA256 345ee029b7e579152fdb4766e81c8859c01f7fde89aac5d4f81c1a8874d411d4. 8 kHz FFT256 hop64, first 5s template, disjoint end segment, 3s lead, 1s tail, 26dB gain floor, original exponent. Global scale smoothing .95 retained; floor alpha .005/.01/.02/.04. Regional 3/6 groups bins 10:95, median ratio relative to global clipped .5–2, interpolated and square-rooted. Robust uses .3 quantile; asymmetric upward alpha .005 downward .02. Results method,partial WRR%,noise attenuation during speech dB,speech loss dB,pause attenuation dB:
ref,70.888158,13.460544,2.837145,20.224675
fast800,68.750000,13.770311,2.944715,19.324127
fast400,70.888158,13.875407,2.998837,18.680227
fast200,66.611842,13.888474,3.008327,18.249621
region3,58.059211,14.558040,3.223012,18.859957
region6,58.059211,14.649938,3.247690,18.993847
robust,52.467105,11.065301,2.281278,13.944457
asym,60.197368,12.984955,2.735191,18.514119
Local full history bundle furnace_regional.bundle commit 3da3a2f33489a5fe5e5c1b758d54d85241c56be1 includes source, 43 raw rows, summary, log. User listening preference adaptive over fixed over comb/MVDR; not blinded. Time limit interrupted 160 planned evaluations. No full weighted WRR or generalization claim. No production change. Candidate fast400 gains .415 dB during speech but loses 1.544 dB pause suppression. Regional variants not supported on this screen.