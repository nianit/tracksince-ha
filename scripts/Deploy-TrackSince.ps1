<#
    .SYNOPSIS
        Deploys the TrackSince custom integration to a Home Assistant instance.
    .DESCRIPTION
        Mirrors custom_components/tracksince to \\<HaHost>\config\custom_components\tracksince
        (the share exposed by the "Samba share" add-on) using Robocopy. If the share is not
        reachable, prints fallback instructions. With -Zip, builds dist/tracksince-<version>.zip
        instead, for upload through Studio Code Server or the File editor.
    .PARAMETER HaHost
        Host name or IP address of the Home Assistant instance.
    .PARAMETER Zip
        Create a zip file instead of copying to the network share.
    .EXAMPLE
        .\Deploy-TrackSince.ps1 -WhatIf
    .EXAMPLE
        .\Deploy-TrackSince.ps1 -HaHost 192.168.1.20
    .EXAMPLE
        .\Deploy-TrackSince.ps1 -Zip
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter()]
    [ValidateNotNullOrEmpty()]
    [string]$HaHost = 'homeassistant.local',

    [Parameter()]
    [switch]$Zip
)

$repoRoot = Split-Path -Path $PSScriptRoot -Parent
$sourcePath = Join-Path -Path $repoRoot -ChildPath 'custom_components\tracksince'
$manifestPath = Join-Path -Path $sourcePath -ChildPath 'manifest.json'

if(-not (Test-Path -Path $manifestPath)) {
    throw "Could not find the integration at $($sourcePath)."
}

$version = (Get-Content -Path $manifestPath -Raw | ConvertFrom-Json).version

if($Zip) {
    $distPath = Join-Path -Path $repoRoot -ChildPath 'dist'
    $zipPath = Join-Path -Path $distPath -ChildPath "tracksince-$($version).zip"

    if($PSCmdlet.ShouldProcess($zipPath, 'Create zip file')) {
        New-Item -Path $distPath -ItemType Directory -Force | Out-Null

        # Stage a copy without __pycache__ so the archive only contains source files.
        $stagePath = Join-Path -Path $env:TEMP -ChildPath "tracksince-stage-$([guid]::NewGuid())"
        $stageTarget = Join-Path -Path $stagePath -ChildPath 'tracksince'
        $robocopyParams = @('/E', '/XD', '__pycache__', '/NFL', '/NDL', '/NJH', '/NJS', '/NP')
        & robocopy $sourcePath $stageTarget @robocopyParams | Out-Null

        $compressParams = @{
            Path            = $stageTarget
            DestinationPath = $zipPath
            Force           = $true
        }
        Compress-Archive @compressParams
        Remove-Item -Path $stagePath -Recurse -Force

        Write-Host "Created $($zipPath)"
        Write-Host 'Extract it into /config/custom_components/ on the HA host so that /config/custom_components/tracksince/manifest.json exists.'
        Write-Host 'Restart Home Assistant: Settings → System → Restart'
    }

    return
}

$shareRoot = "\\$($HaHost)\config"
$targetPath = Join-Path -Path $shareRoot -ChildPath 'custom_components\tracksince'

if(-not (Test-Path -Path $shareRoot)) {
    Write-Warning "Cannot reach $($shareRoot)."
    Write-Host 'Fallback options:'
    Write-Host '  1. In Home Assistant, install the "Samba share" add-on (Settings → Add-ons), set a username and password, start it, and run this script again.'
    Write-Host '  2. Run this script with -Zip, then upload and extract the zip with the "Studio Code Server" or "File editor" add-on into /config/custom_components/.'
    return
}

if($PSCmdlet.ShouldProcess($targetPath, "Deploy TrackSince $($version)")) {
    # /MIR removes files on the target that no longer exist in the source, so renamed modules do not linger.
    $robocopyParams = @('/MIR', '/XD', '__pycache__', '/NJH', '/NP')
    & robocopy $sourcePath $targetPath @robocopyParams

    # Robocopy exit codes 0-7 indicate success; 8 and above indicate failures.
    if($LASTEXITCODE -ge 8) {
        throw "Robocopy failed with exit code $($LASTEXITCODE)."
    }

    Write-Host "Deployed TrackSince $($version) to $($targetPath)"
    Write-Host 'Restart Home Assistant: Settings → System → Restart'
}

