//! The application's page builds its sound path from processors, connects them
//! and picks the outputs that it wants to hear or draw. This runs the same
//! graph as `dsp_worker.js`, with the same operations, in this program.

use super::{cf::Cf, front::FrontEnd, if_demod::IfDemod, output::Output, Block, Lift, BLOCK};
use serde_json::{json, Value};

/// Samples per step, as in the page.
pub const STEP: usize = 1024;
/// The page's connection has as many channels.
const MAX_SLOTS: usize = 16;
const MAX_NODES: usize = 64;

/// What the graph tells the page.
#[derive(Debug)]
pub enum Reply {
    Json(Value),
    Spectrum(u64, Vec<f32>),
}

enum Processor {
    Source(Lift),
    IfDemod(Box<IfDemod>),
    Front(Box<FrontEnd>),
    Cf(Box<Cf>),
    Output(Box<Output>),
}

struct Node {
    id: u64,
    rank: u8,
    processor: Processor,
    outputs: Vec<Vec<Block>>,
}

struct Link {
    from: u64,
    output: usize,
    to: u64,
}

struct Tap {
    from: u64,
    output: usize,
    slot: usize,
    channels: usize,
}

#[derive(Default)]
pub struct Graph {
    nodes: Vec<Node>,
    links: Vec<Link>,
    taps: Vec<Tap>,
}

impl Graph {
    /// One operation of the page. An error names the node that cannot do it.
    pub fn operation(&mut self, m: &Value) -> Option<Reply> {
        let index = |name: &str| m[name].as_u64().unwrap_or(0);
        let id = index("id");
        let done = match m["op"].as_str() {
            Some("create") => self.create(id, m),
            Some("message") => self.message(id, &m["data"]),
            Some("link") => {
                if self.links.len() < 4 * MAX_NODES {
                    self.links.push(Link { from: index("from"), output: index("output") as usize, to: index("to") });
                }
                Ok(())
            }
            Some("unlink") => {
                let (from, to) = (index("from"), m["to"].as_u64());
                self.links.retain(|l| l.from != from || to.is_some_and(|to| l.to != to));
                Ok(())
            }
            Some("tap") => {
                let (slot, channels) = (index("slot") as usize, index("channels") as usize);
                if slot < MAX_SLOTS && channels <= MAX_SLOTS - slot && self.taps.len() < MAX_SLOTS {
                    self.taps.push(Tap { from: index("from"), output: index("output") as usize, slot, channels });
                }
                Ok(())
            }
            Some("untap") => {
                self.taps.retain(|t| t.slot as u64 != index("slot"));
                Ok(())
            }
            other => Err(format!("unknown operation {other:?}")),
        };
        done.err().map(|e| Reply::Json(json!({"id": id, "error": e})))
    }

    fn create(&mut self, id: u64, m: &Value) -> Result<(), String> {
        let (rank, processor) = match m["name"].as_str().unwrap_or("") {
            "pcm-source" => (0, Processor::Source(Lift::default())),
            "ssb-if-auto" => (1, Processor::IfDemod(Box::default())),
            "ssb-front-end" => (2, Processor::Front(Box::default())),
            "ssb-live-dsp" => (3, Processor::Cf(Box::default())),
            "ssb-output-rms" => (4, Processor::Output(Box::default())),
            other => return Err(format!("{other} is not available in the Rust version")),
        };
        if self.nodes.len() >= MAX_NODES {
            return Err("too many processors".into());
        }
        let channels = m["channels"].as_array().into_iter().flatten();
        let outputs = channels.take(4).map(|n| vec![[0.0; BLOCK]; n.as_u64().unwrap_or(1).min(2) as usize]).collect();
        self.nodes.push(Node { id, rank, processor, outputs });
        self.nodes.sort_by_key(|n| n.rank);
        Ok(())
    }

