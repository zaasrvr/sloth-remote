//! Tells the owner of the support server that someone opened the app and wants help.
//!
//! Only the portable Windows app does this, and only when the server is part of its
//! file name. It sends this PC's ID and computer name, once per launch, and the home
//! page tells the person about it.

#[cfg(windows)]
use hbb_common::tokio;
use std::sync::atomic::{AtomicU8, Ordering};

const IDLE: u8 = 0;
const SENDING: u8 = 1;
const SENT: u8 = 2;
const FAILED: u8 = 3;

static STATE: AtomicU8 = AtomicU8::new(IDLE);

/// What the home page should show; empty means nothing.
pub fn status() -> &'static str {
    match STATE.load(Ordering::SeqCst) {
        SENDING => "sending",
        SENT => "sent",
        FAILED => "failed",
        _ => "",
    }
}

/// Called whenever the ID server confirms that this PC is registered.
pub fn on_registered() {
    #[cfg(windows)]
    {
        if STATE.load(Ordering::SeqCst) != IDLE || crate::platform::is_installed() {
            return;
        }
        let host = match crate::platform::get_license_from_exe_name() {
            Ok(lic) if !lic.host.is_empty() => lic.host,
            _ => return,
        };
        if STATE
            .compare_exchange(IDLE, SENDING, Ordering::SeqCst, Ordering::SeqCst)
            .is_ok()
        {
            std::thread::spawn(move || send(host));
        }
    }
}

#[cfg(windows)]
#[tokio::main(flavor = "current_thread")]
async fn send(host: String) {
    use hbb_common::{config::Config, log, sleep};

    let host = host.split(':').next().unwrap_or_default().to_owned();
    let url = format!("https://{host}/support/request");
    let body = serde_json::json!({
        "id": Config::get_id(),
        "name": crate::common::hostname(),
    })
    .to_string();
    for attempt in 1..=3 {
        match crate::common::post_request_with_status(url.clone(), body.clone(), "").await {
            Ok((200, _)) => {
                log::info!("Support request sent");
                STATE.store(SENT, Ordering::SeqCst);
                return;
            }
            Ok((status, _)) => log::warn!("Support request {attempt}/3: HTTP {status}"),
            Err(err) => log::warn!("Support request {attempt}/3: {err}"),
        }
        if attempt < 3 {
            sleep(3.0).await;
        }
    }
    STATE.store(FAILED, Ordering::SeqCst);
}
