using System;
using System.IO;
using System.Threading;
using System.Text;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using P=System.IntPtr;

internal static partial class Engine {
    const string D="archiveint.dll";
    [DllImport("kernel32", CharSet=CharSet.Unicode)] static extern P LoadLibraryW(string path);
    static readonly P library=LoadLibraryW(Path.Combine(Environment.SystemDirectory,D));
    [DllImport(D)] static extern P archive_read_new();
    [DllImport(D)] static extern int archive_read_support_format_all(P a);
    [DllImport(D)] static extern int archive_read_support_format_raw(P a);
    [DllImport(D)] static extern int archive_read_support_filter_gzip(P a);
    [DllImport(D)] static extern int archive_read_support_filter_bzip2(P a);
    [DllImport(D)] static extern int archive_read_support_filter_xz(P a);
    [DllImport(D)] static extern int archive_read_support_filter_zstd(P a);
    [DllImport(D)] static extern int archive_read_support_filter_lzma(P a);
    [DllImport(D)] static extern int archive_read_support_filter_lz4(P a);
    [DllImport(D)] static extern int archive_read_support_filter_lzip(P a);
    [DllImport(D)] static extern int archive_read_support_filter_compress(P a);
    [DllImport(D)] static extern int archive_read_add_passphrase(P a,byte[] password);
    [DllImport(D,CharSet=CharSet.Unicode,ExactSpelling=true)] static extern int archive_read_open_filename_w(P a,string path,UIntPtr block);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int OpenCb(P a, P client);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate IntPtr ReadCb(P a, P client, out P buffer);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int CloseCb(P a, P client);
    [DllImport(D)] static extern int archive_read_open(P a,P client,OpenCb open,ReadCb read,CloseCb close);
    [DllImport(D)] static extern int archive_read_set_read_callback(P a,ReadCb read);
    [DllImport(D)] static extern int archive_read_set_open_callback(P a,OpenCb open);
    [DllImport(D)] static extern int archive_read_set_close_callback(P a,CloseCb close);
    [DllImport(D)] static extern int archive_read_set_callback_data(P a,P client);
    [DllImport(D)] static extern int archive_read_open1(P a);
    [DllImport(D)] static extern int archive_read_next_header(P a,out P entry);
    [DllImport(D)] static extern P archive_entry_pathname_w(P e);
    [DllImport(D)] static extern P archive_entry_symlink(P e);
    [DllImport(D)] static extern P archive_entry_hardlink(P e);
    [DllImport(D)] static extern int archive_entry_filetype(P e);
    [DllImport(D)] static extern long archive_entry_size(P e);
    [DllImport(D)] static extern int archive_entry_size_is_set(P e);
    [DllImport(D)] static extern int archive_format(P a);
    [DllImport(D)] static extern int archive_filter_code(P a,int n);
    [DllImport(D)] static extern P archive_format_name(P a);
    [DllImport(D)] static extern long archive_filter_bytes(P a,int n);
    [DllImport(D)] static extern long archive_read_data(P a,[Out] byte[] buf,UIntPtr size);
    [DllImport(D)] static extern P archive_error_string(P a);
    [DllImport(D)] static extern int archive_read_close(P a);
    [DllImport(D)] static extern int archive_read_free(P a);

    static readonly byte[] RAR5 = new byte[] { 0x52,0x61,0x72,0x21,0x1A,0x07,0x01,0x00 };
    static readonly byte[] RAR4 = new byte[] { 0x52,0x61,0x72,0x21,0x1A,0x07,0x00 };

