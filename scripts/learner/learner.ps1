# Do on Windows what a learner does: unpack the course, install uv, open a new terminal, solve an exercise.
#
# Usage: powershell -File learner.ps1 ZIP HOME_DIR
#   HOME_DIR  a folder to use as the learner's profile, or "" for the real one
# Writes messages.txt (what the exercise printed) to the current folder and a table to $env:GITHUB_STEP_SUMMARY.
# ASCII only: Windows PowerShell 5.1, the one a learner finds under "PowerShell", reads a file without BOM as ANSI.
param([string]$Zip, [string]$LearnerHome = "")

$ErrorActionPreference = "Continue"
$Zip = (Resolve-Path $Zip).Path
$messages = Join-Path (Get-Location) "messages.txt"
$script:bad = 0
$script:aliases = ""
$script:work = (Get-Location).Path
$utf8 = New-Object System.Text.UTF8Encoding $false
$exercise = "blocks\intro\ex_tickets_exercise.py"
$test = "uv run pytest --runxfail blocks/intro/test_ex_tickets_exercise.py"

function Add-Summary([string]$line) {
  if ($env:GITHUB_STEP_SUMMARY) { [IO.File]::AppendAllText($env:GITHUB_STEP_SUMMARY, "$line`n", $utf8) }
}
function Row([string]$name, [string]$value) {
  Write-Host "RESULT ${name}: $value"
  Add-Summary "| $name | $($value -replace '\|', '/' -replace '\r?\n', ' ') |"
}
# The output must hold the text.
function Expect([string]$name, [string]$text, [string]$output) {
  if ($output.Contains($text)) { Row $name "ok: $text" }
  else { Row $name "FAILED: no '$text'"; Write-Host $output; $script:bad = 1 }
}
# Run a command as in a new window: PATH comes from the registry, as Windows gives it to a new program.
function Terminal([string]$command) {
  $old = $env:Path
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + $script:aliases
  # From a file with a BOM and through cmd: errors arrive as the text of a window, and Cyrillic paths survive.
  $file = Join-Path $script:work "command.ps1"
  [IO.File]::WriteAllText($file, "[Console]::OutputEncoding = [Text.Encoding]::UTF8`n$command`n", (New-Object System.Text.UTF8Encoding $true))
  $out = (& cmd.exe /d /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$file`" 2>&1" | Out-String)
  $env:Path = $old
  return $out
}
# Run a command in a console window of its own and read what the window shows: a program writes there in another way
# than into a pipe, and a learner sees only the window.
function Window([string]$command) {
  $shown = Join-Path $script:work "window.txt"
  $file = Join-Path $script:work "window.ps1"
  $text = @"
`$raw = `$Host.UI.RawUI
`$raw.BufferSize = New-Object Management.Automation.Host.Size 150, 900
$command
`$area = New-Object Management.Automation.Host.Rectangle 0, 0, 149, `$raw.CursorPosition.Y
`$cells = `$raw.GetBufferContents(`$area)
`$lines = for (`$y = 0; `$y -lt `$cells.GetLength(0); `$y++) {
  (-join (0..149 | ForEach-Object { `$cells[`$y, `$_].Character })).TrimEnd()
}
[IO.File]::WriteAllLines('$shown', [string[]]`$lines)
"@
  [IO.File]::WriteAllText($file, $text, (New-Object System.Text.UTF8Encoding $true))
  $old = $env:Path
  $env:Path = $script:aliases.TrimStart(";") + ";" + $env:Path
  Start-Process powershell.exe -Wait -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$file`""
  $env:Path = $old
  if (Test-Path $shown) { return [IO.File]::ReadAllText($shown) } else { return "no window" }
}
function ReceivedBytes { (Get-NetAdapterStatistics | Measure-Object ReceivedBytes -Maximum).Maximum }
function FreeBytes([string]$path) { (Get-PSDrive $path.Substring(0, 1)).Free }
function MB($bytes) { "$([math]::Round($bytes / 1MB)) MB" }

[Console]::OutputEncoding = [Text.Encoding]::UTF8
# The runner has a Python that a learner has not: uv downloads one.
$env:UV_PYTHON_PREFERENCE = "only-managed"
# pytest prints longer lines when it sees a CI.
$env:CI = $null
$env:GITHUB_ACTIONS = $null
Add-Summary "### Windows, home ``$(if ($LearnerHome) { $LearnerHome } else { $env:USERPROFILE })``, PowerShell $($PSVersionTable.PSVersion)`n`n| Step | Result |`n| --- | --- |"
Row "uv before" (Terminal 'if (Get-Command uv -ErrorAction SilentlyContinue) { "present" } else { "none" }').Trim()

$down0 = ReceivedBytes; $free0 = FreeBytes $env:USERPROFILE
$installed = Terminal "winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements --disable-interactivity"
Write-Host $installed
Expect "winget" "uccessfully installed" $installed
$down1 = ReceivedBytes; $free1 = FreeBytes $env:USERPROFILE
$version = Terminal "uv --version"
Expect "new terminal: uv --version" "uv 0." $version
if (-not $version.Contains("uv 0.")) {
  # Go on, so that one run shows more than the first fault.
  Write-Host (Terminal "irm https://astral.sh/uv/install.ps1 | iex")
  Expect "second way: the official script" "uv 0." (Terminal "uv --version")
}

# winget works only in the real profile, so a made-up home starts here: uv, its cache and the course are in it.
$script:aliases = ";" + (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links")
if ($LearnerHome) {
  foreach ($part in "Downloads", "AppData\Local\Temp", "AppData\Roaming") {
    New-Item -ItemType Directory -Force (Join-Path $LearnerHome $part) | Out-Null
  }
  $env:USERPROFILE = $LearnerHome
  $env:LOCALAPPDATA = Join-Path $LearnerHome "AppData\Local"
  $env:APPDATA = Join-Path $LearnerHome "AppData\Roaming"
  $env:TEMP = Join-Path $env:LOCALAPPDATA "Temp"
  $env:TMP = $env:TEMP
}
$downloads = Join-Path $env:USERPROFILE "Downloads"
New-Item -ItemType Directory -Force $downloads | Out-Null

# "Extract All" in the Explorer makes a folder with the archive's name, and the course folder lies inside it.
Expand-Archive -Path $Zip -DestinationPath (Join-Path $downloads "sample-course-main")
$course = Join-Path $downloads "sample-course-main\sample-course-main"
Expect "unpacked, one folder inside another" "course.yaml" ((Get-ChildItem $course).Name -join " ")

Write-Host (Terminal "Get-Command uv | Format-List Source; uv cache dir; uv python dir")
Expect "wrong folder" "No such file or directory" (Terminal "cd ~; uv run python $exercise")
Expect "wrong folder: uv sync" 'No `pyproject.toml` found' (Terminal "cd ~; uv sync")

# "Copy as path" puts the path in quotes.
function Inside([string]$command) { Terminal "cd `"$course`"; $command" }
$first = Inside "uv run python $exercise"
Write-Host $first
Expect "program, wrong answer" "44444444 coins" $first
$down2 = ReceivedBytes; $free2 = FreeBytes $env:USERPROFILE

$wrong = Inside $test
Write-Host $wrong
Expect "test, wrong answer" "2 failed" $wrong
$why = -join [char[]](0x0427, 0x043E, 0x043C, 0x0443)
$window = Window "cd `"$course`"; $test"
Write-Host $window
Expect "test explains in Ukrainian, in a window" "${why}:" $window
Row "the same into a pipe" $(if ($wrong.Contains("${why}:")) { "readable" } else { "codes such as \u0427 (Python uses the old code page there)" })

$file = Join-Path $course $exercise
[IO.File]::WriteAllText($file, [IO.File]::ReadAllText($file).Replace("typed * 8", "int(typed) * 8"), $utf8)
Expect "program, right answer" "32 coins" (Inside "uv run python $exercise")
$right = Inside $test
Expect "test, right answer" "2 passed" $right

Row "download: uv" (MB ($down1 - $down0))
Row "download: Python and packages" (MB ($down2 - $down1))
Row "disk: uv" (MB ($free0 - $free1))
Row "disk: Python and packages" (MB ($free1 - $free2))
[IO.File]::WriteAllText($messages, "$wrong`n--- solved ---`n$right", $utf8)
exit $script:bad
