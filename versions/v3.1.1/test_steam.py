import io
import json
import socket
import subprocess
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from transfer import Link
import steam_link as sl

A=Link('Home','192.168.1.2',2,'192.168.1.1')
B=Link('Phone','10.0.0.2',5,'10.0.0.1')
C=Link('Wi-Fi','192.168.1.4',4,A.gateway)
H='cache1-bom2.steamcontent.com'

class SteamTests(unittest.TestCase):
    def test_cache(self):
        hosts,rate,ips=sl.parse('HTTPS (SteamCache,1) - '+H+' (155.133.224.2:443 / x): Negotiated HTTP/2\n[2026-12-12 10:00:00] Current download rate: 24.5 Mbps')
        self.assertEqual(hosts,[H])
        self.assertEqual(ips,{'155.133.224.2':H})
        self.assertIn('24.5 Mbps',rate)

    def test_filter(self):
        self.assertFalse(sl.parse('Created download interface '+H+'.example.com\n] stats: fastly.cdn.steampipe.steamcontent.com')[0])

    def test_shared_gateway(self):
        with self.assertRaises(ValueError):sl.select([A,C],[2,4])

    def test_one_link(self):
        with self.assertRaises(ValueError):sl.select([B],[5])

    def test_assignment(self):
        bindings={H:2}
        self.assertEqual(sl.assign(['new','other'],[A,B],bindings)[0]['index'],5)
        self.assertEqual(sl.assign(['other','new'],[A,B],bindings)[1]['index'],5)

    def test_unlimited_until_manual_stop(self):
        steam=sl.Steam(NS(links=[A,B]))
        steam.running=True
        steam.stamp=1
        steam.sample=Mock()
        conn=Mock()
        counts=lambda n:{l.name:NS(bytes_recv=n) for l in (A,B)}
        clock=Mock(return_value=0)
        def advance(seconds):
            clock.return_value+=7200
            if clock.return_value>=28800: steam.stop.set()
        steam.stop.wait=advance
        with patch.object(sl.time,'monotonic',clock), patch.object(sl.psutil,'net_io_counters',side_effect=[counts(0),counts(2**41),counts(1),counts(8)]):
            steam.drive([A,B],conn,io.BytesIO(b'[]\n'*4+b'closed 0\n'))
        self.assertEqual(conn.sendall.call_count,5)
        conn.sendall.assert_called_with(b'stop\n')
        self.assertEqual(steam.used[A.name],2**41+7)
        self.assertIn('Routes cleared',steam.note)

    def test_no_helper_deadline(self):
        src=sl.script([A,B],1234,'test')
        self.assertIn('while($true)',src)
        self.assertNotIn('AddMinutes',src)

    def test_disconnect(self):
        steam=sl.Steam(NS(links=[A]))
        steam.running=True
        steam.stamp=1
        steam.sample=Mock()
        conn=Mock()
        steam.drive([A,B],conn,io.BytesIO(b'closed 0\n'))
        conn.sendall.assert_called_once_with(b'stop\n')
        self.assertIn('cleared',steam.note)

    def test_route_owner_simulation(self):
        # Exercise the bundled helper and its TCP protocol with in-memory route and DNS fixtures.
        mock=r"""
$script:fake=@{}
function ReadFakeRoute {
 param($PolicyStore,$DestinationPrefix,$ErrorAction)
 if($DestinationPrefix -eq '0.0.0.0/0'){
   foreach($key in $allowed.Keys){[pscustomobject]@{InterfaceIndex=$key;NextHop=$allowed[$key]}}
 }elseif($script:fake.ContainsKey($DestinationPrefix)){$script:fake[$DestinationPrefix]}
}
function CreateFakeRoute {
 param($DestinationPrefix,$InterfaceIndex,$NextHop,$PolicyStore,$RouteMetric,$Confirm)
 if($PolicyStore -ne 'ActiveStore' -or $DestinationPrefix -ne '155.133.224.2/32'){throw 'unexpected'}
 $script:fake[$DestinationPrefix]=[pscustomobject]@{InterfaceIndex=$InterfaceIndex;NextHop=$NextHop;RouteMetric=$RouteMetric;Prefix=$DestinationPrefix}
 $script:fake[$DestinationPrefix]
}
function RemoveFakeRoute {param($InputObject,$Confirm) $script:fake.Remove($InputObject.Prefix)}
function ReadFakeTCP {param($RemoteAddress,$State,$ErrorAction)}
"""
        with socket.socket() as server:
            server.bind(('127.0.0.1',0))
            server.listen()
            server.settimeout(10)
            src=sl.script([A,B],server.getsockname()[1],'sample')
            src=src.replace('New-NetRoute','CreateFakeRoute').replace('Get-NetRoute','ReadFakeRoute').replace('Remove-NetRoute','RemoveFakeRoute').replace('Get-NetTCPConnection','ReadFakeTCP')
            src=src.replace("[Net.Dns]::GetHostAddressesAsync($hostName+'.')","[Threading.Tasks.Task]::FromResult([ipaddress]'155.133.224.2')")
            import base64
            encoded=base64.b64encode((mock+src).encode('utf-16le')).decode()
            with subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                with server.accept()[0] as conn,conn.makefile('rb') as f:
                    conn.settimeout(8)
                    self.assertEqual(f.readline().strip(),b'sample')
                    for host,idx,expected in [(H+'.example',5,[]),(H,18,[]),(H,5,[5]),(H,5,[5])]:
                        conn.sendall(json.dumps([dict(host=host,index=idx)]).encode()+b'\n')
                        self.assertEqual(json.loads(f.readline()),expected)
                    conn.sendall(b'stop\n')
                    self.assertEqual(f.readline().strip(),b'closed 0')
                self.assertEqual(proc.wait(timeout=5),0)
