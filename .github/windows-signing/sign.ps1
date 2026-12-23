<#
Signs files with Azure Artifact Signing and checks the result.

    pwsh .github/windows-signing/sign.ps1 -Path a.exe, b.dll

Uses the Azure CLI's current sign-in. The account and certificate profile come
from SIGNING_ENDPOINT, SIGNING_ACCOUNT and SIGNING_PROFILE. This repository's
build logs are public, so the publisher's name is not printed.
#>
param([Parameter(Mandatory = $true)] [string[]] $Path)

$ErrorActionPreference = 'Stop'
# The version azure/artifact-signing-action v2.0.0 uses.
$ModuleVersion = '0.1.20'

foreach ($name in 'SIGNING_ENDPOINT', 'SIGNING_ACCOUNT', 'SIGNING_PROFILE') {
  if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) { throw "$name is not set." }
}
$files = @($Path | ForEach-Object { (Resolve-Path -LiteralPath $_).Path })
if ($files | Where-Object { $_.Contains(',') }) { throw 'A path contains a comma, which the module reads as a list separator.' }

if (-not (Get-Module -ListAvailable -Name ArtifactSigning | Where-Object { $_.Version -eq [version] $ModuleVersion })) {
  Install-Module -Name ArtifactSigning -RequiredVersion $ModuleVersion -Repository PSGallery -Scope CurrentUser -Force
}
Import-Module -Name ArtifactSigning -RequiredVersion $ModuleVersion

$signing = @{
  Endpoint               = $env:SIGNING_ENDPOINT
  CodeSigningAccountName = $env:SIGNING_ACCOUNT
  CertificateProfileName = $env:SIGNING_PROFILE
  Files                  = $files -join ','
  FileDigest             = 'SHA256'
  # Keeps signatures valid after the certificate expires; it lasts 3 days.
  TimestampRfc3161       = 'http://timestamp.acs.microsoft.com'
  TimestampDigest        = 'SHA256'
  Description            = 'Sloth Remote'
  ExcludeEnvironmentCredential        = $true
  ExcludeWorkloadIdentityCredential   = $true
  ExcludeManagedIdentityCredential    = $true
  ExcludeSharedTokenCacheCredential   = $true
  ExcludeVisualStudioCredential       = $true
  ExcludeVisualStudioCodeCredential   = $true
  ExcludeAzureCliCredential           = $false
  ExcludeAzurePowerShellCredential    = $true
  ExcludeAzureDeveloperCliCredential  = $true
  ExcludeInteractiveBrowserCredential = $true
}

for ($attempt = 1; ; $attempt++) {
  try {
    Invoke-ArtifactSigning @signing | Out-Host
    foreach ($file in $files) {
      $signature = Get-AuthenticodeSignature -LiteralPath $file
      if ($signature.Status -ne 'Valid') { throw "$file does not verify: $($signature.Status)" }
      if (-not $signature.TimeStamperCertificate) { throw "$file has no timestamp." }
    }
    break
  }
  catch {
    if ($attempt -ge 3) { throw }
    Write-Host "Attempt $attempt of 3 failed: $($_.Exception.Message) Trying again in 10 seconds."
    Start-Sleep -Seconds 10
  }
}
$files | ForEach-Object { Write-Host "Signed and verified: $_" }
