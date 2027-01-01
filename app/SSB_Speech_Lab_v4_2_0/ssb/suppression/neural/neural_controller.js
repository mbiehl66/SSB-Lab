// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
// Named interface expected by AudioWorkletNode and existing clients.
class SsbNeuralMonitor extends NeuralSuppressionCore {}
registerManagedProcessor('ssb-neural-monitor', SsbNeuralMonitor);
