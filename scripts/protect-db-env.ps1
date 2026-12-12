[CmdletBinding()]
param([switch]$PrepareMigrationFile)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$allowed = @($owner, [Security.Principal.SecurityIdentifier]::new('S-1-5-18'),
    [Security.Principal.SecurityIdentifier]::new('S-1-5-32-544'))
$paths = @((Join-Path $root '.env'))
$migration = Join-Path $root '.env.migration'

# Check identity before creating files or touching permissions.
$runtimeOwner = (Get-Acl -LiteralPath $paths[0]).GetOwner([Security.Principal.SecurityIdentifier])
if ($runtimeOwner -ne $owner) { throw 'Run this script as the Windows owner of the workspace .env.' }

if ($PrepareMigrationFile -and -not (Test-Path -LiteralPath $migration)) {
    $handle = [System.IO.File]::Open($migration, [System.IO.FileMode]::CreateNew)
    $handle.Dispose()
}
if (Test-Path -LiteralPath $migration) { $paths += $migration }
$auth = Join-Path $root '.env.auth'
if (Test-Path -LiteralPath $auth) { $paths += $auth }

foreach ($path in $paths) {
    $file = Get-Item -LiteralPath $path -Force
    if ($file.PSIsContainer -or $file.LinkType -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Expected standalone LifeVault environment files.'
    }
    $acl = Get-Acl -LiteralPath $path
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]) -ne $owner) {
        throw 'Expected both environment files to be owned by the current Windows user.'
    }
    # Build the DACL alone. Do not request an auditing (SACL) write.
    $acl = [Security.AccessControl.FileSecurity]::new()
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in $allowed) {
        $rule = [Security.AccessControl.FileSystemAccessRule]::new(
            $sid, [Security.AccessControl.FileSystemRights]::FullControl,
            [Security.AccessControl.AccessControlType]::Allow)
        $acl.AddAccessRule($rule)
    }
    [IO.File]::SetAccessControl($path, $acl)
    $actual = Get-Acl -LiteralPath $path
    $rules = @($actual.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    if (
        -not $actual.AreAccessRulesProtected -or $rules.Count -ne 3 -or
        @($rules | Where-Object {
            $_.IdentityReference -notin $allowed -or $_.IsInherited -or
            $_.AccessControlType -ne 'Allow' -or $_.FileSystemRights -ne 'FullControl'
        }).Count
    ) { throw 'Environment file ACL verification failed.' }
    Write-Output "$($file.Name) ACL verified: owner, SYSTEM, Administrators only."
}
