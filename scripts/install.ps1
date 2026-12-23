# Installs or updates Jobbuffet on Windows, for this user only:   irm <address of this file> | iex
# Removes it and keeps your data:                                 & ([scriptblock]::Create((irm <address of this file>))) -Uninstall
# Add -DeleteData to remove your data too. $env:JOBBUFFET_URL names another place holding SHA256SUMS and the app; the desktop
# workflow writes the default, its own repository's releases, into the copy it uploads.
param([switch] $Uninstall, [switch] $DeleteData)

& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue' # the progress bar makes Windows PowerShell download many times slower
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $url = if ($env:JOBBUFFET_URL) { $env:JOBBUFFET_URL } else { '@RELEASES@' }
  $app = Join-Path $env:LOCALAPPDATA 'Programs\jobbuffet'
  $data = Join-Path $env:LOCALAPPDATA 'Jobbuffet'

  # asks the app to quit, then waits for its server to finish writing
  function Close-App {
    $running = { Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("$app\") } }
    & $running | Where-Object MainWindowHandle | ForEach-Object { [void] $_.CloseMainWindow() }
    for ($tries = 0; (& $running) -and $tries -lt 40; $tries++) { Start-Sleep -Milliseconds 500 }
    if (& $running) { throw 'Jobbuffet is still open. Quit it, then run this again.' }
  }

  if ($Uninstall) {
    Close-App
    # a copy installed elsewhere uses the same data
    if ($DeleteData -and (Get-Process | Where-Object Path -like '*\resources\server\python\python*.exe')) {
      throw 'Another copy of the app is open. Quit it, then run this again. Nothing was removed.'
    }
    $remover = Join-Path $app 'Uninstall Jobbuffet.exe'
    if (Test-Path $remover) { Start-Process $remover -ArgumentList '/S' -Wait }
    if ($DeleteData) {
      if (Test-Path $data) { Remove-Item $data -Recurse -Force }
      return 'Jobbuffet and its data are removed.'
    }
    return "Jobbuffet is removed. Your data is still in $data"
  }

  $temp = New-Item -ItemType Directory (Join-Path ([IO.Path]::GetTempPath()) "jobbuffet-$([guid]::NewGuid())")
  try {
    $sums = Join-Path $temp 'SHA256SUMS'
    Invoke-WebRequest "$url/SHA256SUMS" -OutFile $sums -UseBasicParsing
    $found = Select-String -Path $sums -Pattern '^([0-9a-f]{64})  (Jobbuffet-[0-9A-Za-z.-]+-win-x64\.exe)$' | Select-Object -First 1
    if (-not $found) { throw 'That release has no Windows app.' }
    $sum, $file = $found.Matches[0].Groups[1, 2].Value
    $setup = Join-Path $temp $file
    Write-Host "Downloading $file"
    Invoke-WebRequest "$url/$file" -OutFile $setup -UseBasicParsing
    if ((Get-FileHash $setup -Algorithm SHA256).Hash -ne $sum) { throw 'The download does not match its checksum. Nothing was installed.' }
    Close-App
    $done = Start-Process $setup -ArgumentList '/S' -Wait -PassThru
    if ($done.ExitCode) { throw "The installer failed with exit code $($done.ExitCode)." }
  } finally {
    Remove-Item $temp -Recurse -Force
  }
  Start-Process (Join-Path $app 'Jobbuffet.exe')
  'Jobbuffet is in the Start menu and is opening. Run this again to update it.'
}
