param([string]$ExplicitPath = '')
if ($ExplicitPath) {
    if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Leaf)) { throw "FreeCAD executable not found: $ExplicitPath" }
    return (Resolve-Path -LiteralPath $ExplicitPath).Path
}
$cmd = Get-Command FreeCAD.exe -ErrorAction SilentlyContinue
if ($cmd) { return $cmd.Source }
$roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs", "$env:LOCALAPPDATA\FreeCAD", 'C:\FreeCAD') | Where-Object { $_ -and (Test-Path $_) }
$candidates = foreach ($r in $roots) {
    Get-Item "$r\FreeCAD.exe", "$r\bin\FreeCAD.exe", "$r\FreeCAD*\bin\FreeCAD.exe", "$r\FreeCAD*\FreeCAD.exe" -ErrorAction SilentlyContinue
}
$best = $candidates | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($best) { return $best.FullName }
