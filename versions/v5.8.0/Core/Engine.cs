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
    static void Check(P a,long code) {
        if(code<0) throw new InvalidDataException(Marshal.PtrToStringAnsi(archive_error_string(a)) ?? "Unsupported or damaged archive.");
    }
    static readonly Regex reserved=new Regex(@"^(CON|AUX|NUL|PRN|CLOCK\$|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³]) *(\.|$)",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    static string Safe(string path) {
        if(String.IsNullOrEmpty(path)||Path.IsPathRooted(path))throw new InvalidDataException("Missing or absolute entry name.");
        List<string> parts=new List<string>();
        foreach(string part in path.Split('/','\\')){
            if(part==""||part==".")continue;
            if(part.EndsWith(".")||part.EndsWith(" ")||part.IndexOfAny(Path.GetInvalidFileNameChars())>=0||reserved.IsMatch(part))
                throw new InvalidDataException("Unsafe path component: "+part);
            parts.Add(part);
        }
        return String.Join("\\",parts);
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
    static void Native(string source,string stage,DriveInfo drive,string password,CancellationToken cancel,Action<long,long,int,string> update){
            if(library==P.Zero)throw new PlatformNotSupportedException("Windows archive engine missing.");
            P a=archive_read_new();
            if(a==P.Zero)throw new OutOfMemoryException();
            try{
                Check(a,archive_read_support_format_all(a));
                Check(a,archive_read_support_filter_gzip(a)); Check(a,archive_read_support_filter_bzip2(a));
                Check(a,archive_read_support_filter_xz(a)); Check(a,archive_read_support_filter_zstd(a));
                Check(a,archive_read_support_filter_lzma(a));
                Check(a,archive_read_support_filter_lzip(a)); Check(a,archive_read_support_filter_compress(a));
                if(Regex.IsMatch(source,@"\.(gz|bz2|xz|zst|zstd|lzma|lz|Z)$",RegexOptions.IgnoreCase))Check(a,archive_read_support_format_raw(a));
                if(!String.IsNullOrEmpty(password))Check(a,archive_read_add_passphrase(a,Encoding.UTF8.GetBytes(password+"\0")));
                Check(a,archive_read_open_filename_w(a,source,(UIntPtr)262144));
                byte[] buf=new byte[1048576];
                long written=0,nextCheck=0;
                int files=0,entries=0;
                string format="";
                for(;;){
                    cancel.ThrowIfCancellationRequested();
                    P e;
                    int rc=archive_read_next_header(a,out e);
                    if(rc==1)break;
                    Check(a,rc);
                    if(++entries>1000000)throw new InvalidDataException("Archive exceeds one million entries.");
                    if(entries==1)format=Marshal.PtrToStringAnsi(archive_format_name(a))??"Archive";
                    bool raw=archive_format(a)==0x90000;
                    if(raw && archive_filter_code(a,0)==0)throw new InvalidDataException("Unknown compression.");
                    bool dir=archive_entry_filetype(e)==0x4000;
                    if((!dir&&archive_entry_filetype(e)!=0x8000)||archive_entry_symlink(e)!=P.Zero||archive_entry_hardlink(e)!=P.Zero)
                        throw new InvalidDataException("Links and special files are blocked.");
                    string rel=Safe(raw?Path.GetFileNameWithoutExtension(source):Marshal.PtrToStringUni(archive_entry_pathname_w(e)));
                    if(dir&&rel=="")continue;
                    if(rel=="")throw new InvalidDataException("Missing filename.");
                    string path=Path.GetFullPath(Path.Combine(stage,rel));
                    if(!path.StartsWith(stage+"\\",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Unsafe entry.");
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
            }finally{archive_read_free(a);}
    }
}