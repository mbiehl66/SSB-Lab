//! Filters a file instead of live sound; used by the comparison test.

use crate::dsp::{chain::Chain, BLOCK};
use serde_json::Value;
use std::fs;

/// Raw 32-bit samples in and out. `events` is a list of
/// `{"at": block number, "to": "front" | "cf" | "output", "data": message}`.
pub fn render(input: &str, events: &str, output: &str) -> Result<String, String> {
    let read = |path: &str| fs::read(path).map_err(|e| format!("{path}: {e}"));
    let samples: Vec<f32> =
        read(input)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let events: Vec<Value> = serde_json::from_slice(&read(events)?).map_err(|e| e.to_string())?;
    let mut chain = Chain::default();
    let mut events = events.iter().peekable();
    let mut result = Vec::with_capacity(4 * samples.len());
    let started = std::time::Instant::now();
    for (number, chunk) in samples.chunks_exact(BLOCK).enumerate() {
        while let Some(e) = events.next_if(|e| e["at"].as_u64().unwrap_or(0) <= number as u64) {
            chain.message(e["to"].as_str().unwrap_or(""), &e["data"])?;
        }
        let mut block = [0.0; BLOCK];
        block.copy_from_slice(chunk);
        chain.process(&mut block);
        block.iter().for_each(|v| result.extend_from_slice(&v.to_le_bytes()));
    }
    let share = started.elapsed().as_secs_f64() / (samples.len() as f64 / crate::dsp::FS);
    fs::write(output, result).map_err(|e| format!("{output}: {e}"))?;
    Ok(format!("{:.2}% of real time, {} pulses removed", 100.0 * share, chain.front.impulses()))
}

/// Runs the page's own operations, for the test against `dsp_worker.js`.
/// `events` is a list of `{"at": step number, ...operation}`.
pub fn render_graph(input: &str, events: &str, output: &str) -> Result<String, String> {
    use crate::dsp::graph::{Graph, Reply, STEP};
    let read = |path: &str| fs::read(path).map_err(|e| format!("{path}: {e}"));
    let samples: Vec<f32> =
        read(input)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let events: Vec<Value> = serde_json::from_slice(&read(events)?).map_err(|e| e.to_string())?;
    let mut events = events.iter().peekable();
    let (mut graph, mut result, mut lines) = (Graph::default(), Vec::new(), Vec::new());
    for (number, chunk) in samples.chunks_exact(STEP).enumerate() {
        let mut replies = Vec::new();
        while let Some(e) = events.next_if(|e| e["at"].as_u64().unwrap_or(0) <= number as u64) {
            replies.extend(graph.operation(e));
        }
        for channel in graph.render(chunk.try_into().unwrap(), &mut replies) {
            channel.iter().for_each(|v| result.extend_from_slice(&v.to_le_bytes()));
        }
        for r in replies {
            lines.push(match r {
                Reply::Json(v) => serde_json::json!({"step": number, "m": v}).to_string(),
                Reply::Spectrum(id, db) => {
                    serde_json::json!({"step": number, "m": {"id": id, "data": {"type": "furnaceSpectrum", "db": db}}})
                        .to_string()
                }
            });
        }
    }
    fs::write(output, result).map_err(|e| format!("{output}: {e}"))?;
    Ok(lines.join("\n"))
}
