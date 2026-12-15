# Executed in a separate, elevated PowerShell process. The desktop stays unprivileged.
$ErrorActionPreference='Stop'
$owned=@{}
$seen=@{}
$client=[Net.Sockets.TcpClient]::new()
$end=[DateTime]::UtcNow.AddMinutes(30)
function Clear-KestrelRoutes {
    foreach($ip in @($owned.Keys)){
        try {
            $r=$owned[$ip]
            $live=Get-NetRoute -PolicyStore ActiveStore -DestinationPrefix "$ip/32" -ErrorAction SilentlyContinue
            foreach($row in $live){
                if($row.InterfaceIndex -eq $r.InterfaceIndex -and $row.NextHop -eq $r.NextHop -and $row.RouteMetric -eq $metric){
                    Remove-NetRoute -InputObject $row -Confirm:$false
                }
            }
            if(Get-NetRoute -PolicyStore ActiveStore -DestinationPrefix "$ip/32" -ErrorAction SilentlyContinue | Where-Object {$_.InterfaceIndex -eq $r.InterfaceIndex -and $_.NextHop -eq $r.NextHop -and $_.RouteMetric -eq $metric}){continue}
            $owned.Remove($ip)
        } catch {}
    }
}
try {
    $client.Connect('127.0.0.1',$port)
    $client.ReceiveTimeout=12000
    $client.SendTimeout=3000
    $stream=$client.GetStream()
    $reader=[IO.StreamReader]::new($stream)
    $writer=[IO.StreamWriter]::new($stream)
    $writer.AutoFlush=$true
    $writer.WriteLine($nonce)
    while([DateTime]::UtcNow -lt $end){
        $line=$reader.ReadLine()
        if(!$line -or $line -eq 'stop'){break}
        if($line.Length -gt 4096){throw 'Invalid message'}
        $plan=ConvertFrom-Json -InputObject $line
        $defaults=Get-NetRoute -DestinationPrefix '0.0.0.0/0' -PolicyStore ActiveStore
        foreach($key in $allowed.Keys){
            if(!($defaults | Where-Object {$_.InterfaceIndex -eq $key -and $_.NextHop -eq $allowed[$key]})){throw 'Gateway unavailable'}
        }
        $attempts=0
        foreach($item in $plan){
            $hostName=[string]$item.host
            $idx=[int]$item.index
            if(!$allowed.ContainsKey($idx) -or $hostName -cnotmatch '\Acache[0-9]{1,4}-[a-z]{3}[0-9]{1,3}\.steamcontent\.com\z'){continue}
            if($seen[$hostName] -gt [DateTime]::UtcNow -or $attempts -ge 3 -or $owned.Count -ge 32){continue}
            $attempts++
            $seen[$hostName]=[DateTime]::UtcNow.AddSeconds(30)
            $task=[Net.Dns]::GetHostAddressesAsync($hostName+'.')
            try {if(!$task.Wait(1200)){continue}} catch {continue}
            foreach($address in $task.Result){
                if($address.AddressFamily -ne 'InterNetwork'){continue}
                $ip=$address.IPAddressToString
                if($ip -match '^(0|10|127|169\.254|172\.(1[6-9]|2[0-9]|3[01])|192\.(0|168)|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])|198\.(18|19|51)|203\.0\.113|22[4-9]|2[3-5][0-9])\.'){continue}
                if($owned.ContainsKey($ip) -or $owned.Count -ge 32){continue}
                if(Get-NetRoute -PolicyStore ActiveStore -DestinationPrefix "$ip/32" -ErrorAction SilentlyContinue){continue}
                if(Get-NetTCPConnection -RemoteAddress $ip -State Established -ErrorAction SilentlyContinue){continue}
                $owned[$ip]=New-NetRoute -DestinationPrefix "$ip/32" -InterfaceIndex $idx -NextHop $allowed[$idx] -PolicyStore ActiveStore -RouteMetric $metric -Confirm:$false
            }
        }
        $writer.WriteLine((ConvertTo-Json -Compress -InputObject @($owned.Values | ForEach-Object {[int]$_.InterfaceIndex})))
    }
} catch {
    if($writer){try {$writer.WriteLine('failed')} catch {}}
} finally {
    Clear-KestrelRoutes
    if($owned.Count){Start-Sleep -Seconds 1; Clear-KestrelRoutes}
    if($writer){try {$writer.WriteLine("closed $($owned.Count)")}catch{}}
    $client.Close()
}
