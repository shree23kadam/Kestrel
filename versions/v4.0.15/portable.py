"""Kestrel 4.0.15 portable direct-file client. Requires Python 3.12+."""
import argparse,threading,sys,ipaddress
from pathlib import Path
import transfer as t

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('-o','--folder',type=Path,default=Path.cwd())
    parser.add_argument('--name',default='')
    parser.add_argument('--sha256',default='')
    parser.add_argument('--bind',action='append',help='Local IPv4 address. Repeat to use multiple source addresses.')
    args=parser.parse_args()
    if sys.version_info<(3,12):parser.error("Use Python 3.12 or newer.")
    links=[t.Link(addr,str(ipaddress.IPv4Address(addr)),0) for addr in dict.fromkeys(args.bind or ['0.0.0.0'])]
    def report(kind,value,*data):
        if kind in ('status','hash','validator'):print(value,flush=True)
    print(t.download(args.url,args.folder,args.name,links,False,threading.Event(),report,args.sha256))
if __name__=='__main__':main()


