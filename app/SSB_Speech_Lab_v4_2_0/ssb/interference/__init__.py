"""Interference rejection in the receiver front end.

    burst_blanker_v2.js          dual-lane impulse burst repair
    adaptive_ring_blanker_v3.js  ringing-template repair around impulses
    noise_blanking.js            classic zero-delay blanker
    interference_suppression.js  bandpass, notches, front-end core
    front_controller.js          registers the front-end AudioWorklet
    solar_comb.js                persistent-tone (comb) tracking for notches
    furnace_comb.js              dense drifting-line (furnace) tracking for notches
"""
