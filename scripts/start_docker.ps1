[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000,

    [switch]$DetectOnly
)

function Test-UsableIPv4 {
    param([string]$Address)

    return (
        $Address -and
        $Address -notmatch "^(127\.|169\.254\.|0\.0\.0\.0$)"
    )
}

function Get-DeepScopeLanAddress {
    $socket = $null
    try {
        # UDP Connect는 패킷을 보내지 않고 Windows 라우팅이 선택한 로컬 주소만 확인한다.
        $socket = [System.Net.Sockets.Socket]::new(
            [System.Net.Sockets.AddressFamily]::InterNetwork,
            [System.Net.Sockets.SocketType]::Dgram,
            [System.Net.Sockets.ProtocolType]::Udp
        )
        $socket.Connect([System.Net.IPAddress]::Parse("1.1.1.1"), 53)
        $routedAddress = $socket.LocalEndPoint.Address.ToString()
        if (Test-UsableIPv4 $routedAddress) {
            return $routedAddress
        }
    } catch {
        Write-Verbose "기본 경로 주소 확인 실패: $($_.Exception.Message)"
    } finally {
        if ($socket) {
            $socket.Dispose()
        }
    }

    # 기본 경로 확인이 실패하면 게이트웨이가 있는 활성 어댑터를 보조 수단으로 사용한다.
    $adapters = [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
        Where-Object {
            $_.OperationalStatus -eq [System.Net.NetworkInformation.OperationalStatus]::Up -and
            $_.NetworkInterfaceType -ne [System.Net.NetworkInformation.NetworkInterfaceType]::Loopback
        } |
        Sort-Object Speed -Descending

    foreach ($adapter in $adapters) {
        $properties = $adapter.GetIPProperties()
        $hasGateway = $properties.GatewayAddresses | Where-Object {
            $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and
            $_.Address.ToString() -ne "0.0.0.0"
        }
        if (-not $hasGateway) {
            continue
        }
        $address = $properties.UnicastAddresses |
            Where-Object {
                $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and
                (Test-UsableIPv4 ($_.Address.ToString()))
            } |
            Select-Object -First 1
        if ($address) {
            return $address.Address.ToString()
        }
    }

    return $null
}

$detectedAddress = Get-DeepScopeLanAddress
$hostAddress = if ($detectedAddress) {
    $detectedAddress
} else {
    Write-Warning "활성 내부망 IPv4를 찾지 못해 localhost를 사용합니다."
    "localhost"
}

$env:DEEPSCOPE_PORT = $Port
$env:DEEPSCOPE_PUBLIC_URL = "http://${hostAddress}:$Port"

Write-Host "DeepScope 접속 주소: $env:DEEPSCOPE_PUBLIC_URL"
if ($DetectOnly) {
    return
}

docker compose up -d --build --remove-orphans
if ($LASTEXITCODE -ne 0) {
    throw "docker compose 실행에 실패했습니다. 종료 코드: $LASTEXITCODE"
}

Write-Host "시작 로그 확인: docker logs deepscope-v1.1.5"
