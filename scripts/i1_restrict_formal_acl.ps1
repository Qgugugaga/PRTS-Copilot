# SEC-I1-ACL-01. Apply only the approved two explicit DACL changes.
[CmdletBinding()]
param([switch]$Apply, [switch]$Rollback)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$target = Join-Path $project 'data/i1/postgresql'
$journal = Join-Path $project '.cache/i1/security-i1-acl-01'
$backup = Join-Path $journal 'formal-before.json'
$access = [System.Security.AccessControl.AccessControlSections]::Access
$sections = $access -bor [System.Security.AccessControl.AccessControlSections]::Owner -bor [System.Security.AccessControl.AccessControlSections]::Group
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$sidType = [System.Security.Principal.SecurityIdentifier]
$aclType = [System.IO.FileSystemAclExtensions]

function Assert-OrdinaryItem($item) {
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.LinkType) {
        throw 'A reparse point or linked file was encountered.'
    }
}

function Assert-Ancestors([string]$path) {
    $current = [IO.DirectoryInfo]::new($path)
    while ($null -ne $current) {
        Assert-OrdinaryItem (Get-Item -LiteralPath $current.FullName -Force)
        $current = $current.Parent
    }
}

function Assert-Stopped {
    if (Test-Path -LiteralPath (Join-Path $target 'cluster/postmaster.pid')) {
        throw 'The formal PostgreSQL PID file is present.'
    }
    if (Get-Process -Name prts-copilot,postgres -ErrorAction SilentlyContinue) {
        throw 'There is a running desktop or PostgreSQL process.'
    }
    $filter = "(Name='python.exe' OR Name='pythonw.exe') AND CommandLine LIKE '%prts_core.py%'"
    if (Get-CimInstance Win32_Process -Filter $filter -ErrorAction Stop) { throw 'A Core process is running.' }
}

function Get-State([string]$folder) {
    $root = Get-Item -LiteralPath $folder -Force
    $queue = [Collections.Generic.Queue[IO.FileSystemInfo]]::new()
    $queue.Enqueue($root)
    $state = [ordered]@{}
    while ($queue.Count) {
        $item = $queue.Dequeue()
        Assert-OrdinaryItem $item
        $acl = $aclType::GetAccessControl($item, $sections)
        if ($acl.GetOwner($sidType) -ne $sid) { throw 'Unexpected object owner.' }
        $directory = $item -is [IO.DirectoryInfo]
        $key = [IO.Path]::GetRelativePath($folder, $item.FullName)
        $rules = @($acl.GetAccessRules($true, $true, $sidType))
        $state[$key] = @{
            sddl = $acl.GetSecurityDescriptorSddlForm($sections)
            protected = $acl.AreAccessRulesProtected
            other_aces = @($rules | Where-Object IdentityReference -NE $sid).Count
            explicit = @($rules | Where-Object { -not $_.IsInherited } | ForEach-Object {
                "$($_.IdentityReference.Value):$($_.FileSystemRights):$($_.AccessControlType):$($_.InheritanceFlags):$($_.PropagationFlags)"
            })
            digest = if ($directory) { $null } else { (Get-FileHash -LiteralPath $item.FullName).Hash }
            directory = $directory
        }
        if ($directory) {
            foreach ($child in Get-ChildItem -LiteralPath $item.FullName -Force) { $queue.Enqueue($child) }
        }
    }
    return $state
}

function Set-ExplicitDacl($item, [string]$sddl) {
    Assert-OrdinaryItem $item
    $acl = $aclType::GetAccessControl($item, $access)
    $acl.SetSecurityDescriptorSddlForm($sddl, $access)
    $aclType::SetAccessControl($item, $acl)
}

function Protect-Paths([string]$folder) {
    Set-ExplicitDacl (Get-Item -LiteralPath (Join-Path $folder 'credentials.dpapi') -Force) "D:P(A;;FA;;;$sid)"
    Set-ExplicitDacl (Get-Item -LiteralPath $folder -Force) "D:P(A;OICI;FA;;;$sid)"
}

function Restore-Paths([string]$folder, $before) {
    Set-ExplicitDacl (Get-Item -LiteralPath $folder -Force) $before['.'].sddl
    Set-ExplicitDacl (Get-Item -LiteralPath (Join-Path $folder 'credentials.dpapi') -Force) $before['credentials.dpapi'].sddl
    $current = Get-State $folder
    if ($current.Count -ne $before.Count) { throw 'Sibling inventory changed during ACL rollback.' }
    foreach ($key in $before.Keys) {
        if ($before[$key].sddl -ne $current[$key].sddl) { throw 'Original DACL could not be confirmed after rollback.' }
    }
}

