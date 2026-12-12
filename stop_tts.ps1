$conn = Get-NetTCPConnection -LocalPort 9880 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    $conn | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Write-Host "已停止 9880 上的 GPT-SoVITS"
} else {
    Write-Host "9880 没有在监听"
}
