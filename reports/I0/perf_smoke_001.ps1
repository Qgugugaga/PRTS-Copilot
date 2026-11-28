param([long]$WindowHandle, [switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$exe = Join-Path $root '.cache/i0-tools/PERF-I0-001/PresentMon-2.3.1-x64.exe'
$procToken = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($procToken.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Standard-user execution only' }
$privileges = whoami /priv | Out-String
if ($privileges -match 'SeDebugPrivilege') { throw 'PERF-I0-001 requires a token without SeDebugPrivilege' }
$sig = Get-AuthenticodeSignature -LiteralPath $exe
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=Intel Corporation' -or
    (Get-Item -LiteralPath $exe).Length -ne 421312 -or $hash -ne '364e5d98d4d134bd54dd25c22ed2ca2f4883f8bc3ed6502bee0c151e3436d30c') {
    throw 'Approved binary trust check failed'
}
$notices = @{
    'LICENSE.txt'='01B3CC4017FA1978A5BB5B9B636AC32B68B7FE3F452B66982EA692F1163993C4'
    'THIRD_PARTY.txt'='B4E9CA6FE2E375BF197D6A1248CC72617396032C8A21BA3F98F42702198D07CB'
}
foreach($name in $notices.Keys) {
    $notice = Join-Path (Split-Path $exe -Parent) $name
    if (!(Test-Path -LiteralPath $notice -PathType Leaf) -or
        (Get-FileHash -LiteralPath $notice -Algorithm SHA256).Hash -ne $notices[$name]) {
        throw "Fixed license document required before execution: $name"
    }
}
if ($VerifyOnly) {
    [ordered]@{sha256=$hash; signature=[string]$sig.Status; license_hashes=$notices;
        process_started=$false; etw_started=$false} | ConvertTo-Json -Depth 3
    return
}
if ($WindowHandle -le 0) { throw 'A confirmed target window is required for a reviewed smoke run' }
$scratch = Join-Path $root '.cache/i0-perf-tmp'
New-Item -ItemType Directory -Path $scratch -Force | Out-Null
$env:TEMP=$scratch
$env:TMP=$scratch
Add-Type -Namespace PrtsI0 -Name PerfMemory -MemberDefinition @'
[System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Sequential)]
public struct Memory {
  public uint length, load;
  public ulong total, avail, totalPage, availPage, totalVirtual, availVirtual, extended;
}
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern bool GlobalMemoryStatusEx(ref Memory memory);
[System.Runtime.InteropServices.DllImport("user32.dll")]
public static extern uint GetWindowThreadProcessId(System.IntPtr hwnd, out uint process);
'@
function Available-Memory {
    $s = [PrtsI0.PerfMemory+Memory]::new()
    $s.length = [System.Runtime.InteropServices.Marshal]::SizeOf($s)
    if (![PrtsI0.PerfMemory]::GlobalMemoryStatusEx([ref]$s)) { throw 'Global memory query failed' }
    return $s.avail
}
[uint32]$targetProcessId = 0
[void][PrtsI0.PerfMemory]::GetWindowThreadProcessId([IntPtr]$WindowHandle,[ref]$targetProcessId)
$target = Get-Process -Id $targetProcessId
if ($target.ProcessName -ne 'dnplayer' -or $target.Path -notmatch '^D:\\leidian\\LDPlayer14\\dnplayer\.exe$') {
    throw 'Specified visible window does not resolve to the reviewed LDPlayer host'
}
$availableStart = Available-Memory
if ($availableStart -lt 1GB) { throw 'Available RAM below 1GiB; do not start ETW test' }
$dest = Join-Path $root 'private/i0/perf-round3/smoke-01'
if (Test-Path -LiteralPath $dest) { throw 'Smoke output already exists' }
New-Item -ItemType Directory -Path $dest | Out-Null
$csv = Join-Path $dest 'present.csv'
$trace = 'PRTS-I0-' + [guid]::NewGuid().ToString('N')
$arguments = @('--process_id', [string]$targetProcessId, '--no_track_input', '--no_console_stats',
               '--v2_metrics', '--timed','5','--terminate_after_timed','--session_name',$trace,'--output_file',$csv)
$child = Start-Process -FilePath $exe -ArgumentList $arguments -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $dest 'stdout.log') -RedirectStandardError (Join-Path $dest 'stderr.log')
$resourceStop = $false
$timeout = $false
$lowPriority = $false
$cpuAffinity = $null
$deadline = [DateTime]::UtcNow.AddSeconds(12)
while (!$child.HasExited) {
    if (!$lowPriority) {
        try {
            $child.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
            [long]$allowed=$child.ProcessorAffinity.ToInt64()
            [long]$mask=0
            foreach($i in 0..62){
                [long]$bit=[long]1 -shl $i
                if ($allowed -band $bit) {
                    $mask=$mask -bor $bit
                    if ($mask -ne $bit) { break }
                }
            }
            $child.ProcessorAffinity=[IntPtr]$mask
            $cpuAffinity=$child.ProcessorAffinity.ToInt64()
            $lowPriority=$true
        } catch {
            if (!$child.HasExited) { $child.Kill(); $resourceStop=$true }
            break
        }
    }
    if ((Available-Memory) -lt 1GB -or $child.WorkingSet64 -gt 1GB) {
        if (!$child.HasExited) { $child.Kill() }
        $resourceStop=$true
        break
    }
    if ([DateTime]::UtcNow -gt $deadline) {
        if (!$child.HasExited) { $child.Kill() }
        $timeout=$true
        break
    }
    [void]$child.WaitForExit(100)
}
$child.WaitForExit()
$exitCode = $child.ExitCode
$logmanOutput = logman query $trace -ets 2>&1 | Out-String
$checkExit = $LASTEXITCODE
$leaseAbsent = ($checkExit -ne 0 -and ($logmanOutput -match '(?i)not found|cannot find|找不到'))
$evidence = [ordered]@{target_process=$target.ProcessName;target_path=$target.Path;target_pid=$targetProcessId;hwnd=$WindowHandle;
    release_sha256=$hash;administrator=$false;se_debug_present=$false;session=$trace;arguments=$arguments;
    exit_code=$exitCode;session_query_exit=$checkExit;session_query_text=$logmanOutput.Trim();session_absent_confirmed=$leaseAbsent;
    low_priority_applied=$lowPriority;processor_affinity=$cpuAffinity;resource_stop=$resourceStop;timeout=$timeout;
    available_start_bytes=$availableStart;available_end_bytes=(Available-Memory);csv_exists=(Test-Path -LiteralPath $csv)}
if(Test-Path -LiteralPath $csv) {
    $rows=@(Import-Csv -LiteralPath $csv)
    $evidence['csv_rows']=$rows.Count
    $evidence['target_only']=($rows.Count -gt 0 -and @($rows | Where-Object ProcessID -NE $targetProcessId).Count -eq 0)
    $evidence['swap_chains']=@($rows | ForEach-Object SwapChainAddress | Sort-Object -Unique)
    $evidence['csv_sha256']=(Get-FileHash -LiteralPath $csv -Algorithm SHA256).Hash.ToLowerInvariant()
}
$evidence | ConvertTo-Json -Depth 5 | Tee-Object -FilePath (Join-Path $dest 'run.json')
