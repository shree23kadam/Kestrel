using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Text;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

internal static partial class Engine {
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
 static extern SafeFileHandle CreateFile(string name,int access,int share,IntPtr security,int disposition,int flags,IntPtr template);
 [DllImport("kernel32.dll")] static extern bool DeviceIoControl(SafeFileHandle h,uint code,byte[] q,int size,[Out]byte[] reply,int count,out int returned,IntPtr ov);
 [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle,out long kernel,out long user);
 [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx([In,Out]byte[] info);
 [DllImport("ntdll.dll")] static extern uint RtlComputeCrc32(uint crc,byte[] buf,int length);
 internal static string Disk(string path){
  string root=Path.GetPathRoot(Path.GetFullPath(path));
  if(root.Length!=3)return "Network";
  using(var h=CreateFile(@"\\.\"+root.Substring(0,2),0,7,IntPtr.Zero,3,0,IntPtr.Zero)){
   int n;var query=new byte[12];query[0]=7;var result=new byte[16];
   if(!h.IsInvalid&&DeviceIoControl(h,0x2d1400,query,12,result,16,out n,IntPtr.Zero)&&n>=9)
      return result[8]==0?"SSD":"HDD";
  }
  return "Unknown";
 }
 static readonly object cpuLock=new object();
 static long idle0,total0;
 static double busy;
 static Engine(){Budget();}
 internal static int Budget(){
  byte[] m=new byte[64];m[0]=64;
  long free=GlobalMemoryStatusEx(m)?BitConverter.ToInt64(m,16):512L<<20;
  lock(cpuLock){
   long idle,k,u;
   if(GetSystemTimes(out idle,out k,out u)&&k+u-total0>500000L*Environment.ProcessorCount){
    if(total0!=0)busy=1.0-(idle-idle0)/(double)(k+u-total0);
    total0=k+u;idle0=idle;
   }
   int cap=free<(512L<<20)?1:free<(1536L<<20)?2:Math.Min(6,Environment.ProcessorCount);
   return Math.Max(1,Math.Min(cap,(int)Math.Ceiling(Environment.ProcessorCount*(1-busy)*0.75)));
  }
 }
 internal static int Slots(string path){return Disk(path)=="SSD"?Budget():1;}
 static FieldInfo Field(string key){return typeof(ZipArchiveEntry).GetField(key,BindingFlags.NonPublic|BindingFlags.Instance);}
 static readonly FieldInfo crcField=Field("_crc32"),methodField=Field("_storedCompressionMethod"),flagField=Field("_generalPurposeBitFlag"),attrField=Field("_externalFileAttr");
 static ZipArchive Reader(string path){
  return new ZipArchive(new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read,131072,FileOptions.RandomAccess),ZipArchiveMode.Read,false,Encoding.GetEncoding(437));
 }
 static bool Zip(string source,string stage,DriveInfo drive,CancellationToken cancel,Action<long,long,int,string> update,int slots){
  if(crcField==null||methodField==null||flagField==null||attrField==null||new FileInfo(source).Length<1048576)return false;
  var names=new List<string>();var unique=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
  var items=new List<int>();long total=0;
  using(var zip=Reader(source)){
   if(zip.Entries.Count<2||zip.Entries.Count>60000)return false;
   foreach(var e in zip.Entries){
    cancel.ThrowIfCancellationRequested();
    int method=Convert.ToInt32(methodField.GetValue(e));
    if((method!=0&&method!=8)||(Convert.ToInt32(flagField.GetValue(e))&1)!=0)return false;
    long attr=Convert.ToInt64(attrField.GetValue(e));
    if(((attr>>16)&0xf000)==0xa000||(attr&1024)!=0)throw new InvalidDataException("Link entry blocked.");
    if((Convert.ToInt32(flagField.GetValue(e))&2048)==0&&e.FullName.Any(c=>c>127))return false;
    string rel=Safe(e.FullName);
    bool dir=e.FullName.EndsWith("/")||e.FullName.EndsWith("\\");
    if(rel==""&&dir)return false;
    if(rel==""||!unique.Add(rel)||dir&&e.Length!=0)throw new InvalidDataException("Duplicate or invalid ZIP path.");
    if(!dir)items.Add(names.Count);
    names.Add(Path.Combine(stage,rel));total=checked(total+e.Length);
   }
  }
  if(items.Count<2)return false;
  Space(drive,total);
  var fileIndices=new HashSet<int>(items);
  for(int i=0;i<names.Count;i++)Directory.CreateDirectory(fileIndices.Contains(i)?Path.GetDirectoryName(names[i]):names[i]);
  int width=Math.Min(slots,items.Count);
  if(names.Count>10000)width=Math.Min(2,width);
  int index=0,files=0;long written=0,read=0;object gate=new object();
  try{
   Parallel.For(0,width,new ParallelOptions{MaxDegreeOfParallelism=width,CancellationToken=cancel},(worker,state)=>{
    using(var zip=Reader(source)){
     var buf=new byte[524288];
     while(!state.ShouldExitCurrentIteration){
      cancel.ThrowIfCancellationRequested();
      if(worker>0&&worker>=Budget())break;
      int pos=Interlocked.Increment(ref index)-1;if(pos>=items.Count)break;
      int i=items[pos];var entry=zip.Entries[i];uint crc=0;long count=0;
      using(var input=entry.Open())
      using(var output=new FileStream(names[i],FileMode.CreateNew,FileAccess.Write,FileShare.None,65536,FileOptions.SequentialScan)){
       int n;
       while((n=input.Read(buf,0,buf.Length))>0){
        cancel.ThrowIfCancellationRequested();
        if(state.IsExceptional)return;
        if(count+n>entry.Length)throw new InvalidDataException("ZIP length exceeded.");
        crc=RtlComputeCrc32(crc,buf,n);
        output.Write(buf,0,n);count+=n;
        lock(gate){written+=n;update(read,written,files,"ZIP / CRC32 / "+width+" lanes");}
       }
      }
      if(count!=entry.Length||crc!=(uint)crcField.GetValue(entry))throw new InvalidDataException("ZIP integrity failed: "+entry.FullName);
      lock(gate){files++;read+=entry.CompressedLength;update(read,written,files,"ZIP verified");}
     }
    }
   });
  }catch(AggregateException ex){throw ex.Flatten().InnerExceptions[0];}
  if(files!=items.Count||written!=total)throw new InvalidDataException("Incomplete ZIP.");
  return true;
 }
 internal static bool Split(string source){
  return Regex.IsMatch(source,@"(\.part\d+\.rar|\.r\d{2,}|\.7z\.\d{3,})$",RegexOptions.IgnoreCase)||
   (source.EndsWith(".rar",StringComparison.OrdinalIgnoreCase)&&File.Exists(Path.ChangeExtension(source,"r00")));
 }
 internal static string First(string path){
  if(Regex.IsMatch(path,@"\.r\d{2,}$",RegexOptions.IgnoreCase))return Path.ChangeExtension(path,"rar");
  return Regex.Replace(path,@"(?<=\.part)\d+(?=\.rar$)|(?<=\.7z\.)\d{3,}$",m=>"1".PadLeft(m.Length,'0'),RegexOptions.IgnoreCase);
 }
 public static string Extract(string source,string dest,string password,CancellationToken cancel,Action<long,long,int,string> update){
  return Expand(source,dest,password,cancel,update,6);
 }
 internal static string Expand(string source,string dest,string password,CancellationToken cancel,Action<long,long,int,string> update,int limit){
  source=Path.GetFullPath(First(source));dest=Directory.CreateDirectory(Path.GetFullPath(dest)).FullName;
  if(!File.Exists(source))throw new FileNotFoundException("Missing first volume: "+source);
  int slots=Math.Min(limit,Slots(dest));
  string root=Path.GetPathRoot(dest);
  DriveInfo drive=root.StartsWith(@"\\")?null:new DriveInfo(root);
  string stage=Path.Combine(dest,".strata-"+Guid.NewGuid().ToString("N").Substring(0,16));
  Directory.CreateDirectory(stage);
  try{
   cancel.ThrowIfCancellationRequested();
   using(var guard=new FileStream(source,FileMode.Open,FileAccess.Read,FileShare.Read)){
    if(Split(source)||!String.IsNullOrEmpty(password))
     Volumes(source,stage,password,drive,slots,cancel,update);
    else if(!source.EndsWith(".zip",StringComparison.OrdinalIgnoreCase)||!Zip(source,stage,drive,cancel,update,slots))
     Native(source,stage,drive,password,cancel,update);
   }
   string name=Regex.Replace(Stem(source),@"(\.part\d+|\.7z)$","",RegexOptions.IgnoreCase);
   string target=Path.Combine(dest,Safe(name));
   int retries=0;
   for(int i=0;;i++){
    cancel.ThrowIfCancellationRequested();var output=target+(i==0?"":" ("+i+")");
    try{Directory.Move(stage,output);return output;}
    catch(UnauthorizedAccessException){if(++retries>6)throw;Thread.Sleep(25<<retries);i--;}
    catch(IOException){if(!Directory.Exists(output)&&!File.Exists(output))throw;}
   }
  }finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
 }
}
