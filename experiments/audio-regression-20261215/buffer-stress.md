# Buffer stress tests
Release build 47.1, Node 22.16.0 simulated AudioWorklet host, AF recording at 48 kHz, 128 sample blocks. PCM test 8 s, pause delivery at 2 s then deliver accumulated blocks. Count all-zero blocks after first second. Neural test 10 s, identity packet responses after 20 ms simulated delay, withhold responses for specified interval beginning at 2 s; actual neural worklet and shared output worklet. No actual WebSocket, model inference or CoreAudio in these tests.

|Pause ms|Casual zero ms|Contest zero ms|Casual dropped samples|Contest dropped samples|
|---:|---:|---:|---:|---:|
|0|0|0|0|0|
|40|0|13.333|0|0|
|80|10.667|53.333|0|0|
|120|50.667|93.333|0|2048|
|250|181.333|224|6144|8192|
|500|432|474.667|18432|20480|

All nonzero silence cases had one underrun. Neural buffer 80 and 240 ms, withheld results for 0,100,500,2000,6000 ms: zero invalid samples and zero all-zero output blocks after startup in every case. Missing sample percentages at 80 ms: 0,0.89686,5.38117,22.42152,67.26457; at 240 ms: 0,0.91324,5.47945,22.83105,68.49315. One dropout run per nonzero outage. Dry fallback works in this simulated host. Native output UI drops blocks when previous HTTP request pending; not yet measured on Mac. No production changes or WRR claims.
