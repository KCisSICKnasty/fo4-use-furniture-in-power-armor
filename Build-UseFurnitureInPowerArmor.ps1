param(
    [string]$DataDir = "",
    [string]$OutDir = "",
    [switch]$EspOnly
)

$ErrorActionPreference = "Stop"
$Author = "kcissicknasty"
$builder = Join-Path $PSScriptRoot "build.py"

if (-not (Test-Path -LiteralPath $builder)) {
    throw "build.py not found: $builder"
}

if ([string]::IsNullOrWhiteSpace($DataDir)) {
    foreach ($candidate in @(
        "F:\SteamLibrary\steamapps\common\Fallout 4\Data",
        "C:\Program Files (x86)\Steam\steamapps\common\Fallout 4\Data",
        "D:\Games\Fallout 4\Data"
    )) {
        if (Test-Path -LiteralPath (Join-Path $candidate "Fallout4.esm")) {
            $DataDir = $candidate
            break
        }
    }
}

if ([string]::IsNullOrWhiteSpace($DataDir)) {
    throw "Fallout 4 Data directory not found. Pass -DataDir explicitly."
}

$argsList = @($builder, "--data", $DataDir)
if (-not [string]::IsNullOrWhiteSpace($OutDir)) {
    $argsList += @("--out", $OutDir)
}
if ($EspOnly) {
    $argsList += "--esp-only"
}

Write-Host "[$Author] Building UseFurnitureInPowerArmor from $DataDir"
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 @argsList
} else {
    & python @argsList
}
exit $LASTEXITCODE
