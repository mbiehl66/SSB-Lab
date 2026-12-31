//! What several open pages can and cannot do at the same time. Every page has its
//! own filters. The radio has one transmitter and the application one text
//! decoder and one fldigi output: those belong to the page that used them last.

use crate::app::App;
use crate::rig::Rig;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
enum Part {
    Transmitter,
    Decoder,
    Fldigi,
}

struct Use {
    page: String,
    /// Switched on and not off again. A text transmission ends by itself.
    on: bool,
    at: Instant,
}

pub struct Share {
    app: App,
    /// None if the application controls the radio.
    pub rig: Option<Arc<Rig>>,
    uses: Mutex<HashMap<Part, Use>>,
    /// The pages that receive the sound, one entry for each stream.
    listening: Mutex<Vec<String>>,
}

/// What happens to a request for the application.
pub enum Decision {
    Pass,
    Answer(&'static str, Value),
    /// Pass it on, and tell this page that it lost the text decoder.
    PassAndTell(String),
}

impl Share {
    pub fn new(app: App, rig: Option<Arc<Rig>>) -> Self {
        Share { app, rig, uses: Mutex::default(), listening: Mutex::default() }
    }

    fn on_air(&self, u: &Use) -> bool {
        u.on || self.rig.as_ref().is_some_and(|r| r.keyed())
    }

    /// Whether this page transmits. Its connection is then watched closely.
    pub fn transmits(&self, page: &str) -> bool {
        self.uses.lock().unwrap().get(&Part::Transmitter).is_some_and(|u| u.page == page && self.on_air(u))
    }

    /// Whether the body of a request is needed for the decision.
    pub fn concerns(path: &str) -> bool {
        path.starts_with("/api/voice/") || path.starts_with("/api/digital/") || path.starts_with("/api/audio/output/") || path == "/api/audio/stop" || path == "/api/app/heartbeat"
    }

    /// Decides on a request that changes something. `place` names the computer of
    /// a page, or is None if that page has closed. `wanted`: the operator has just
    /// asked for it, so it may take a part from another page.
    pub fn decide(&self, page: &str, path: &str, body: &Value, wanted: bool, place: impl Fn(&str) -> Option<String>) -> Decision {
        let mut uses = self.uses.lock().unwrap();
        let on = body["on"] == true;
        let take = |uses: &mut HashMap<Part, Use>, part, on| uses.insert(part, Use { page: page.into(), on, at: Instant::now() });
        let done = || Decision::Answer("200 OK", json!({"ok": true, "stopped": true}));
        // Another open page that uses this part.
        let other = |uses: &HashMap<Part, Use>, part| uses.get(&part).filter(|u| u.page != page).and_then(|u| place(&u.page)).filter(|_| !page.is_empty());
        match path {
            "/api/voice/ptt" | "/api/voice/vox" | "/api/digital/ptt" | "/api/voice/remote/start" | "/api/digital/tx" if on || path.ends_with("start") || path.ends_with("tx") => {
                if let Some(place) = other(&uses, Part::Transmitter).filter(|_| self.on_air(&uses[&Part::Transmitter])) {
                    return Decision::Answer("409 Conflict", json!({"error": format!("The transmitter is used on {place}")}));
                }
                take(&mut uses, Part::Transmitter, path != "/api/digital/tx");
            }
            // The operator's own "off" always counts, from any page.
            "/api/voice/ptt" | "/api/voice/vox" | "/api/digital/ptt" | "/api/voice/remote/stop" | "/api/digital/tx/stop" => {
                if let Some(u) = uses.get_mut(&Part::Transmitter) {
                    u.on = false;
                }
            }
            "/api/voice/remote/feed" if other(&uses, Part::Transmitter).is_some() => return Decision::Answer("409 Conflict", json!({"error": "The transmitter is used on another computer"})),
            // Pages send these by themselves when they lose the focus or close. That
            // must not end the transmission of another page, and their signs of life
            // must not keep it going.
            "/api/voice/stop" | "/api/app/heartbeat" => {
                if other(&uses, Part::Transmitter).is_some() && self.on_air(&uses[&Part::Transmitter]) {
                    return done();
                }
                if let Some(u) = uses.get_mut(&Part::Transmitter).filter(|_| path == "/api/voice/stop" || body["active"] == false) {
                    // The application ends only a voice transmission here.
                    u.on = u.on && body["digital_tx"] == true;
                }
            }
            "/api/digital/start" => {
                let before = other(&uses, Part::Decoder).filter(|_| uses[&Part::Decoder].on);
                if let Some(place) = before {
                    if !wanted && uses[&Part::Decoder].at.elapsed() < Duration::from_secs(3) {
                        let text = format!("The decoder is used on {place}. Reset decode to use it here.");
                        return Decision::Answer("409 Conflict", json!({"error": text}));
                    }
                    let lost = uses[&Part::Decoder].page.clone();
                    take(&mut uses, Part::Decoder, true);
                    return Decision::PassAndTell(lost);
                }
                take(&mut uses, Part::Decoder, true);
            }
            "/api/digital/stop" | "/api/digital/feed" => {
                if other(&uses, Part::Decoder).is_some() && uses[&Part::Decoder].on {
                    return if path.ends_with("stop") { done() } else { Decision::Answer("200 OK", json!({"fed": 0})) };
                }
                if let Some(u) = uses.get_mut(&Part::Decoder) {
                    u.at = Instant::now();
                    u.on = u.on && path.ends_with("feed");
                }
            }
            "/api/audio/output/config" => {
                take(&mut uses, Part::Fldigi, true);
            }
            "/api/audio/output/stop" => {
                if other(&uses, Part::Fldigi).is_some() {
                    return done();
                }
                uses.remove(&Part::Fldigi);
            }
            // The input stays open while another page listens.
            "/api/audio/stop" if self.listening.lock().unwrap().iter().any(|p| p != page) => return Decision::Answer("200 OK", json!({"running": true})),
            _ => {}
        }
        Decision::Pass
    }

