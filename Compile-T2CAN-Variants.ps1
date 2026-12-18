[CmdletBinding()]
param(
    [string]$ProjectPath = '',
    [string]$ArduinoCli = 'arduino-cli',
    [string]$Python = 'python',
    [string]$OutputRoot = '',
    [int]$Jobs = 0,
    [switch]$DryRun,
    [switch]$PrepareOnly,
    [switch]$AllowZlib
)

$ErrorActionPreference = 'Stop'
# Arduino CLI uses all detected CPU cores when --jobs is 0. Pass -Jobs 4 to
# cap memory use if a full ESP32 build makes the machine sluggish.
if ($Jobs -lt 0) { throw '-Jobs must be 0 (automatic) or a positive integer.' }
# Keep Python's UTF-8 build messages (including Chinese dashboard diagnostics)
# readable in Windows PowerShell, whose default console encoding may be GBK.
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$env:PYTHONUTF8 = '1'
if ([string]::IsNullOrWhiteSpace($ProjectPath)) {
    if (@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.ino' -File).Count -eq 1) {
        $ProjectPath = $PSScriptRoot
    } else {
        $candidates = @(Get-ChildItem -LiteralPath $PSScriptRoot -Directory |
            Where-Object { $_.Name -like 'T2CAN*' -and
                @(Get-ChildItem -LiteralPath $_.FullName -Filter '*.ino' -File).Count -eq 1 })
        if ($candidates.Count -ne 1) {
            throw 'Specify -ProjectPath with the T2CAN project folder (one root .ino required).'
        }
        $ProjectPath = $candidates[0].FullName
    }
}
$sketch = (Resolve-Path -LiteralPath $ProjectPath).ProviderPath
$sketchFiles = @(Get-ChildItem -LiteralPath $sketch -Filter '*.ino' -File)
if ($sketchFiles.Count -ne 1) { throw 'Expected exactly one root .ino file.' }
foreach ($required in @('web/dashboard_source_en.html', 'web/dashboard_source_zh.html', 'tools/_internal/build_dashboard.py')) {
    if (!(Test-Path -LiteralPath (Join-Path $sketch $required) -PathType Leaf)) {
        throw "Missing project file: $required"
    }
}
if ([string]::IsNullOrWhiteSpace($OutputRoot)) { $OutputRoot = Join-Path $sketch 'build_variants' }
$output = [System.IO.Path]::GetFullPath($OutputRoot).TrimEnd('\', '/')
$projectFull = [System.IO.Path]::GetFullPath($sketch).TrimEnd('\', '/')
# Final-Build is the one artifact directory, shared with tools/release.py, so
# both entry points emit the same file names in the same place.
$finalBuild = Join-Path $sketch 'Final-Build'
if ($projectFull -ieq $output -or $projectFull.StartsWith($output + '\', [System.StringComparison]::OrdinalIgnoreCase) -or
    $output -ieq $finalBuild -or $output.StartsWith($finalBuild + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'OutputRoot must not be the project, an ancestor of it, or Final-Build.'
}
$pythonExe = (Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
# The dashboard header is gzip'd with zopfli when importable and with zlib-9
# otherwise; the two differ by 3-4 KB, which would make this build differ from
# tools/release.py for no reason. Refuse by default.
& $pythonExe -c 'import zopfli' 2>$null
if ($LASTEXITCODE -ne 0 -and !$DryRun) {
    if (!$AllowZlib) {
        throw "Python '$pythonExe' cannot 'import zopfli'. Run '$pythonExe -m pip install -r tools/requirements-dashboard.txt' so the image matches tools/release.py, or pass -AllowZlib to accept a zlib-compressed (bigger) image."
    }
    Write-Warning 'zopfli missing: the embedded dashboard falls back to zlib-9 and this build will be 3-4 KB larger than a tools/release.py image.'
}
if (!$PrepareOnly) {
    $cliCommand = Get-Command $ArduinoCli -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cliCommand) {
        $cli = $cliCommand.Source
    } elseif ($ArduinoCli -eq 'arduino-cli' -and (Test-Path -LiteralPath "$env:ProgramFiles\Arduino CLI\arduino-cli.exe" -PathType Leaf)) {
        # Support the default Windows installer location even when this shell
        # has not reloaded its PATH since Arduino CLI was installed.
        $cli = "$env:ProgramFiles\Arduino CLI\arduino-cli.exe"
    } else {
        throw "Arduino CLI '$ArduinoCli' was not found. Install it or pass -ArduinoCli with its full path."
    }
} else { $cli = $ArduinoCli }
$sketchName = $sketchFiles[0].Name
$firmwareName = $sketchFiles[0].BaseName

# Artifact names carry FW_VERSION verbatim ("ws2ch-1.0"), exactly like
# tools/release.py: <sketch>.<version>.<lang>.{OTA,FULLFLASH.merged}.bin.
# Parsed from the sketch so the version has one source of truth.
$versionMatch = [regex]::Match((Get-Content -Raw -LiteralPath $sketchFiles[0].FullName),
    '(?m)^#define\s+FW_VERSION\s+"(?:v)?([^"]+)"')
if (-not $versionMatch.Success) { throw "FW_VERSION not found in $sketchName" }
$version = $versionMatch.Groups[1].Value

# Exact menu settings from the ESP32S3 Dev Module screenshot. Unspecified
# options (CPU and flash mode) retain the installed board defaults.
$options = 'FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,CDCOnBoot=cdc,DFUOnBoot=default,MSCOnBoot=default,DebugLevel=none,EraseFlash=none,EventsCore=1,LoopCore=1,JTAGAdapter=default,UploadMode=default'
# Waveshare ESP32-S3-CAN-2CH / -2CH-U: ESP32-S3R8 (16 MB flash + 8 MB octal
# PSRAM). PSRAM=opi must be explicit or the board menu default (quad) breaks
# the firmware's SPIRAM heap.
# This build is Waveshare-only; there is no T-2CAN target in this repository.
$options += ',PSRAM=opi'
$extraFlags = '-DBOARD_WAVESHARE_S3_CAN_2CH'
$fqbn = "esp32:esp32:esp32s3:$options"
$runRoot = Join-Path $output ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-ws2ch-' + [guid]::NewGuid().ToString('N').Substring(0,8))
$failed = @()

# Python receives paths as arguments, never as executable source substitutions.
# Both languages are staged so the original dashboard/header stay untouched.
$prepareCode = @'
from pathlib import Path
import shutil, subprocess, sys
project, destination, output = map(lambda x: Path(x).resolve(), sys.argv[1:4])
language = sys.argv[4]
sketches = list(project.glob('*.ino'))
if len(sketches) != 1:
    raise SystemExit('Expected exactly one root .ino file')
excluded = {output, (project / 'Final-Build').resolve()}
skip = {'.git', 'build', 'build_variants', 'Final-Build', '__pycache__', '.pio',
        '.venv', 'venv', '.idea', '.vscode', 'docs', 'tests', 'assets', 'dist',
        'node_modules', '.pytest_cache', '.mypy_cache', '.ruff_cache'}
def ignore(directory, names):
    return [n for n in names if n in skip or (Path(directory) / n).is_symlink()
            or (Path(directory) / n).resolve() in excluded]
staged = destination / sketches[0].stem
shutil.copytree(project, staged, ignore=ignore)
source_file = 'dashboard_source_en.html' if language == 'en' else 'dashboard_source_zh.html'
subprocess.run([
    sys.executable, str(staged / 'tools/_internal/build_dashboard.py'),
    '--source', str(staged / 'web' / source_file),
    '--output', str(staged / 'index_html.h'),
], check=True)
print(staged)
'@

Write-Host "Project: $sketch"
Write-Host "Board:  Waveshare ESP32-S3-CAN-2CH (Waveshare-2CH target only)"
Write-Host "FQBN:   $fqbn"
foreach ($language in @('en', 'zh')) {
    $destination = Join-Path $runRoot $language
    $buildPath = Join-Path $destination 'build'
    $artifacts = Join-Path $destination 'firmware'
    $log = Join-Path $destination 'compile.log'
    $compileSketch = Join-Path (Join-Path $destination 'work') $firmwareName
    $otaName = "$firmwareName.$version.$language.OTA.bin"
    $fullName = "$firmwareName.$version.$language.FULLFLASH.merged.bin"
    $cliArgs = @('compile', '--fqbn', $fqbn, '--jobs', [string]$Jobs, '--build-path', $buildPath, '--output-dir', $artifacts)
    if ($extraFlags) {
        $cliArgs += @('--build-property', "compiler.cpp.extra_flags=$extraFlags")
    }
    $cliArgs += $compileSketch
    Write-Host "`n=== $language ==="
    Write-Host "OTA (0x10000):        $(Join-Path $finalBuild $otaName)"
    Write-Host "Full flash (0x0):     $(Join-Path $finalBuild $fullName)"
    if ($DryRun) {
        Write-Host 'Plan: isolated sketch copy, regenerate index_html.h for this language, then compile.'
        Write-Host ('Command: "{0}" {1}' -f $cli, (($cliArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '))
        continue
    }
    try {
        New-Item -ItemType Directory -Path $destination, $buildPath, $artifacts -Force | Out-Null
        $prepared = & $pythonExe -c $prepareCode $sketch (Join-Path $destination 'work') $output $language
        if ($LASTEXITCODE -ne 0) { throw "Dashboard preparation failed (exit $LASTEXITCODE)." }
        $prepared | ForEach-Object { Write-Host $_ }
        if ($PrepareOnly) { continue }
        $previousPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $cli @cliArgs 2>&1 | Tee-Object -FilePath $log
            $result = $LASTEXITCODE
        } finally { $ErrorActionPreference = $previousPreference }
        if ($result -ne 0) { throw "Compiler exit $result. Log: $log" }
        # Both images come straight from the compiler output: the app bin, and the
        # esp32 core's own 16 MiB merge (bootloader 0x0 / partitions 0x8000 /
        # boot_app0 0xe000 / app 0x10000, padded to the whole flash).
        $publishFiles = @(
            @{ Source = "$sketchName.bin"; Target = $otaName; Bytes = 0 },
            @{ Source = "$sketchName.merged.bin"; Target = $fullName; Bytes = 16MB }
        )
        foreach ($file in $publishFiles) {
            $original = Join-Path $artifacts $file.Source
            if (!(Test-Path -LiteralPath $original -PathType Leaf) -or (Get-Item -LiteralPath $original).Length -eq 0) {
                throw "Missing or empty compiler output: $original"
            }
            if ($file.Bytes -gt 0 -and (Get-Item -LiteralPath $original).Length -ne $file.Bytes) {
                throw "$original is $((Get-Item -LiteralPath $original).Length) bytes, expected $($file.Bytes) (full 16 MiB image)."
            }
        }
        New-Item -ItemType Directory -Path $finalBuild -Force | Out-Null
        foreach ($file in $publishFiles) {
            Copy-Item -LiteralPath (Join-Path $artifacts $file.Source) -Destination (Join-Path $finalBuild $file.Target) -Force
        }
        Write-Host "SUCCESS: $language. OTA and fullflash written to $finalBuild" -ForegroundColor Green
        Write-Host "         note: Final-Build/manifest.json is written by tools/release.py only; this run did not touch it."
    } catch {
        $failed += $language
        Write-Host "FAILED: $language. $_" -ForegroundColor Red
    }
}
if ($failed.Count -gt 0) { Write-Host ('Failed: ' + ($failed -join ', ')) -ForegroundColor Red; exit 1 }
if ($DryRun) { Write-Host "`nDry run complete. No files changed and no compilation started." }
elseif ($PrepareOnly) { Write-Host "`nBoth language sketches prepared without compiling: $runRoot" }
else { Write-Host "`nBoth variants compiled. Final binaries: $finalBuild. Logs and work files: $runRoot" }
exit 0
