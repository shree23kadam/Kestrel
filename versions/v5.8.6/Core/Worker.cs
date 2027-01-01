using System;
using System.Threading;
using System.IO;
using System.Text;
using System.Diagnostics;
class Worker {
 static int Main(string[] a){
  Console.OutputEncoding=new UTF8Encoding(false);
  try{
   if(a[0]=="license"){Console.Write(Engine.License());return 0;}
   using(var c=new CancellationTokenSource()){
    if(a[0]=="list"){
     foreach(var e in Engine.List(a[1],c.Token)) Console.WriteLine(e.Size+"\t"+e.Path);
     return 0;
    }
    string key=a[0]=="protected"?Encoding.UTF8.GetString(Convert.FromBase64String(Console.ReadLine())):"";
    var listener=new Thread(()=>{if(Console.ReadLine()=="cancel")c.Cancel();}){IsBackground=true};
    listener.Start();
    if(a[0]=="test"){Engine.TestArchive(a[1],"",c.Token);return 0;}
    var sw=Stopwatch.StartNew();long written=0;int files=0;
    if(a[0]=="follow"){
     // follow <source> <dest> <donePath> <errorPath>  (reads password from stdin when protected)
     Engine.Follow(a[1],a[2],a[3],a[4],key,c.Token,(i,o,n,f)=>{
      written=o;files=n;if(sw.ElapsedMilliseconds>=200){Console.WriteLine("P\t"+o+"\t"+n+"\t"+f);sw.Restart();}
     });
     Console.WriteLine("OK\t"+written+"\t"+files+"\t"+a[2]);
     return 0;
    }
    var path=Engine.Extract(a[1],a[2],key,c.Token,(i,o,n,f)=>{
     written=o;files=n;if(sw.ElapsedMilliseconds>=200){Console.WriteLine("P\t"+o+"\t"+n+"\t"+f);sw.Restart();}
    });
    Console.WriteLine("OK\t"+written+"\t"+files+"\t"+path);
   }return 0;
  }catch(Exception e){Console.WriteLine("Error: "+e.Message);return 1;}
 }
}
