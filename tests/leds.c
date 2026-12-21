#define SYS "./sys"
#define CONF "./config"
#define main monitor_entry
#include "../packages/rockpis-leds/monitor.c"
#undef main
#include <assert.h>

static void check(Lamp *l,const char *k,int value) {
    FILE *f=attr(l,k,"r");
    int n;
    assert(f && fscanf(f,"%d",&n)==1 && n==value);
    fclose(f);
}
int main(void) {
    assert(!config());
    assert(poll_ms==250 && pulse_ms==30 && hz==4 && automatic);
    assert(!identify(179,1) && !strcmp(disk,"mmcblk0"));
    assert(!identify(179,2) && !strcmp(disk,"mmcblk0"));
    assert(!identify(179,10) && !strcmp(disk,"mmcblk1"));
    assert(identify(253,0) && identify(42,9));
    assert(!identify(179,10));
    Counts v;
    assert(!sample(&v) && v.read==123 && v.written==456);
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC,&now);
    for (int n=0;n<4;n++) {
        Counts next={123+(n&1),456+((n&2)!=0)};
        assert(events(v,next)==n);
        green.shot=blue.shot=1;
        assert(!put(&green,"shot","0") && !put(&blue,"shot","0"));
        assert(!emit(n,now));
        check(&green,"shot",n&1);
        check(&blue,"shot",(n&2)!=0);
    }
    assert(!events(v,(Counts){0,0}));
    assert(events(v,(Counts){0,457})==2);
    assert(!prepare(&blue) && !prepare(&green));
    assert(!green.shot && !blue.shot);
    assert(!emit(3,now));
    check(&green,"brightness",0);
    check(&blue,"brightness",0);
    puts("PASS MMC parent, invalid storage, read, write, idle, simultaneous, reset, software cleanup");
}
