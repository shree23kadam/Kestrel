using System;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Text;
using System.Text.RegularExpressions;
using System.Diagnostics;
using System.Collections.Generic;
using System.Linq;
internal static partial class Engine {
 internal static string License(){
  using(var r=new StreamReader(typeof(Engine).Assembly.GetManifestResourceStream("License.txt")))return r.ReadToEnd();
 }
 static string Run7(string action,string source,string password,int slots,CancellationToken stop,Action<string> read){
  string temp=Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),"Strata-"+Guid.NewGuid().ToString("N"))).FullName;
  try{
   foreach(string n in new[]{"7z.exe","7z.dll"}){
    using(var file=File.Open(Path.Combine(temp,n),FileMode.CreateNew,FileAccess.Write,FileShare.None))
    using(var res=typeof(Engine).Assembly.GetManifestResourceStream(n))res.CopyTo(file);
   }
   var psi=new ProcessStartInfo(Path.Combine(temp,"7z.exe"),action+" -bd -bso1 -bse1 -sccUTF-8 -mmt="+slots+" -- \""+source+"\""){
    WorkingDirectory=temp,UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8};
   stop.ThrowIfCancellationRequested();
   using(var proc=Process.Start(psi))
   using(stop.Register(()=>{try{proc.Kill();}catch{}})){
    string tail="";
    try{
     var bytes=Encoding.UTF8.GetBytes(password+"\n"+password+"\n");
     try{proc.StandardInput.BaseStream.Write(bytes,0,bytes.Length);proc.StandardInput.Close();}catch(IOException){}
     string s;
     while((s=proc.StandardOutput.ReadLine())!=null){
      stop.ThrowIfCancellationRequested();if(read!=null)read(s);
      if(s.Length>0){tail+=s+" ";if(tail.Length>500)tail=tail.Substring(tail.Length-500);}
     }
     proc.WaitForExit();stop.ThrowIfCancellationRequested();
     if(proc.ExitCode!=0)throw new InvalidDataException("Archive check failed. Check the password and all volumes. "+tail);
     return tail;
    }finally{if(!proc.HasExited){proc.Kill();proc.WaitForExit();}}
   }
  }finally{Directory.Delete(temp,true);}
 }
 internal static void TestArchive(string file,string pass,CancellationToken stop){
  Run7("t",Path.GetFullPath(First(file)),pass,Budget(),stop,null);
 }
 static void Volumes(string source,string stage,string password,DriveInfo drive,int slots,CancellationToken stop,Action<long,long,int,string> update){
  var plan=new Dictionary<string,long>(StringComparer.OrdinalIgnoreCase);
  var paths=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
  string rel=null;long total=0;bool directory=false;long size=-1;
  Action flush=()=>{
   if(rel==null)return;
   if(rel.Length==0||!paths.Add(rel)||paths.Count>1000000)throw new InvalidDataException("Invalid or repeated path.");
   if(!directory){
    if(size<0)throw new InvalidDataException("No file size in volume.");
    plan.Add(rel,size);total=checked(total+size);
   }
   rel=null;directory=false;size=-1;
  };
  update(0,0,0,"Checking volumes");
  Run7("l -ba -slt",source,password,slots,stop,s=>{
   if(s.StartsWith("Path = ")){flush();rel=Safe(s.Substring(7));}
   if(s.StartsWith("Size = "))size=long.Parse(s.Substring(7));
   if(s.StartsWith("Attributes = D")||s=="Folder = +"||Regex.IsMatch(s,@"^Attributes = .*d[rwx-]{9}"))directory=true;
   if(Regex.IsMatch(s,@"^(Symbolic Link|Hard Link|Reparse Point|Alternate Stream) = .+")&&!s.EndsWith(" = -")||Regex.IsMatch(s,@"^Attributes = .*l[rwx-]{9}"))
    throw new InvalidDataException("Archive links and streams are blocked.");
  });
  flush();if(plan.Count==0)throw new InvalidDataException("Missing files or invalid first part.");
  Space(drive,total);
  update(0,0,0,"Extracting volumes");
  Run7("x -aos -y -bb1 -o\""+stage+"\"",source,password,slots,stop,null);
  var dirs=new Stack<string>();dirs.Push(stage);long bytes=0;int count=0;
  while(dirs.Count>0)foreach(string p in Directory.EnumerateFileSystemEntries(dirs.Pop())){
   stop.ThrowIfCancellationRequested();var attrs=File.GetAttributes(p);
   if((attrs&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Unexpected link.");
   if(Directory.Exists(p)){dirs.Push(p);continue;}
   var key=p.Substring(stage.Length+1);long expected;
   if(!plan.TryGetValue(key,out expected)||new FileInfo(p).Length!=expected)throw new InvalidDataException("Volume output mismatch.");
   plan.Remove(key);bytes+=expected;count++;update(0,bytes,count,"Checking files");
  }
  if(plan.Count!=0||bytes!=total)throw new InvalidDataException("Incomplete volume set.");
  update(new FileInfo(source).Length,bytes,count,"Volumes verified");
 }
}
