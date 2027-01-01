// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class SsbFrontEnd extends CommonFrontEndCore {}
registerManagedProcessor('ssb-front-end',SsbFrontEnd,{idle:true});
