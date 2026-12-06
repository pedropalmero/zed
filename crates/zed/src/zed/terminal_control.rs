//! Lets other programs control a Zed that runs in a terminal.
//!
//! They write lines to the Unix socket that `ZED_TERMINAL_SOCKET` names:
//! - `open PATH[:ROW[:COLUMN]]`
//! - `action NAME`, such as `action git_graph::Open`

use super::{OpenListener, RawOpenRequest};
use anyhow::{Context as _, Result};
use futures::{StreamExt as _, channel::mpsc};
use gpui::{App, AsyncApp};
use std::{
    io::{BufRead as _, BufReader, ErrorKind},
    os::unix::net::UnixListener,
    thread,
    time::Duration,
};
use util::ResultExt as _;

const ACTION_RETRY_INTERVAL: Duration = Duration::from_millis(100);
const ACTION_ATTEMPTS: usize = 150;

pub fn init(open_listener: OpenListener, cx: &mut App) -> Result<()> {
    let Some(path) = std::env::var_os("ZED_TERMINAL_SOCKET") else {
        return Ok(());
    };
    // An earlier Zed in the same terminal leaves its socket behind.
    if let Err(error) = std::fs::remove_file(&path)
        && error.kind() != ErrorKind::NotFound
    {
        return Err(error).context("removing the old control socket");
    }
    let listener = UnixListener::bind(&path).context("creating the control socket")?;

    let (commands_tx, mut commands) = mpsc::unbounded::<String>();
    thread::Builder::new()
        .name("TerminalControl".into())
        .spawn(move || {
            for stream in listener.incoming() {
                let Some(stream) = stream.log_err() else {
                    continue;
                };
                for command in BufReader::new(stream).lines() {
                    let Some(command) = command.log_err() else {
                        break;
                    };
                    if commands_tx.unbounded_send(command).is_err() {
                        return;
                    }
                }
            }
        })?;

    cx.spawn(async move |cx| {
        while let Some(command) = commands.next().await {
            match command.split_once(' ') {
                Some(("open", path)) => open_listener.open(RawOpenRequest {
                    urls: vec![format!("file://{}", urlencoding::encode(path))],
                    // Another window would cover the whole terminal.
                    open_behavior: Some(cli::OpenBehavior::Add),
                    ..Default::default()
                }),
                Some(("action", name)) => {
                    perform_action(name, cx).await.log_err();
                }
                _ => log::error!("unknown control command: {command}"),
            }
        }
    })
    .detach();
    Ok(())
}

async fn perform_action(name: &str, cx: &mut AsyncApp) -> Result<()> {
    let action = cx.update(|cx| cx.build_action(name, None))?;
    // Right after Zed starts, the project may still be opening, and Git actions don't exist until
    // its repository is found.
    for _ in 0..ACTION_ATTEMPTS {
        let performed = cx.update(|cx| {
            cx.active_window().is_some_and(|window| {
                window
                    .update(cx, |_, window, cx| {
                        let available = window.is_action_available(&*action, cx);
                        if available {
                            window.dispatch_action(action.boxed_clone(), cx);
                        }
                        available
                    })
                    .unwrap_or(false)
            })
        });
        if performed {
            return Ok(());
        }
        cx.background_executor().timer(ACTION_RETRY_INTERVAL).await;
    }
    anyhow::bail!("{name} isn't available")
}
