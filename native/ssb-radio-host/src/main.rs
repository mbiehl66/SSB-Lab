//! SSB Speech Lab for the computer at the radio: filters the radio's sound and
//! shows the interface on any computer of the network. See README.md.

mod app;
mod dsp;
mod engine;
mod input;
mod net;
mod render;
mod rig;
mod server;
mod session;
mod settings;
mod share;

use std::net::TcpListener;
use std::process::Stdio;
use std::sync::Arc;

const HELP: &str = "Use:
  ssb-radio-host                     the SSB Speech Lab interface with the filters of this program
  ssb-radio-host --app FOLDER        the application is installed in this folder
  ssb-radio-host --app-radio         the application controls the radio, not this program
  ssb-radio-host --simple            only a simple test page, without the application
  ssb-radio-host --device \"NAME\"     simple test page with this audio input
  ssb-radio-host --file SOUND.wav    simple test page with a 48 kHz WAV file instead of the radio
  ssb-radio-host devices             list the audio inputs
Options: --port NUMBER (50040), --local (no access from other computers), --no-browser (do not open the page)";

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
    let mut its_radio = false;
    let mut port = 50040u16;
    let mut address = "0.0.0.0";
    let mut browser = std::env::var_os("SSB_LAB_NO_BROWSER").is_none_or(|v| v.is_empty());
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
            "--app-radio" => its_radio = true,
            "--app" => folder = Some(value()?.into()),
            "--port" => port = value()?.parse().map_err(|_| "--port needs a number")?,
            "--no-browser" => browser = false,
            "--local" => address = "127.0.0.1",
            _ => return Err(HELP.into()),
        }
    }
    println!("SSB Speech Lab, Rust test version {}", env!("CARGO_PKG_VERSION"));
    let key = settings::access_key()?;
    let page = format!("http://127.0.0.1:{port}/");
    let listener = match TcpListener::bind((address, port)) {
        Ok(listener) => listener,
        Err(_) if app::program_runs(port) => {
            println!("This program is already running: {page}");
            if browser {
                open_page(&page);
            }
            return Ok(());
        }
        Err(e) => return Err(format!("Port {port} is not available. Is this program already running? ({e})")),
    };
    let network = server::lan_address().filter(|_| address == "0.0.0.0");
    let tls = net::certificate(&settings::folder()?, network);
    if let Err(e) = &tls {
        eprintln!("No encrypted connection: {e}");
    }
    let tls = tls.ok();
    let app = if simple.is_none() { app::start(folder, its_radio, port)? } else { None };
    let site = match app {
        Some(started) => {
            let scheme = if tls.is_some() { "https" } else { "http" };
            let address = network.map_or(String::new(), |ip| format!("{scheme}://{ip}:{port}/?key={key}"));
            let rig = started.radio_here.then(|| rig::Rig::new(started.folder.clone()));
            if let Some(rig) = &rig {
                rig.start();
            }
            let started = Arc::new(started);
            let end = ending(started.clone(), rig.clone());
            let on_signal = end.clone();
            ctrlc::set_handler(move || on_signal()).map_err(|e| e.to_string())?;
            let (watched, radio) = (started.clone(), rig.clone());
            std::thread::spawn(move || {
                while !watched.ended() {
                    std::thread::sleep(std::time::Duration::from_millis(500));
                }
                // Its transmitters can no longer end a transmission.
                radio.iter().for_each(|r| r.release());
                println!("The SSB Speech Lab application has ended. Start this program again.");
            });
            let share = share::Share::new(started.app, rig);
            server::Site::App { app: started.app, pages: session::Pages::new(share), address, end: Box::new(move || end()) }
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
    println!("\nOn this computer:       {page}");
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
    if browser {
        // The connection waits at the open port until serve() accepts it.
        open_page(&page);
    }
    server::serve(listener, site, key, tls);
    Ok(())
}

/// Opens the interface in the standard browser of this computer.
fn open_page(address: &str) {
    let (program, before): (&str, &[&str]) = if cfg!(target_os = "macos") {
        ("/usr/bin/open", &[])
    } else if cfg!(windows) {
        ("rundll32", &["url.dll,FileProtocolHandler"])
    } else {
        ("xdg-open", &[])
    };
    let mut command = std::process::Command::new(program);
    command.args(before).arg(address).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    // Ctrl+C in this window must not also close a browser that was started here.
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(&mut command, 0);
    match command.spawn() {
        Ok(mut child) => {
            std::thread::spawn(move || child.wait());
        }
        Err(_) => println!("No browser could be opened. Open the first address above yourself."),
    }
}

/// Ends everything, however the program is asked to end: the transmission first,
/// then the application, then the radio connection that it needs until then.
fn ending(started: Arc<app::Started>, rig: Option<Arc<rig::Rig>>) -> Arc<dyn Fn() + Send + Sync> {
    let once = std::sync::Once::new();
    Arc::new(move || {
        once.call_once(|| {
            println!("Stopping...");
            rig.iter().for_each(|r| r.no_more_keying());
            started.end();
            rig.iter().for_each(|r| r.end());
            std::process::exit(0);
        });
    })
}
