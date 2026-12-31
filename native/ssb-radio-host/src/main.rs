//! SSB Speech Lab for the computer at the radio: receives the radio's sound,
//! filters it and sends it to browsers on the network. See README.md.

mod dsp;
mod engine;
mod input;
mod render;
mod server;

use std::net::TcpListener;
use std::sync::Arc;

const HELP: &str = "Use:
  ssb-radio-host                     listen to the standard audio input
  ssb-radio-host --device \"NAME\"     listen to this audio input
  ssb-radio-host --file SOUND.wav    play a 48 kHz WAV file instead of the radio
  ssb-radio-host devices             list the audio inputs
Options: --port NUMBER (50040), --local (no access from other computers)";

fn main() {
    if let Err(e) = run(std::env::args().skip(1).collect()) {
        eprintln!("{e}");
        std::process::exit(1);
    }
}

fn run(arguments: Vec<String>) -> Result<(), String> {
    let mut arguments = arguments.into_iter();
    let mut source = input::Source::Device(None);
    let mut port = 50040u16;
    let mut address = "0.0.0.0";
    while let Some(a) = arguments.next() {
        let mut value = || arguments.next().ok_or(format!("{a} needs a value\n{HELP}"));
        match a.as_str() {
            "devices" => {
                input::device_names()?.iter().for_each(|n| println!("{n}"));
                return Ok(());
            }
            "render" => {
                println!("{}", render::render(&value()?, &value()?, &value()?)?);
                return Ok(());
            }
            "--device" => source = input::Source::Device(Some(value()?)),
            "--file" => source = input::read_file(&value()?)?,
            "--port" => port = value()?.parse().map_err(|_| "--port needs a number")?,
            "--local" => address = "127.0.0.1",
            _ => return Err(HELP.into()),
        }
    }
    let key = server::access_key()?;
    let listener = TcpListener::bind((address, port)).map_err(|e| format!("Port {port} is not available: {e}"))?;
    let engine = Arc::new(engine::Engine::default());
    let sound = input::start(source, engine.input.clone());
    println!("SSB Speech Lab, Rust test version {}", env!("CARGO_PKG_VERSION"));
    println!("On this computer:       http://127.0.0.1:{port}/");
    if address == "0.0.0.0" {
        match server::lan_address() {
            Some(ip) => println!("On any other computer:  http://{ip}:{port}/?key={key}"),
            None => println!("No network found for other computers."),
        }
    }
    println!("Close this window or press Ctrl+C to stop.");
    let filters = engine.clone();
    std::thread::spawn(move || filters.run(sound));
    server::serve(listener, engine, key);
    Ok(())
}
