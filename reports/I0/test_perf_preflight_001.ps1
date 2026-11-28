# Test the exact license-check block without changing the admitted cache or running PresentMon.
$ErrorActionPreference = 'Stop'
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    (Join-Path $PSScriptRoot 'perf_smoke_001.ps1'), [ref]$null, [ref]$null)
$assignment = @($ast.EndBlock.Statements | Where-Object {
    $_ -is [System.Management.Automation.Language.AssignmentStatementAst] -and $_.Left.Extent.Text -eq '$notices'
})
$loop = @($ast.EndBlock.Statements | Where-Object {
    $_ -is [System.Management.Automation.Language.ForEachStatementAst] -and $_.Condition.Extent.Text -eq '$notices.Keys'
})
$launch = @($ast.FindAll({param($node)
    $node -is [System.Management.Automation.Language.CommandAst] -and $node.GetCommandName() -eq 'Start-Process'
},$true))
if ($assignment.Count -ne 1 -or $loop.Count -ne 1 -or $launch.Count -ne 1 -or
    $loop[0].Extent.EndOffset -ge $launch[0].Extent.StartOffset) {
    throw 'Cannot establish license check before any launch'
}
$verifyLicenses = [scriptblock]::Create("$($assignment[0].Extent.Text)`n$($loop[0].Extent.Text)")
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$privateCheck = Join-Path $root ('.cache/i0-perf-preflight-' + [guid]::NewGuid().ToString('N'))
$exe = Join-Path $privateCheck 'fixture.exe'
function Assert-RefusedLicense {
    try { & $verifyLicenses } catch {
        if ($_.Exception.Message -like 'Fixed license document required before execution:*') { return }
        throw
    }
    throw 'Invalid license files were accepted'
}
Assert-RefusedLicense
New-Item -ItemType Directory -Path $privateCheck | Out-Null
$files = @('LICENSE.txt','THIRD_PARTY.txt') | ForEach-Object { Join-Path $privateCheck $_ }
try {
    foreach ($file in $files) { Set-Content -LiteralPath $file -Value 'I0 invalid-hash fixture' }
    Assert-RefusedLicense
} finally {
    foreach ($file in $files) {
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    Remove-Item -LiteralPath $privateCheck
}
'Pass: missing and changed licenses fail closed before launcher; executable and ETW never started.'