function Confirm-Change($before, $after) {
    if ($before.Count -ne $after.Count) { throw 'PostgreSQL inventory changed during maintenance.' }
    $descendants = 0
    foreach ($key in $before.Keys) {
        $a = $before[$key]
        $b = $after[$key]
        if ($null -eq $b -or $a.digest -ne $b.digest -or $a.directory -ne $b.directory) {
            throw 'A file or directory changed outside the ACL.'
        }
        if ($key -in '.', 'credentials.dpapi') {
            if (-not $b.protected -or $b.other_aces -ne 0 -or $b.explicit.Count -ne 1) {
                throw 'The explicit DACL did not become current-user only.'
            }
        } elseif ($a.sddl -ne $b.sddl) {
            if ($a.protected -or $a.protected -ne $b.protected -or
                ($a.explicit -join '|') -cne ($b.explicit -join '|') -or $b.other_aces -gt $a.other_aces) {
                throw 'Unexpected ACL propagation on a descendant.'
            }
            $descendants += 1
        }
    }
    return $descendants
}

function Invoke-Maintenance {
Assert-Stopped
if ($Rollback) {
    Assert-Ancestors $journal
    Assert-OrdinaryItem (Get-Item -LiteralPath $backup -Force)
    Restore-Paths $target (Get-Content -LiteralPath $backup -Raw | ConvertFrom-Json -AsHashtable)
    Write-Output 'Original ACL verified after rollback.'
    return
}
if (-not $Apply) {
    $state = Get-State $target
    [pscustomobject]@{files=@($state.Values | Where-Object { -not $_.directory }).Count; objects=$state.Count; directory_protected=$state['.'].protected; file_protected=$state['credentials.dpapi'].protected}
    return
}
if (Test-Path -LiteralPath $journal) { throw 'The existing private ACL journal must be preserved.' }
$null = New-Item -ItemType Directory -Path $journal
Set-ExplicitDacl (Get-Item -LiteralPath $journal -Force) "D:P(A;OICI;FA;;;$sid)"
$fixture = Join-Path $journal 'acl-fixture'
$null = New-Item -ItemType Directory -Path (Join-Path $fixture 'cluster')
Set-Content -LiteralPath (Join-Path $fixture 'credentials.dpapi') -Value 'synthetic opaque file' -NoNewline
Set-Content -LiteralPath (Join-Path $fixture 'cluster/fixture.txt') -Value 'synthetic fixture' -NoNewline
$example = Get-State $fixture
Protect-Paths $fixture
$null = Confirm-Change $example (Get-State $fixture)
Restore-Paths $fixture $example
Assert-Stopped
$before = Get-State $target
if ($before.Count -lt 3 -or -not $before['cluster'].directory -or $null -eq $before['credentials.dpapi'].digest) {
    throw 'The approved target does not match the expected cluster and file.'
}
$before | ConvertTo-Json -Depth 5 -Compress | Set-Content -LiteralPath $backup -Encoding utf8NoBOM
try {
    Protect-Paths $target
    $after = Get-State $target
    $propagated = Confirm-Change $before $after
    Assert-Stopped
} catch {
    Restore-Paths $target $before
    throw
}
[ordered]@{
    approval = 'SEC-I1-ACL-01'
    offlined_objects = $before.Count
    checked_files = @($before.Values | Where-Object { -not $_.directory }).Count
    explicitly_updated_objects = 2
    descendants_with_only_inherited_changes = $propagated
    protected_current_user_only = $true
    byte_hashes_unchanged = $true
    synthetic_rollback = $true
} | ConvertTo-Json | Tee-Object -FilePath (Join-Path $journal 'result.json')
}

if ($Apply -and $Rollback) { throw 'Select one action.' }
Assert-Ancestors $target
Assert-Ancestors (Split-Path -Parent $journal)
$created = $false
$mutex = [Threading.Mutex]::new($false, 'Local\PRTS.Copilot.I1.Workbench', [ref]$created)
try {
    if (-not $created) { throw 'The application already has the workbench mutex.' }
    Invoke-Maintenance
} finally {
    $mutex.Dispose()
}
