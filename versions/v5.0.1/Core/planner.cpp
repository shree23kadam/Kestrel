// Each transfer holds its own state. No allocation or cross-job state.
#define API extern "C" __declspec(dllexport)
API int width(int current,double speed,double latency,int samples) {
    if(samples%3) return current;
    double target=speed*(latency<.35?.55+latency:.9)/524288.;
    if(target>1.5*current) return current>=8?16:current*2;
    if(target<.65*current && current>1) return current/2;
    return current;
}
API void allocate(int n,const double* speed,const int* samples,int* slots){
    if(n==1){slots[0]=samples[0]<3?2:samples[0]<8?3:4;return;}
    bool ready=true;
    for(int i=0;i<n;i++){slots[i]=1;if(samples[i]<3)ready=false;}
    for(int j=n;j<4;j++){
        int best=0;
        for(int i=1;i<n;i++)
            if((ready?speed[i]:1.)*slots[best]>(ready?speed[best]:1.)*slots[i])best=i;
        slots[best]++;
    }
}
API int batch(int requested,int available,int lanes){
    // Keep spare work for peers during the final wave.
    int fair=(available+lanes-1)/lanes;
    return requested<fair?requested:fair;
}
extern "C" { int _fltused=0; }
// x64 Windows ABI. Caller holds both the buffer and request until finish returns.
using Handle=void*;
using U=unsigned long;
using Q=unsigned long long;
struct Request { Q internal,high,offset; Handle event; };
#define IMPORT extern "C" __declspec(dllimport)
IMPORT int WriteFile(Handle,const void*,U,U*,Request*);
IMPORT int GetOverlappedResult(Handle,Request*,U*,int);
IMPORT Handle CreateEventW(void*,int,int,const wchar_t*);
IMPORT int CloseHandle(Handle);
IMPORT U GetLastError();
IMPORT int recv(Q,char*,int,int);
IMPORT int WSAGetLastError();
API U submit(Handle file, Request* r, const void* data, U size,Q offset){
    r->internal=r->high=0;
    r->offset=offset;
    r->event=CreateEventW(nullptr,1,0,nullptr);
    if(!r->event)return GetLastError();
    if(!WriteFile(file,data,size,nullptr,r)){
        U err=GetLastError();
        if(err!=997){CloseHandle(r->event);return err;}
    }
    return 0;
}
API U finish(Handle file,Request* r,U expected){
    U written=0;
    U err=GetOverlappedResult(file,r,&written,1)?(written==expected?0:29):GetLastError();
    CloseHandle(r->event);
    return err;
}
// Drain immediately available bytes only. Python handles waiting and timeouts.
API int drain(Q sock,char* buf,int size){
    int have=0;
    while(have<size){
        int n=recv(sock,buf+have,size-have,0);
        if(n<0)return have?have:-WSAGetLastError();
        if(!n)break;
        have+=n;
    }
    return have;
}
