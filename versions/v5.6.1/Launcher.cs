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
    static int Main(string[] args) {
        try {
            string origin=Origin();
            string dir=Path.Combine(Root,"Native");
            string manifest=Path.Combine(dir,Host+".json");
            if(args.Length==3 && args[0]=="--register") {
                string exe=Path.GetFullPath(args[1]);
                if(!String.Equals(Hash(exe),args[2],StringComparison.OrdinalIgnoreCase))return 2;
                Directory.CreateDirectory(dir);
                File.WriteAllText(manifest,Json.Serialize(new {name=Host,description="Kestrel desktop launcher",
                    path=Process.GetCurrentProcess().MainModule.FileName,type="stdio",allowed_origins=new[]{origin}}));
                using(var key=Registry.CurrentUser.CreateSubKey(@"Software\Kestrel\Launcher")){
                    key.SetValue("Path",exe);key.SetValue("Hash",args[2]);
                }
                foreach(string browser in new[]{@"Google\Chrome",@"Microsoft\Edge",@"BraveSoftware\Brave-Browser"})
                    using(var key=Registry.CurrentUser.CreateSubKey(@"Software\"+browser+@"\NativeMessagingHosts\"+Host))
                        key.SetValue("",manifest);
                return 0;
            }
            if(args.Length==0||args[0]!=origin)return 3;
            var reader=new BinaryReader(Console.OpenStandardInput());
            int length=reader.ReadInt32();
            if(length<1||length>512)return 4;
            byte[] data=reader.ReadBytes(length);
            if(data.Length!=length)return 4;
            var msg=Json.Deserialize<Dictionary<string,string>>(Encoding.UTF8.GetString(data));
            if(msg.Count!=1||(msg["command"]!="launch"&&msg["command"]!="status"))return 5;
            using(var key=Registry.CurrentUser.OpenSubKey(@"Software\Kestrel\Launcher")){
                string exe=(string)key.GetValue("Path");
                if(!String.Equals(Hash(exe),(string)key.GetValue("Hash"),StringComparison.OrdinalIgnoreCase))return 6;
                if(msg["command"]=="launch")Process.Start(new ProcessStartInfo(exe,"--startup"){UseShellExecute=true});
            }
            var writer=new BinaryWriter(Console.OpenStandardOutput());
            byte[] reply=Encoding.UTF8.GetBytes("{\"ok\":true}");
            writer.Write(reply.Length);writer.Write(reply);writer.Flush();
            return 0;
        }catch{return 1;}
    }
}
