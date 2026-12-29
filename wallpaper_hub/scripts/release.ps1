# Windows PowerShell 5.1+. Package an already built EXE; never install dependencies.
[CmdletBinding(DefaultParameterSetName = 'Unsigned')]
param(
    [Parameter(ParameterSetName = 'Unsigned')]
    [Parameter(ParameterSetName = 'Sign')]
    [string]$Iscc = 'ISCC.exe',

    [Parameter(Mandatory, ParameterSetName = 'Sign')]
    [switch]$Sign,
    [Parameter(Mandatory, ParameterSetName = 'Sign')]
    [ValidatePattern('^[^"$\r\n]+$')]
    [string]$Publisher,
    [Parameter(Mandatory, ParameterSetName = 'Sign')]
    [ValidatePattern('^https?://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$')]
    [string]$TimestampUrl
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath "$root\release\VERSION" -Raw -Encoding Ascii).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Invalid release/VERSION' }

function Assert-Version([string]$Path) {
    $info = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($Path)
    if ($info.ProductVersion -ne $version -or $info.FileVersion -ne $version) {
        throw "Expected product and file version $version in $Path. Rebuild before packaging."
    }
}

$source = "$root\dist\WallpaperHub.exe"
Assert-Version $source
$compiler = (Get-Command $Iscc -CommandType Application).Source
$mode = 'unsigned'
if ($Sign) {
    # The public publisher name is a selector, not a secret. No /a, PFX or store enumeration.
    if ([string]::IsNullOrWhiteSpace($Publisher)) { throw 'Publisher is required' }
    $tool = (Get-Command signtool.exe -CommandType Application).Source
    if ($tool.Contains('$')) { throw 'Inno Setup cannot expand this SignTool path safely' }
    $mode = 'sign-requested'
}

# Never overwrite an archived installer, or sign the original PyInstaller output.
$output = "$root\dist\trial\$version\$mode"
if (Test-Path -LiteralPath $output) { throw "Archive or move existing output first: $output" }
$stage = "$output.partial"
New-Item -ItemType Directory -Path $stage | Out-Null
$app = "$stage\WallpaperHub.exe"
Copy-Item -LiteralPath $source -Destination $app
$name = "WallpaperHub-Trial-$version-$mode"
$options = @("/DAppExe=$app", "/DAppVersion=$version", "/O$stage", "/F$name")
if ($Sign) {
    & $tool sign /fd SHA256 /n $Publisher /tr $TimestampUrl /td SHA256 $app
    if ($LASTEXITCODE -ne 0) { throw 'Application signing failed' }
    # ISCC expands $q (quote) and $f (quoted target path) for Setup and Uninstall.
    $command = '$q{0}$q sign /fd SHA256 /n $q{1}$q /tr {2} /td SHA256 $f' -f $tool, $Publisher, $TimestampUrl
    $options += @('/DSignRelease', "/Swhtrusted=$command")
}
& $compiler @options "$root\release\WallpaperHub.iss"
if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed' }

$installer = "$stage\$name.exe"
Assert-Version $installer
Get-FileHash -LiteralPath $app, $installer -Algorithm SHA256 | ForEach-Object {
    '{0}  {1}' -f $_.Hash, (Split-Path -Leaf $_.Path)
} | Set-Content -LiteralPath "$stage\SHA256SUMS.txt" -Encoding Ascii
Rename-Item -LiteralPath $stage -NewName $mode
Write-Host "Candidate only; complete docs\windows-release.md checks before distribution: $output"
