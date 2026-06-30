# Generate local dev TLS certificates (optional — for direct HTTPS API access).
# Web dev server uses @vitejs/plugin-basic-ssl automatically; this script is for API SSL.
param(
    [string]$OutDir = "$PSScriptRoot\..\certs"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$key = Join-Path $OutDir "dev-key.pem"
$cert = Join-Path $OutDir "dev-cert.pem"

if (Get-Command openssl -ErrorAction SilentlyContinue) {
    openssl req -x509 -newkey rsa:2048 -sha256 -days 825 -nodes `
        -keyout $key -out $cert `
        -subj "/CN=localhost" `
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
    Write-Host "Created: $cert"
    Write-Host "Created: $key"
    Write-Host ""
    Write-Host "Add to .env for direct API HTTPS:"
    Write-Host "  API_SSL_CERTFILE=./certs/dev-cert.pem"
    Write-Host "  API_SSL_KEYFILE=./certs/dev-key.pem"
    exit 0
}

Write-Host "openssl not found. For trusted local certs, install mkcert:"
Write-Host "  winget install FiloSottile.mkcert"
Write-Host "  mkcert -install"
Write-Host "  mkcert -key-file $key -cert-file $cert localhost 127.0.0.1"
exit 1
