use std::process::ExitCode;
use wgame::demo::{self, Options};

fn main() -> ExitCode {
    match Options::parse(std::env::args().skip(1)) {
        Ok(options) => match demo::run(options) {
            bevy::app::AppExit::Success => ExitCode::SUCCESS,
            bevy::app::AppExit::Error(_) => ExitCode::FAILURE,
        },
        Err(e) => {
            eprintln!("wgame: {e}\n{}", demo::USAGE);
            ExitCode::FAILURE
        }
    }
}