    /// Counts a page as listening until the result is dropped.
    pub fn listen(&self, page: &str) -> Listening<'_> {
        self.listening.lock().unwrap().push(page.into());
        Listening { share: self, page: page.into() }
    }

    /// The page closed, or its network failed: nothing may stay on the air.
    pub fn left(&self, page: &str) {
        let transmitted = self.transmits(page);
        self.uses.lock().unwrap().retain(|_, u| u.page != page);
        if transmitted {
            println!("The page that was transmitting has gone. The transmission ends.");
            for path in ["/api/voice/stop", "/api/digital/tx/stop"] {
                let _ = self.app.post(path, &json!({}));
            }
            let _ = self.app.post("/api/digital/ptt", &json!({"on": false}));
            if let Some(rig) = &self.rig {
                rig.release();
            }
        }
    }
}

pub struct Listening<'a> {
    share: &'a Share,
    page: String,
}

impl Drop for Listening<'_> {
    fn drop(&mut self) {
        let mut all = self.share.listening.lock().unwrap();
        if let Some(i) = all.iter().position(|p| *p == self.page) {
            all.swap_remove(i);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ask(share: &Share, page: &str, path: &str, body: Value, wanted: bool) -> &'static str {
        match share.decide(page, path, &body, wanted, |p| Some(p.into())) {
            Decision::Pass => "pass",
            Decision::PassAndTell(_) => "told",
            Decision::Answer(status, _) => status,
        }
    }

    #[test]
    fn one_page_transmits() {
        let s = Share::new(App::at(1), None);
        let on = || json!({"on": true});
        assert_eq!(ask(&s, "a", "/api/voice/ptt", on(), true), "pass");
        assert!(s.transmits("a") && !s.transmits("b"));
        assert_eq!(ask(&s, "b", "/api/digital/ptt", on(), true), "409 Conflict");
        // Page b loses the focus or closes: a goes on, and only a keeps it going.
        assert_eq!(ask(&s, "b", "/api/voice/stop", json!({}), false), "200 OK");
        assert_eq!(ask(&s, "b", "/api/app/heartbeat", json!({"active": true}), false), "200 OK");
        assert_eq!(ask(&s, "a", "/api/app/heartbeat", json!({"active": true}), false), "pass");
        assert!(s.transmits("a"));
        assert_eq!(ask(&s, "a", "/api/voice/ptt", json!({"on": false}), true), "pass");
        assert_eq!(ask(&s, "b", "/api/voice/remote/start", json!({}), true), "pass");
        assert!(s.transmits("b"));
    }

    #[test]
    fn the_decoder_moves_only_when_the_operator_wants_it() {
        let s = Share::new(App::at(1), None);
        assert_eq!(ask(&s, "a", "/api/digital/start", json!({}), true), "pass");
        assert_eq!(ask(&s, "b", "/api/digital/stop", json!({}), true), "200 OK");
        assert_eq!(ask(&s, "b", "/api/digital/start", json!({}), false), "409 Conflict");
        assert_eq!(ask(&s, "b", "/api/digital/start", json!({}), true), "told");
        assert_eq!(ask(&s, "a", "/api/digital/feed", json!(null), false), "200 OK");
        assert_eq!(ask(&s, "b", "/api/digital/feed", json!(null), false), "pass");
    }

    #[test]
    fn the_input_stays_open_for_other_listeners() {
        let s = Share::new(App::at(1), None);
        let b = s.listen("b");
        let a = s.listen("a");
        assert_eq!(ask(&s, "a", "/api/audio/stop", json!({}), true), "200 OK");
        drop(b);
        assert_eq!(ask(&s, "a", "/api/audio/stop", json!({}), true), "pass");
        drop(a);
    }
}
