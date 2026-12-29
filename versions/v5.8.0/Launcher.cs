using System;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Linq;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using Microsoft.Win32;

class Launcher {
    const string Host = "com.kestrel.launcher";
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static readonly string Root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Kestrel");
    static string Origin() {
        string path=Path.Combine(Root,"Browser");
        path=Char.ToUpperInvariant(path[0])+path.Substring(1);
        using(var sha=SHA256.Create()) {
            byte[] digest=sha.ComputeHash(Encoding.Unicode.GetBytes(path));
            return "chrome-extension://"+String.Concat(digest.Take(16).Select(b=>""+(char)('a'+(b>>4))+(char)('a'+(b&15))))+"/";
        }
    }
    static string Hash(string file) {
        using(var sha=SHA256.Create())using(var f=File.OpenRead(file))
            return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","");
    }
    static bool IsVersionDir(string name) {
        var parts=name.Split('.');
        if(parts.Length!=3) return false;
        foreach(var p in parts){int v; if(!int.TryParse(p,out v)||v<0||v>65535) return false;}
        return true;
    }
    static int[] ParseVersion(string name){return name.Split('.').Select(int.Parse).ToArray();}
    static bool Greater(int[] a,int[] b){
        for(int i=0;i<3;i++){if(a[i]!=b[i]) return a[i]>b[i];}
        return false;
    }
    static string DiscoverLatestExe(){
        string best=null; int[] bestVer=null;
        try{
            foreach(var dir in Directory.GetDirectories(Root)){
                var name=Path.GetFileName(dir);
                if(!IsVersionDir(name)) continue;
                var exe=Path.Combine(dir,"Kestrel-"+name+".exe");
                if(!File.Exists(exe)) continue;
                var v=ParseVersion(name);
                if(bestVer==null || Greater(v,bestVer)){bestVer=v;best=exe;}
            }
        }catch{}
        return best;
    }
    static bool Register(string exe){
        try{
            if(!File.Exists(exe)) return false;
            string hash=Hash(exe);
            string dir=Path.Combine(Root,"Native");
            string manifest=Path.Combine(dir,Host+".json");
            Directory.CreateDirectory(dir);
            File.WriteAllText(manifest,Json.Serialize(new {name=Host,description="Kestrel desktop launcher",
                path=Process.GetCurrentProcess().MainModule.FileName,type="stdio",allowed_origins=new[]{Origin()}}));
            // Note: native host path points at KestrelHost.exe (this process), not the desktop exe.
            using(var key=Registry.CurrentUser.CreateSubKey(@"Software\Kestrel\Launcher")){
                key.SetValue("Path",exe);key.SetValue("Hash",hash);
            }
            foreach(string browser in new[]{@"Google\Chrome",@"Microsoft\Edge",@"BraveSoftware\Brave-Browser"})
                using(var key=Registry.CurrentUser.CreateSubKey(@"Software\"+browser+@"\NativeMessagingHosts\"+Host))
                    key.SetValue("",manifest);
            return true;
        }catch{return false;}
    }
    static bool EnsureRegistration(){
        try{
            using(var key=Registry.CurrentUser.OpenSubKey(@"Software\Kestrel\Launcher")){
                if(key!=null){
                    string exe=(string)key.GetValue("Path");
                    string hash=(string)key.GetValue("Hash");
                    if(!string.IsNullOrEmpty(exe) && File.Exists(exe) && !string.IsNullOrEmpty(hash)
                       && String.Equals(Hash(exe),hash,StringComparison.OrdinalIgnoreCase)) return true;
                }
            }
        }catch{}
        string discovered=DiscoverLatestExe();
        if(discovered==null) return false;
        return Register(discovered);
    }
    static int Main(string[] args) {
        try{
            if(args.Length==3 && args[0]=="--register") {
                string exe=Path.GetFullPath(args[1]);
                if(!String.Equals(Hash(exe),args[2],StringComparison.OrdinalIgnoreCase))return 2;
                Directory.CreateDirectory(Path.Combine(Root,"Native"));
                File.WriteAllText(Path.Combine(Root,"Native",Host+".json"),Json.Serialize(new {name=Host,description="Kestrel desktop launcher",
                    path=Process.GetCurrentProcess().MainModule.FileName,type="stdio",allowed_origins=new[]{Origin()}}));
                using(var key=Registry.CurrentUser.CreateSubKey(@"Software\Kestrel\Launcher")){
                    key.SetValue("Path",exe);key.SetValue("Hash",args[2]);
                }
                foreach(string browser in new[]{@"Google\Chrome",@"Microsoft\Edge",@"BraveSoftware\Brave-Browser"})
                    using(var key=Registry.CurrentUser.CreateSubKey(@"Software\"+browser+@"\NativeMessagingHosts\"+Host))
                        key.SetValue("",Path.Combine(Root,"Native",Host+".json"));
                return 0;
            }
            if(args.Length==0)return 3;
            string origin=args[0];
            if(!origin.Equals(Origin(),StringComparison.Ordinal)) return 3;
            var reader=new BinaryReader(Console.OpenStandardInput());
            int length=reader.ReadInt32();
            if(length<1||length>512)return 4;
            byte[] data=reader.ReadBytes(length);
            if(data.Length!=length)return 4;
            var msg=Json.Deserialize<Dictionary<string,string>>(Encoding.UTF8.GetString(data));
            if(msg.Count!=1||(msg["command"]!="launch"&&msg["command"]!="status"&&msg["command"]!="update"))return 5;
            if(msg["command"]=="update"){
                // Delegate to desktop app via loopback; extension only requests, never installs.
                return 0;
            }
            if(!EnsureRegistration()) return 6;
            using(var key=Registry.CurrentUser.OpenSubKey(@"Software\Kestrel\Launcher")){
                string exe=(string)key.GetValue("Path");
                if(msg["command"]=="launch")Process.Start(new ProcessStartInfo(exe,"--startup"){UseShellExecute=true});
            }
            var writer=new BinaryWriter(Console.OpenStandardOutput());
            byte[] reply=Encoding.UTF8.GetBytes("{\"ok\":true}");
            writer.Write(reply.Length);writer.Write(reply);writer.Flush();
            return 0;
        }catch{return 1;}
    }
}
