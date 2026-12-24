#requires -Version 7.4
[CmdletBinding()]
param([Parameter(Mandatory)][string]$BuildRoot)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$publicKey = (Get-Content "$PSScriptRoot/windows.pub" -Raw).Trim()
if ([Text.Encoding]::ASCII.GetString([Convert]::FromBase64String($publicKey)) -notmatch '(?m)^RW[A-Za-z0-9+/]{54}$') { throw 'Invalid Arc Forge public key' }
if (!$IsWindows -or [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') { throw 'Requires x64 Windows' }
$release = Get-Content "$PSScriptRoot/release.json" -Raw | ConvertFrom-Json
if ($release.upstreamCommit -notmatch '^[a-f0-9]{40}$' -or $release.upstreamTag -notmatch '^v\d+\.\d+\.\d+$' -or $release.version -notmatch '^\d+\.\d+\.\d+-arcforge\.\d+$') { throw 'Invalid release pin' }
$root = (New-Item $BuildRoot -ItemType Directory).FullName
$env:TEMP = $env:TMP = (New-Item "$root/tmp" -ItemType Directory).FullName
$env:npm_config_cache = "$root/npm"
$env:PNPM_HOME = "$root/pnpm"
if ($env:TAURI_SIGNING_PRIVATE_KEY -or $env:TAURI_SIGNING_PRIVATE_KEY_PATH) { throw 'Run builds outside the signing environment' }
$owner = git -C $PSScriptRoot rev-parse HEAD
if (git -C $PSScriptRoot status --porcelain -- .) { throw 'Commit build inputs first' }
git -c core.longpaths=true -c core.autocrlf=false clone --depth 1 --branch $release.upstreamTag https://github.com/openclaw/openclaw.git "$root/src"
Push-Location "$root/src"
try {
    if ((git rev-parse HEAD) -ne $release.upstreamCommit) { throw 'Upstream tag changed' }
    git apply "$PSScriptRoot/webview2.patch"
    Copy-Item "$PSScriptRoot/arcforge_updates.rs" apps/linux/src-tauri/src/arcforge_updates.rs
    if ((pnpm --version) -ne '12.15.0') { throw 'Use the pinned pnpm version' }
    pnpm install --frozen-lockfile --store-dir "$root/store"
    node apps/linux/scripts/stage-runtime.mjs
    Set-Location apps/linux/src-tauri
    $manifest = Get-Content target/desktop-runtime/manifest.json -Raw | ConvertFrom-Json
    if ($manifest.platform -ne 'windows' -or $manifest.arch -ne 'x64' -or !$manifest.authenticodeSigned -or $manifest.testOnly -or !$manifest.runtime.entry) { throw 'Missing Windows runtime' }
    $env:ARCFORGE_DESKTOP_RUNTIME_VERSION = $release.upstreamTag.Substring(1)
    $env:TAURI_CONFIG = @{version=$release.version;productName='Arc Forge OpenClaw Windows';identifier='au.arcforge.openclaw.windows';plugins=@{updater=@{pubkey=$publicKey;endpoints=@('https://github.com/arcforgelabs/openclaw/releases/download/windows-stable/latest-windows.json')}};bundle=@{icon=@('icons/icon.ico');createUpdaterArtifacts=$false;windows=@{nsis=@{installMode='currentUser'}}}} | ConvertTo-Json -Depth 8 -Compress
    cargo build --locked --release --features tauri/custom-protocol
    cargo test --locked --release --features tauri/custom-protocol --bin openclaw-desktop
    cargo test --locked --release --features tauri/custom-protocol --bin openclaw-desktop arcforge_webview2_smoke -- --ignored
    # The signing job runs separately. Build scripts never receive signing credentials.
    $configPath = "$root/arc-windows.json"
    $env:TAURI_CONFIG | Set-Content $configPath -Encoding utf8NoBOM
    Remove-Item Env:TAURI_CONFIG
    npm exec --yes --package=@tauri-apps/cli@2.13.1 -- tauri bundle --ci --bundles nsis --config $configPath --features tauri/custom-protocol
    $packages = @(Get-ChildItem target/release/bundle/nsis -Filter '*-setup.exe')
    if ($packages.Count -ne 1) { throw 'Expected one NSIS installer' }
    $installer = "$root/arc-forge-openclaw-windows_$($release.version)_x64-setup.exe"
    Copy-Item $packages[0].FullName $installer
    $output = New-Item "$root/ArcForgeOpenClaw" -ItemType Directory
    Copy-Item target/release/openclaw-desktop.exe "$output/ArcForgeOpenClaw.exe"
    Copy-Item target/desktop-runtime $output -Recurse
    Copy-Item target/installers/install-cli.sh,../../../LICENSE $output
    $archive = "$root/arc-forge-openclaw-windows_$($release.version)_x64.zip"
    tar.exe -a -cf $archive -C $root ArcForgeOpenClaw
    @{version=$release.version;track='windows-webview2';platformCommit=$owner;upstreamCommit=$release.upstreamCommit;sha256=(Get-FileHash $archive).Hash;installerSha256=(Get-FileHash $installer).Hash} | ConvertTo-Json | Set-Content "$root/build.json"
} finally { Pop-Location }
