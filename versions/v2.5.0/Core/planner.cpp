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
