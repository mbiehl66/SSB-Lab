//! What this program keeps, in the application's folder.

use std::io::Write;
use std::path::{Path, PathBuf};

/// `~/Music/SSB Speech Lab`, as in the application.
pub fn folder() -> Result<PathBuf, String> {
    let folder = std::env::var_os("SSB_LAB_DATA_DIR").map(PathBuf::from).or_else(|| Some(home()?.join("Music/SSB Speech Lab")));
    let folder = folder.ok_or("no home folder for the settings")?;
    std::fs::create_dir_all(&folder).map_err(|e| format!("{}: {e}", folder.display()))?;
    Ok(folder)
}

pub fn home() -> Option<PathBuf> {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from)
}

/// Writes a file that only this user can read.
pub fn write_private(file: &Path, text: &str) -> Result<(), String> {
    let mut options = std::fs::OpenOptions::new();
    options.write(true).create(true).truncate(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    options.open(file).and_then(|mut f| f.write_all(text.as_bytes())).map_err(|e| format!("{}: {e}", file.display()))
}

/// The application's access key, so that both use the same one.
pub fn access_key() -> Result<String, String> {
    let file = folder()?.join("access-key.txt");
    if let Ok(key) = std::fs::read_to_string(&file) {
        if !key.trim().is_empty() {
            return Ok(key.trim().to_string());
        }
    }
    let mut random = [0u8; 12];
    getrandom::fill(&mut random).map_err(|e| e.to_string())?;
    let key: String = random.iter().map(|b| format!("{b:02x}")).collect();
    write_private(&file, &format!("{key}\n"))?;
    Ok(key)
}

const INPUT: &str = "radio-input.txt";

/// The audio input that was chosen by hand; empty if there was none.
pub fn chosen_input() -> String {
    let text = folder().and_then(|f| std::fs::read_to_string(f.join(INPUT)).map_err(|e| e.to_string()));
    text.unwrap_or_default().trim().to_string()
}

pub fn choose_input(name: &str) -> Result<(), String> {
    let file = folder()?.join(INPUT);
    std::fs::write(&file, format!("{}\n", name.trim())).map_err(|e| format!("{}: {e}", file.display()))
}
