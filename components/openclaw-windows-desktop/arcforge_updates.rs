//! Arc Forge desktop release policy. No Gateway connection or credentials.
use super::{current_action, run_check, schedule_auto_check, UpdateAction};
use std::time::Duration;
use tauri::{plugin, RunEvent, Wry};

pub(super) const RELEASE_URL: &str = "https://github.com/arcforgelabs/openclaw/releases";
pub(super) const ENDPOINT: &str =
    "https://github.com/arcforgelabs/openclaw/releases/download/windows-stable/latest-windows.json";
const PERIOD: Duration = Duration::from_secs(6 * 60 * 60);

pub(crate) fn init() -> plugin::TauriPlugin<Wry> {
    plugin::Builder::new("arcforge-updates")
        .on_event(|app, event| {
            if !matches!(event, RunEvent::Ready) || crate::test_profile::enabled() {
                return;
            }
            let app = app.clone();
            // Upstream guards its startup check against duplicate windows.
            schedule_auto_check(app.clone());
            std::thread::spawn(move || loop {
                std::thread::sleep(PERIOD);
                if current_action(&app) != UpdateAction::RestartToUpdate {
                    tauri::async_runtime::block_on(run_check(app.clone(), false));
                }
            });
        })
        .build()
}

pub(super) fn arcforge_asset(version: &str, url: &str) -> bool {
    let Some((date, revision)) = version.split_once("-arcforge.") else {
        return false;
    };
    let positive = |s: &str| {
        !s.starts_with('0') && s.bytes().all(|b| b.is_ascii_digit()) && s.parse::<u64>().is_ok()
    };
    date.split('.').count() == 3
        && date.split('.').all(positive)
        && positive(revision)
        && url == format!("{RELEASE_URL}/download/desktop-v{version}/arc-forge-openclaw-windows_{version}_x64-setup.exe")
}

#[test]
fn arcforge_requires_matching_release_asset() {
    let v = "2026.12.20-arcforge.2";
    let url = format!("{RELEASE_URL}/download/desktop-v{v}/arc-forge-openclaw-windows_{v}_x64-setup.exe");
    assert!(arcforge_asset(v, &url));
    assert!(!arcforge_asset(v, &url.replace("x64", "arm64")));
    assert!(!arcforge_asset(v, &url.replace("arcforgelabs", "other")));
    assert!(!arcforge_asset("2026.12.20-arcforge.3", &url));
    assert!(!arcforge_asset("2026.12.20", &url));
}
