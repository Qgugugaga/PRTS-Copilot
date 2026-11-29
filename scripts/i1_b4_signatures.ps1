param([switch]$WithEmbedded)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../.cache/i1/b4-sign')).Path
$inputs = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root 'inputs.json') | ConvertFrom-Json
$out = Join-Path $root $(if ($WithEmbedded) { 'authenticode-embedded.jsonl' } else { 'authenticode.jsonl' })
if (Test-Path -LiteralPath $out) { throw 'Preserve the existing signature audit' }

function Get-LocalChain($certificate, $extra, $verifiedAt) {
    if ($null -eq $certificate) { return $null }
    $chain = [System.Security.Cryptography.X509Certificates.X509Chain]::new()
    try {
        $chain.ChainPolicy.RevocationMode = 'NoCheck'
        $chain.ChainPolicy.DisableCertificateDownloads = $true
        if ($extra) { $chain.ChainPolicy.ExtraStore.AddRange($extra) }
        if ($verifiedAt) { $chain.ChainPolicy.VerificationTime = $verifiedAt.UtcDateTime }
        $built = $chain.Build($certificate)
        return @{ validAtAudit = $built; statuses = @($chain.ChainStatus | ForEach-Object { [string]$_.Status });
            subjects = @($chain.ChainElements | ForEach-Object { @{ subject = $_.Certificate.Subject; thumbprint = $_.Certificate.Thumbprint } }) }
    } finally { $chain.Dispose() }
}

function Get-EmbeddedAuthenticode($path) {
    $bytes = [IO.File]::ReadAllBytes($path)
    $optional = [BitConverter]::ToInt32($bytes, 60) + 24
    if ([BitConverter]::ToUInt16($bytes, $optional) -ne 0x20b) { throw 'Expected PE32+' }
    $table = [BitConverter]::ToInt32($bytes, $optional + 112 + 32)
    if ($table -le 0 -or $table + 8 -gt $bytes.Length) { throw 'Invalid PE signature table' }
    $length = [BitConverter]::ToInt32($bytes, $table)
    if ($length -le 8 -or $table + $length -gt $bytes.Length -or [BitConverter]::ToUInt16($bytes, $table + 6) -ne 2) {
        throw 'Invalid embedded PKCS#7 bounds'
    }
    $cms = [Security.Cryptography.Pkcs.SignedCms]::new()
    $cms.Decode([byte[]]$bytes[($table + 8)..($table + $length - 1)])
    $tsAttr = @($cms.SignerInfos[0].UnsignedAttributes | Where-Object { $_.Oid.Value -eq '1.3.6.1.4.1.311.3.3.1' })
    if ($tsAttr.Count -ne 1 -or $tsAttr[0].Values.Count -ne 1) { throw 'Expected one RFC3161 timestamp' }
    $token = [Security.Cryptography.Pkcs.SignedCms]::new()
    $token.Decode($tsAttr[0].Values[0].RawData)
    $token.CheckSignature($true)
    $reader = [System.Formats.Asn1.AsnReader]::new([ReadOnlyMemory[byte]]::new($token.ContentInfo.Content), [System.Formats.Asn1.AsnEncodingRules]::DER)
    $sequence = $reader.ReadSequence()
    $null = $sequence.ReadInteger()
    $null = $sequence.ReadObjectIdentifier()
    $null = $sequence.ReadEncodedValue()
    $null = $sequence.ReadInteger()
    return @{ signer = $cms.Certificates; timestamp = $token.Certificates; time = $sequence.ReadGeneralizedTime() }
}

foreach ($row in $inputs.pe_files) {
    $path = (Resolve-Path -LiteralPath (Join-Path $root $row.path)).Path
    if (-not $path.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase) -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $row.sha256) { throw 'PE path or hash changed' }
    $sig = Get-AuthenticodeSignature -LiteralPath $path
    $extra = if ($WithEmbedded -and $sig.Status -eq 'Valid') { Get-EmbeddedAuthenticode $path } else { @{} }
    $record = [ordered]@{ path = $row.path; sha256 = $row.sha256; status = [string]$sig.Status; signed = $null -ne $sig.SignerCertificate;
        message = $sig.StatusMessage; subject = $sig.SignerCertificate.Subject; thumbprint = $sig.SignerCertificate.Thumbprint;
        timestampSubject = $sig.TimeStamperCertificate.Subject; timestampThumbprint = $sig.TimeStamperCertificate.Thumbprint;
        timestampCertificateNotBefore = $sig.TimeStamperCertificate.NotBefore; timestampCertificateNotAfter = $sig.TimeStamperCertificate.NotAfter;
        signerChain = Get-LocalChain $sig.SignerCertificate $extra.signer $extra.time;
        timestampChain = Get-LocalChain $sig.TimeStamperCertificate $extra.timestamp $extra.time;
        independentRevocationCheck = 'Not Run'; exactSigningTime = if ($extra.time) { $extra.time.ToString('o') } else { 'Not Run' } }
    $record | ConvertTo-Json -Depth 10 -Compress | Add-Content -LiteralPath $out -Encoding utf8
    if ($sig.Status -eq 'HashMismatch') { throw "Authenticode hash mismatch in $($row.path)" }
}
Get-Content -LiteralPath $out | ForEach-Object { $_ | ConvertFrom-Json } | Group-Object status | Select-Object Name,Count
