# Telemetry diagnosis

## Finding

The Microsoft endpoint is from **ONNX Runtime (ORT)**, the runtime used by the DPDFNet ONNX model. The local environment has `onnxruntime 1.31.1`. Its installed `Privacy.md` says official Linux builds use Microsoft's cross-platform 1DS telemetry SDK and have telemetry enabled by default. The installed native ORT binary contains the exact endpoint string:

`https://mobile.events.data.microsoft.com/OneCollector/1.0/`

The evaluation imports `onnxruntime` and uses `dpdfnet.StreamEnhancer`, which creates an ORT inference session. This makes ORT's 1DS uploader the likely source of the review's Microsoft connection. The review did not expose a process-level network trace, so attribution to the exact call that triggered it remains a strong identification from the loaded dependency, not a captured request trace.

## What the documented collection covers

ORT's privacy document describes collection of runtime **trace events**. It explicitly says custom ONNX model metadata is not uploaded through 1DS. The native binary contains generic 1DS schema labels for application, OS, device, and session context, but their presence does not show which fields were populated in this run.

The automatic review blocked the connection before exposing its request body. Therefore, the exact event name, populated fields, identifiers, and payload size are unknown. I found no evidence in the runtime's documentation that input audio tensors are uploaded, but without the blocked payload I cannot certify the exact contents of this attempted request.

## Official opt-out

The installed ORT privacy document and Microsoft's current ORT documentation both specify `ORT_DISABLE_TELEMETRY=1` **before ONNX Runtime initializes**. The document says this prevents creation of the 1DS uploader, events, and persistent device identifier for that process. The application neural backend and the saved evaluation runner now set this variable before importing DPDFNet or ONNX Runtime. The interrupted evaluation has not been restarted.

## Evidence and references

- Installed package: `onnxruntime 1.31.1` in the evaluation environment.
- Installed documentation: `project_sources/ssb-audio-venv/lib/python3.12/site-packages/onnxruntime/Privacy.md`.
- Installed binary: `onnxruntime/capi/onnxruntime_pybind11_state.cpython-312-x86_64-linux-gnu.so`; string inspection found the OneCollector endpoint and 1DS telemetry symbols.
- Microsoft's [ONNX Runtime privacy documentation](https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md) describes default-on 1DS telemetry on supported Linux builds, the runtime opt-out, and the metadata limitation.
