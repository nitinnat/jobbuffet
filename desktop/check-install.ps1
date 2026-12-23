# Checks install.ps1 on a CI Windows against the build in desktop/dist/app. Never run it on a computer you use.
param([string] $Step)
$ErrorActionPreference = 'Stop'
if ($env:CI -ne 'true') { throw 'this installs, updates and deletes the app: CI only' }
$app = "$env:LOCALAPPDATA\Programs\jobbuffet"
$data = "$env:LOCALAPPDATA\Jobbuffet"
$builds = "$PSScriptRoot\dist\app"
$script = "$builds\install.ps1"
function Say($text) { Write-Host "[install] $text" }
function Wait-For($what, $check) {
  for ($tries = 0; $tries -lt 60; $tries++) { try { if (& $check) { return } } catch {}; Start-Sleep 1 }
  throw "gave up waiting for $what"
}
$served = { (Invoke-WebRequest "http://127.0.0.1:$(Get-Content "$data\port")/health" -UseBasicParsing).StatusCode -eq 200 }
$running = { Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("$app\") } }

$web = Start-Process python -ArgumentList '-m', 'http.server', '8099', '--bind', '127.0.0.1', '--directory', $builds -PassThru -WindowStyle Hidden
try {
  Wait-For 'the files' { (Invoke-WebRequest "$env:JOBBUFFET_URL/SHA256SUMS" -UseBasicParsing).StatusCode -eq 200 }

  if ($Step -eq 'uninstall') {
    & $script -Uninstall
    if ((Test-Path "$app\Jobbuffet.exe") -or -not (Test-Path "$data\data\marker")) { throw 'the uninstall left the app or took the data' }
    Say 'uninstalled, data kept'
    & $script
    Wait-For 'the app' $served
    & $script -Uninstall -DeleteData
    if ((Test-Path "$app\Jobbuffet.exe") -or (Test-Path $data)) { throw 'the uninstall left the app or the data' }
    Say 'uninstalled with its data'
    return
  }

  $sums = [IO.File]::ReadAllText("$builds\SHA256SUMS")
  [IO.File]::WriteAllText("$builds\SHA256SUMS", ('0' * 8) + $sums.Substring(8))
  try { & $script; $refused = $false } catch { $refused = $_ -match 'checksum' }
  [IO.File]::WriteAllText("$builds\SHA256SUMS", $sums)
  if (-not $refused -or (Test-Path $app)) { throw 'a wrong checksum was accepted' }
  Say 'a wrong checksum installs nothing'

  Get-Content $script -Raw | Invoke-Expression
  Wait-For 'the app' $served
  Say 'installed, opened by the installer and answering'
  Set-Content "$data\data\marker" ''
  & $script
  Wait-For 'the app' $served
  if (-not (Test-Path "$data\data\marker")) { throw 'the update took the data' }
  Say 'updated while open, data kept'
  Say "Start menu: $((Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter Jobbuffet*.lnk).Name)"

  $marked = { param($files) @($files | Where-Object { Get-Item $_.FullName -Stream Zone.Identifier -ErrorAction SilentlyContinue }).Count }
  $setup = (Get-ChildItem $builds -Filter *.exe)[0].Name
  Invoke-WebRequest "$env:JOBBUFFET_URL/$setup" -OutFile "$env:RUNNER_TEMP\$setup" -UseBasicParsing
  $count = (& $marked (Get-Item "$env:RUNNER_TEMP\$setup")) + (& $marked (Get-ChildItem $app -Recurse -File))
  if ($count) { throw "$count files carry Zone.Identifier" }
  Say 'no Zone.Identifier on the downloaded installer or any installed file'
  Say "signature: $((Get-AuthenticodeSignature "$app\Jobbuffet.exe").Status)"
  Say "SmartScreen setting: $((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer' -Name SmartScreenEnabled -ErrorAction SilentlyContinue).SmartScreenEnabled)"

  & $running | Where-Object MainWindowHandle | ForEach-Object { [void] $_.CloseMainWindow() }
  Wait-For 'the app to quit' { -not (& $running) }
  Say 'closing the window left no process'
} finally {
  Stop-Process $web
}
