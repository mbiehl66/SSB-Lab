// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
// Shared impulse blanker; uses existing per-chain state for exact continuity.
// No allocations, buffering or sample-rate conversions in the audio callback.
function blankSample(x, state, enabled, threshold, maxRun, envAlpha) {
  const safe = Math.min(Math.abs(x), state.envelope * 6 + .004);
  state.envelope += (safe - state.envelope) * envAlpha;
  const spike = enabled && threshold > 0 && Math.abs(x) > threshold * Math.max(state.envelope, .00015);
  let y = x;
  if (spike && state.blankRun < maxRun) {
    y = state.lastSample;
    if (state.blankRun === 0) state.impulses++;
    state.blankRun++;
  } else state.blankRun = 0;
  state.lastSample = y;
  return y;
}

// Actual adaptive ring blanker v3 from the independently evaluated 12-ms
// research prototype. The 48 kHz source introduces a 576-sample lookahead.
// Contest mode explicitly selects the zero-delay classic branch instead.
function blankReceiverSample(x, state, enabled, threshold, maxRun, envAlpha, mode='classic') {
  if (mode==='v3' && enabled && state.v3Blanker) {
    const y=state.v3Blanker.tick(x);
    state.impulses=state.v3Blanker.inner.detected;
    return y;
  }
  return blankSample(x,state,enabled,threshold,maxRun,envAlpha);
}
