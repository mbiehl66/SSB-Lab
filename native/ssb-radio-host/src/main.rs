//! SSB Speech Lab for the computer at the radio: filters the radio's sound and
//! shows the interface on any computer of the network. See README.md.

mod app;
mod dsp;
mod engine;
mod input;
mod net;
mod render;
mod server;
mod session;
mod settings;

use std::net::TcpListener;
use std::sync::Arc;

const HELP: &str = "Use:
  ssb-radio-host                     the SSB Speech Lab interface with the filters of this program
  ssb-radio-host --app FOLDER        the application is installed in this folder
  ssb-radio-host --simple            only a simple test page, without the application
  ssb-radio-host --device \"NAME\"     simple test page with this audio input
  ssb-radio-host --file SOUND.wav    simple test page with a 48 kHz WAV file instead of the radio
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
    let mut simple = None;
    let mut folder = None;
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
            "render-graph" => {
                println!("{}", render::render_graph(&value()?, &value()?, &value()?)?);
                return Ok(());
            }
            "--simple" => simple = Some(input::Source::Device(settings::chosen_input())),
            "--device" => simple = Some(input::Source::Device(value()?)),
            "--file" => simple = Some(input::read_file(&value()?)?),
            "--app" => folder = Some(value()?.into()),
            "--port" => port = value()?.parse().map_err(|_| "--port needs a number")?,
            "--local" => address = "127.0.0.1",
            _ => return Err(HELP.into()),
        }
    }
    println!("SSB Speech Lab, Rust test version {}", env!("CARGO_PKG_VERSION"));
    let key = settings::access_key()?;
    let listener = TcpListener::bind((address, port)).map_err(|e| format!("Port {port} is not available. Is this program already running? ({e})"))?;
    let network = server::lan_address().filter(|_| address == "0.0.0.0");
    let tls = net::certificate(&settings::folder()?, network);
    if let Err(e) = &tls {
        eprintln!("No encrypted connection: {e}");
    }
    let tls = tls.ok();
    let app = if simple.is_none() { app::App::open(folder)? } else { None };
    let site = match app {
        Some(app) => {
            let scheme = if tls.is_some() { "https" } else { "http" };
            let address = network.map_or(String::new(), |ip| format!("{scheme}://{ip}:{port}/?key={key}"));
            server::Site::App { app, pages: Default::default(), address }
        }
        None => {
            if simple.is_none() {
                println!("The SSB Speech Lab application is not installed here, so only a simple test page is available.");
            }
            let engine = Arc::new(engine::Engine::default());
            let source = simple.unwrap_or(input::Source::Device(settings::chosen_input()));
            let sound = input::start(source, engine.input.clone());
            let filters = engine.clone();
            std::thread::spawn(move || filters.run(sound));
            server::Site::Simple(engine)
        }
    };
    println!("\nOn this computer:       http://127.0.0.1:{port}/");
    match network {
        Some(ip) => {
            if tls.is_some() {
                println!("On any other computer:  https://{ip}:{port}/?key={key}");
                println!("  The browser warns once about the certificate of this program: choose Advanced, then continue.");
                println!("  Not encrypted:        http://{ip}:{port}/?key={key}");
            } else {
                println!("On any other computer:  http://{ip}:{port}/?key={key}");
            }
        }
        None if address == "0.0.0.0" => println!("No network found for other computers."),
        None => {}
    }
    println!("Close this window or press Ctrl+C to stop.");
    server::serve(listener, site, key, tls);
    Ok(())
}
