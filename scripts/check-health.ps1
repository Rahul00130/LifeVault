[CmdletBinding()]
param([string]$ApiBase = 'http://127.0.0.1:8000/api/v1')
$ErrorActionPreference = 'Stop'
foreach ($endpoint in 'health', 'ready') {
    try {
        $response = Invoke-RestMethod -Uri "$($ApiBase.TrimEnd('/'))/$endpoint" -TimeoutSec 15
        $response | ConvertTo-Json -Depth 5
    } catch {
        if ($endpoint -eq 'ready' -and $_.Exception.Response -and ([int]$_.Exception.Response.StatusCode -eq 503)) {
            if ($_.ErrorDetails.Message) {
                try {
                    $details = ConvertFrom-Json -InputObject $_.ErrorDetails.Message -ErrorAction Stop
                    if ($details.dependencies) { $details.dependencies | ConvertTo-Json -Depth 3 }
                } catch {
                    Write-Warning 'Readiness response details could not be decoded.'
                }
            }
            throw 'Backend is live, but readiness returned HTTP 503. Check PostgreSQL settings and private storage.'
        }
        throw "Request to $endpoint failed. Verify the backend URL and that the process is running. $($_.Exception.Message)"
    }
}