    static void Check(P a,long code) {
        if(code<0) throw new InvalidDataException(Marshal.PtrToStringAnsi(archive_error_string(a)) ?? "Unsupported or damaged archive.");
    }
    static bool IsEncryptedHeaderError(Exception ex){
        string m = (ex == null || ex.Message == null) ? "" : ex.Message.ToLowerInvariant();
        return m.Contains("encrypt") || m.Contains("password") || m.Contains("passphrase");
    }
    static string DetectRar(string source){
        try{
            // Wait briefly for initial bytes (stream-extract starts before download writes).
            byte[] buf = new byte[8];
            int n = 0;
            for(int tries=0; tries<100 && n < RAR4.Length; tries++){
                using (var f = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.ReadWrite|FileShare.Delete)){
                    n = f.Read(buf, 0, buf.Length);
                }
                if(n >= RAR4.Length) break;
                Thread.Sleep(100);
            }
            if (n >= RAR5.Length) {
                bool ok=true; for(int i=0;i<RAR5.Length;i++) if(buf[i]!=RAR5[i]){ok=false;break;}
                if(ok) return "RAR5"; // 52 61 72 21 1A 07 01 00 (offset 0, no EOCD/footer)
            }
            if (n >= RAR4.Length) {
                bool ok=true; for(int i=0;i<RAR4.Length;i++) if(buf[i]!=RAR4[i]){ok=false;break;}
                if(ok) return "RAR4"; // 52 61 72 21 1A 07 00
            }
        }catch(Exception){}
        return null;
    }

    static readonly Regex reserved=new Regex(@"^(CON|AUX|NUL|PRN|CLOCK\$|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³]) *(\.|$)",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    static string Safe(string path) {
        if(String.IsNullOrEmpty(path)||Path.IsPathRooted(path))throw new InvalidDataException("Missing or absolute entry name.");
        List<string> parts=new List<string>();
        foreach(string part in path.Split('/','\\')){
            if(part==""||part==".")continue;
            if(part==".."||part.EndsWith(".")||part.EndsWith(" ")||part.IndexOfAny(Path.GetInvalidFileNameChars())>=0||reserved.IsMatch(part))
                throw new InvalidDataException("Unsafe path component: "+part);
            parts.Add(part);
        }
        if(parts.Count==0) return "";
        return String.Join("\\",parts.ToArray());
    }
    public static string Stem(string path){
        string name=Path.GetFileNameWithoutExtension(path);
        if(name.EndsWith(".tar",StringComparison.OrdinalIgnoreCase))name=Path.GetFileNameWithoutExtension(name);
        return String.IsNullOrWhiteSpace(name)?"Extracted":name;
    }
    static void Space(DriveInfo drive,long needed){
        if(drive!=null && drive.AvailableFreeSpace-(256L<<20)<needed)
            throw new IOException("Low space. Strata reserves 256 MiB on the destination drive.");
    }
    static P Open(string source,string password){
            if(library==P.Zero)throw new PlatformNotSupportedException("Windows archive engine missing.");
            string rar = DetectRar(source);
            P a=archive_read_new();
            if(a==P.Zero)throw new OutOfMemoryException();
            try{
                Check(a,archive_read_support_format_all(a));
                Check(a,archive_read_support_filter_gzip(a)); Check(a,archive_read_support_filter_bzip2(a));
                Check(a,archive_read_support_filter_xz(a)); Check(a,archive_read_support_filter_zstd(a));
                Check(a,archive_read_support_filter_lzma(a));
                Check(a,archive_read_support_filter_lzip(a)); Check(a,archive_read_support_filter_compress(a));
                // Raw single-stream mode is only for explicit compressed payloads, never for RAR containers.
                if(rar == null && Regex.IsMatch(source,@"\.(gz|bz2|xz|zst|zstd|lzma|lz|Z)$",RegexOptions.IgnoreCase))Check(a,archive_read_support_format_raw(a));
                if(!String.IsNullOrEmpty(password))Check(a,archive_read_add_passphrase(a,Encoding.UTF8.GetBytes(password+"\0")));
                Check(a,archive_read_open_filename_w(a,source,(UIntPtr)262144));
                return a;
            }catch(InvalidDataException ex){
                archive_read_free(a);
                if (rar != null && String.IsNullOrEmpty(password) && IsEncryptedHeaderError(ex))
                    throw new InvalidDataException("RAR header encryption is enabled; filenames cannot be read without the correct password.");
                throw;
            }catch{
                archive_read_free(a);
                throw;
            }
    }

    sealed class StreamSource {
        public readonly Stream Input;
        public readonly byte[] Buf = new byte[1048576];
        public GCHandle Pin;
        public StreamSource(Stream input){ Input = input; Pin = GCHandle.Alloc(Buf, GCHandleType.Pinned); }
        public void Free(){ if(Pin.IsAllocated) Pin.Free(); }
    }
    static int OpenNoop(P a, P c) { return 0; } // ARCHIVE_OK
    static int CloseNoop(P a, P c) { return 0; }
    static IntPtr ReadStream(P a, P c, out P buffer) {
        buffer = P.Zero;
        try {
            GCHandle h = GCHandle.FromIntPtr(c);
            StreamSource src = (StreamSource)h.Target;
            int n = src.Input.Read(src.Buf, 0, src.Buf.Length);
            if (n <= 0) return IntPtr.Zero; // EOF
            buffer = src.Pin.AddrOfPinnedObject();
            return (IntPtr)n;
        } catch {
            buffer = P.Zero;
            return IntPtr.Zero;
        }
    }
    static readonly OpenCb OpenNoopCb = OpenNoop;
    static readonly CloseCb CloseNoopCb = CloseNoop;
    static readonly ReadCb ReadStreamCb = ReadStream;

    // Reads a growing file: waits for more bytes when at EOF until 'done' file appears or cancel.
    sealed class FollowSource {
        public readonly string Path;
        public readonly string DonePath;
        public readonly string ErrorPath;
        public readonly CancellationToken Cancel;
        public FileStream Fs;
        public readonly byte[] Buf = new byte[1048576];
        public GCHandle Pin;
        public FollowSource(string path, string donePath, string errorPath, CancellationToken cancel){
            Path=path; DonePath=donePath; ErrorPath=errorPath; Cancel=cancel;
            Fs=new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite|FileShare.Delete);
            Pin=GCHandle.Alloc(Buf, GCHandleType.Pinned);
        }
        public void Free(){ try{ if(Fs!=null) Fs.Dispose(); }catch{} if(Pin.IsAllocated) Pin.Free(); }
    }
    static int OpenFollow(P a, P c) { return 0; }
    static int CloseFollow(P a, P c) { return 0; }
    static IntPtr ReadFollow(P a, P c, out P buffer) {
        buffer = P.Zero;
        try {
            GCHandle h = GCHandle.FromIntPtr(c);
            FollowSource src = (FollowSource)h.Target;
            for(;;){
                src.Cancel.ThrowIfCancellationRequested();
                int n = src.Fs.Read(src.Buf, 0, src.Buf.Length);
                if (n > 0) {
                    buffer = src.Pin.AddrOfPinnedObject();
                    return (IntPtr)n;
                }
                if (File.Exists(src.ErrorPath)) return IntPtr.Zero; // download/extractor aborted
                if (File.Exists(src.DonePath)) {
                    // final drain after download completion
                    n = src.Fs.Read(src.Buf, 0, src.Buf.Length);
                    if (n > 0) { buffer = src.Pin.AddrOfPinnedObject(); return (IntPtr)n; }
                    return IntPtr.Zero;
                }
                Thread.Sleep(100);
            }
        } catch {
            buffer = P.Zero;
            return IntPtr.Zero; // signals EOF/error to libarchive; caller sees read failure
        }
    }
    static readonly OpenCb OpenFollowCb = OpenFollow;
    static readonly CloseCb CloseFollowCb = CloseFollow;
    static readonly ReadCb ReadFollowCb = ReadFollow;

    static P OpenStream(Stream input, string password, string hintName){
            if(library==P.Zero)throw new PlatformNotSupportedException("Windows archive engine missing.");
            P a=archive_read_new();
            if(a==P.Zero)throw new OutOfMemoryException();
            StreamSource src = new StreamSource(input);
            GCHandle handle = GCHandle.Alloc(src);
            try{
                Check(a,archive_read_support_format_all(a));
                Check(a,archive_read_support_filter_gzip(a)); Check(a,archive_read_support_filter_bzip2(a));
                Check(a,archive_read_support_filter_xz(a)); Check(a,archive_read_support_filter_zstd(a));
                Check(a,archive_read_support_filter_lzma(a));
                Check(a,archive_read_support_filter_lzip(a)); Check(a,archive_read_support_filter_compress(a));
                if(!String.IsNullOrEmpty(password))Check(a,archive_read_add_passphrase(a,Encoding.UTF8.GetBytes(password+"\0")));
                // Use callback reader so extraction can run while bytes are arriving.
                Check(a,archive_read_open(a, GCHandle.ToIntPtr(handle), OpenNoopCb, ReadStreamCb, CloseNoopCb));
                return a;
            }catch{
                if(handle.IsAllocated) handle.Free();
                src.Free();
                archive_read_free(a);
                throw;
            }
    }

    internal static void Follow(string source,string stage,string donePath,string errorPath,string password,CancellationToken cancel,Action<long,long,int,string> update){
            if(library==P.Zero)throw new PlatformNotSupportedException("Windows archive engine missing.");
            string rar = DetectRar(source);
            DriveInfo drive=null;
            try{
                string root = Path.GetPathRoot(Path.GetFullPath(stage));
                if(!String.IsNullOrEmpty(root)) drive = new DriveInfo(root);
            }catch{}
            P a=archive_read_new();
            if(a==P.Zero)throw new OutOfMemoryException();
            FollowSource src = new FollowSource(source, donePath, errorPath, cancel);
            GCHandle handle = GCHandle.Alloc(src);
            try{
                Check(a,archive_read_support_format_all(a));
                Check(a,archive_read_support_filter_gzip(a)); Check(a,archive_read_support_filter_bzip2(a));
                Check(a,archive_read_support_filter_xz(a)); Check(a,archive_read_support_filter_zstd(a));
                Check(a,archive_read_support_filter_lzma(a));
                Check(a,archive_read_support_filter_lzip(a)); Check(a,archive_read_support_filter_compress(a));
                if(!String.IsNullOrEmpty(password))Check(a,archive_read_add_passphrase(a,Encoding.UTF8.GetBytes(password+"\0")));
                Check(a,archive_read_open(a, GCHandle.ToIntPtr(handle), OpenFollowCb, ReadFollowCb, CloseFollowCb));
                RunArchive(a, source, stage, drive, password, rar, cancel, update);
            }catch(InvalidDataException ex){
                if (rar != null && String.IsNullOrEmpty(password) && IsEncryptedHeaderError(ex))
                    throw new InvalidDataException("RAR header encryption is enabled; filenames cannot be read without the correct password.");
                throw;
            }finally{
                try{archive_read_free(a);}catch{}
                if(handle.IsAllocated) handle.Free();
                src.Free();
            }
    }

    static string EntryName(P a, P e, string source, bool raw){
        // Read name from the sequential entry/file header (RAR4 type 0x74 / RAR5 vint type 2, parsed by libarchive).
        P p = archive_entry_pathname_w(e);
        string name = p == P.Zero ? null : Marshal.PtrToStringUni(p);
        if(!String.IsNullOrEmpty(name)) return name;
        // Only raw compressed single-stream payloads have no embedded filename; derive from source.
        // Never fabricate a name for real container archives (RAR/ZIP/7z) — missing name means damage/encryption.
        if(raw){
            string n = Path.GetFileName(source);
            string baseName = Path.GetFileNameWithoutExtension(n);
            if(baseName.EndsWith(".tar",StringComparison.OrdinalIgnoreCase)) baseName = Path.GetFileNameWithoutExtension(baseName);
            return String.IsNullOrWhiteSpace(baseName) ? "Extracted" : baseName;
        }
        string fmt = Marshal.PtrToStringAnsi(archive_format_name(a)) ?? "";
        if(fmt.IndexOf("RAR", StringComparison.OrdinalIgnoreCase) >= 0)
            throw new InvalidDataException("RAR entry name is missing (damaged archive, or header encryption enabled without the correct password).");
        throw new InvalidDataException("Archive entry has no filename.");
    }

    public sealed class Entry { public string Path; public long Size; }
    public static System.Collections.Generic.IEnumerable<Entry> List(string source,CancellationToken cancel){
            string rar = DetectRar(source);
            P a=Open(source,"");
            try{
                int entries=0;
                for(;;){
                    cancel.ThrowIfCancellationRequested();
                    P e; int rc;
                    try { rc=archive_read_next_header(a,out e); }
                    catch(InvalidDataException ex){
                        if(rar != null && IsEncryptedHeaderError(ex))
                            throw new InvalidDataException("RAR header encryption is enabled; filenames cannot be read without the correct password.");
                        throw;
                    }
                    if(rc==1)break; Check(a,rc);
                    if(++entries>1000000)throw new InvalidDataException("Archive exceeds one million entries.");
                    string fmt = Marshal.PtrToStringAnsi(archive_format_name(a)) ?? "";
                    bool raw=archive_format(a)==0x90000;
                    if(raw && archive_filter_code(a,0)==0)throw new InvalidDataException("Unknown compression.");
                    bool isRar = rar != null || fmt.IndexOf("RAR", StringComparison.OrdinalIgnoreCase) >= 0;
                    if(isRar) raw=false; // RAR is a sequential block format with per-entry file headers; no raw fallback.
                    bool dir=archive_entry_filetype(e)==0x4000;
                    if((!dir&&archive_entry_filetype(e)!=0x8000)||archive_entry_symlink(e)!=P.Zero||archive_entry_hardlink(e)!=P.Zero)
                        throw new InvalidDataException("Links and special files are blocked.");
                    string rel=Safe(EntryName(a,e,source,raw));
                    if(dir||rel=="")continue;
                    long size=archive_entry_size_is_set(e)!=0?archive_entry_size(e):0;
                    yield return new Entry{Path=rel.Replace('\\','/'),Size=size<0?0:size};
                }
                if(entries==0)throw new InvalidDataException("No entries found.");
                Check(a,archive_read_close(a));
            }finally{ archive_read_free(a); }
    }
    static void Native(string source,string stage,DriveInfo drive,string password,CancellationToken cancel,Action<long,long,int,string> update){
            string rar = DetectRar(source);
            P a=Open(source,password);
            try{
                RunArchive(a, source, stage, drive, password, rar, cancel, update);
            }finally{archive_read_free(a);}
    }

    static void RunArchive(P a,string source,string stage,DriveInfo drive,string password,string rar,CancellationToken cancel,Action<long,long,int,string> update){
            try{
                byte[] buf=new byte[1048576];
                long written=0,nextCheck=0;
                int files=0,entries=0;
                string format="";
                for(;;){
                    cancel.ThrowIfCancellationRequested();
                    P e;
                    int rc;
                    try { rc=archive_read_next_header(a,out e); }
                    catch(InvalidDataException ex){
                        if(rar != null && IsEncryptedHeaderError(ex))
                            throw new InvalidDataException("RAR header encryption is enabled; filenames cannot be read without the correct password.");
                        throw;
                    }
                    if(rc==1)break;
                    Check(a,rc);
                    if(++entries>1000000)throw new InvalidDataException("Archive exceeds one million entries.");
                    string fmt = Marshal.PtrToStringAnsi(archive_format_name(a)) ?? "";
                    if(entries==1)format= fmt=="" ? "Archive" : fmt;
                    bool raw=archive_format(a)==0x90000;
                    if(raw && archive_filter_code(a,0)==0)throw new InvalidDataException("Unknown compression.");
                    bool isRar = rar != null || fmt.IndexOf("RAR", StringComparison.OrdinalIgnoreCase) >= 0;
                    if(isRar) raw=false; // never dump RAR bytes into a source-derived/fallback name
                    bool dir=archive_entry_filetype(e)==0x4000;
                    if((!dir&&archive_entry_filetype(e)!=0x8000)||archive_entry_symlink(e)!=P.Zero||archive_entry_hardlink(e)!=P.Zero)
                        throw new InvalidDataException("Links and special files are blocked.");
                    string rel=Safe(EntryName(a,e,source,raw)); // filename/extension from the entry header
                    if(dir&&rel=="")continue;
                    if(rel=="")throw new InvalidDataException("Missing filename.");
                    string path=Path.GetFullPath(Path.Combine(stage,rel));
                    if(!path.StartsWith(stage+"\\",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Unsafe entry path.");
                    if(dir){Directory.CreateDirectory(path);continue;}
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    long size=archive_entry_size_is_set(e)!=0?archive_entry_size(e):-1;
                    if(size>=(64L<<20))Space(drive,size);
                    long actual=0;
                    using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,65536,FileOptions.SequentialScan)){
                        for(;;){
                            cancel.ThrowIfCancellationRequested();
                            long n=archive_read_data(a,buf,(UIntPtr)buf.Length);
                            Check(a,n);
                            if(n==0)break;
                            if(written>=nextCheck){Space(drive,n);nextCheck=written+(16L<<20);}
                            output.Write(buf,0,(int)n);
                            actual+=n;written+=n;
                            update(archive_filter_bytes(a,-1),written,files,format);
                        }
                    }
                    if(size>=0&&actual!=size)throw new InvalidDataException("Incomplete entry: "+rel);
                    files++;
                    update(archive_filter_bytes(a,-1),written,files,format);
                }
                if(entries==0)throw new InvalidDataException("No entries found.");
                Check(a,archive_read_close(a));
            }finally{}
    }
}