    fn message(&mut self, id: u64, data: &Value) -> Result<(), String> {
        let Some(node) = self.nodes.iter_mut().find(|n| n.id == id) else { return Ok(()) };
        if data["type"] == "stop" {
            self.nodes.retain(|n| n.id != id);
            self.links.retain(|l| l.from != id && l.to != id);
            self.taps.retain(|t| t.from != id);
            return Ok(());
        }
        match &mut node.processor {
            Processor::Source(_) => Ok(()),
            Processor::IfDemod(p) => p.message(data),
            Processor::Front(p) => p.message(data),
            Processor::Cf(p) => p.message(data),
            Processor::Output(p) => p.message(data),
        }
    }

    /// The sum of everything connected to this node.
    fn input(&self, id: u64) -> Vec<Block> {
        let mut sum: Vec<Block> = Vec::new();
        for link in self.links.iter().filter(|l| l.to == id) {
            let source = self.nodes.iter().find(|n| n.id == link.from).and_then(|n| n.outputs.get(link.output));
            let Some(source) = source.filter(|s| !s.is_empty()) else { continue };
            if sum.is_empty() {
                sum = source.clone();
                continue;
            }
            // Two branches overlap briefly while the page changes its connections.
            while sum.len() < source.len() {
                sum.push(sum[sum.len() - 1]);
            }
            for (c, channel) in sum.iter_mut().enumerate() {
                channel.iter_mut().zip(&source[c.min(source.len() - 1)]).for_each(|(a, b)| *a += b);
            }
        }
        sum
    }

    /// Filters one step and returns the picked outputs, one after the other.
    pub fn render(&mut self, sound: &[f32; STEP], replies: &mut Vec<Reply>) -> Vec<Vec<f32>> {
        let slots = self.taps.iter().map(|t| t.slot + t.channels).max().unwrap_or(0);
        let mut result = vec![vec![0.0; STEP]; slots];
        for at in (0..STEP).step_by(BLOCK) {
            for index in 0..self.nodes.len() {
                let mut input = self.input(self.nodes[index].id);
                let Node { id, processor, outputs, .. } = &mut self.nodes[index];
                let id = *id;
                let mut told = None;
                let mut put = |output: usize, channel: usize, block: &Block| {
                    if let Some(o) = outputs.get_mut(output).and_then(|o| o.get_mut(channel)) {
                        *o = *block;
                    }
                };
                input.resize(2.max(input.len()), [0.0; BLOCK]);
                let mut block = input[0];
                match processor {
                    Processor::Source(lift) => {
                        block.copy_from_slice(&sound[at..at + BLOCK]);
                        lift.apply(&mut [&mut block]);
                    }
                    Processor::IfDemod(p) => told = p.process(&mut block),
                    Processor::Front(p) => {
                        let lifted = p.process(&mut block);
                        put(1, 0, &p.after_furnace);
                        put(2, 0, &p.after_solar);
                        let meter = p.meter();
                        if let Some(db) = p.furnace_spectrum(&lifted) {
                            replies.push(Reply::Spectrum(id, db.to_vec()));
                        }
                        told = meter;
                    }
                    Processor::Cf(p) => {
                        let reference = p.process(&mut block);
                        put(0, 1, &reference);
                        told = p.meter();
                    }
                    Processor::Output(p) => {
                        p.process(&mut block, &mut input[1]);
                        put(1, 0, &p.before_gain);
                        told = p.meter();
                    }
                }
                put(0, 0, &block);
                if let Some(data) = told {
                    replies.push(Reply::Json(json!({"id": id, "data": data})));
                }
            }
            for tap in &self.taps {
                let node = self.nodes.iter().find(|n| n.id == tap.from);
                let Some(output) = node.and_then(|n| n.outputs.get(tap.output)) else { continue };
                for (c, channel) in output.iter().take(tap.channels).enumerate() {
                    result[tap.slot + c][at..at + BLOCK].copy_from_slice(channel);
                }
            }
        }
        result
    }
}
