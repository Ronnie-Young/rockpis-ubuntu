// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>

#ifndef SYS
#define SYS "/sys"
#endif
#ifndef CONF
#define CONF "/etc/default/rockpis-leds"
#endif
typedef struct {
    char name[96];
    int shot;
} Lamp;
typedef struct { unsigned long long read, written; } Counts;
static Lamp green = {"rockpis:green:power", 0}, blue = {"rockpis:blue:user", 0};
static int poll_ms = 250, pulse_ms = 30, hz = 4, debug = 0, automatic = 1;
static volatile sig_atomic_t done;
static char disk[64], statfile[PATH_MAX];

static void quit(int sig) { (void)sig; done = 1; }
static int valid_name(const char *s) {
    return *s && strlen(s) < sizeof(green.name) &&
        strspn(s, "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ:_-") == strlen(s);
}
static int config(void) {
    FILE *f = fopen(CONF, "re");
    if (!f) return errno == ENOENT ? 0 : -1;
    char row[256];
    int rc = -1;
    while (fgets(row, sizeof row, f)) {
        row[strcspn(row, "\r\n")] = 0;
        if (!*row || row[0] == '#') continue;
        char *v = strchr(row, '=');
        if (!v || !v[1]) goto bad;
        *v++ = 0;
        if (!strcmp(row, "READ_LED") || !strcmp(row, "WRITE_LED")) {
            if (!valid_name(v)) goto bad;
            strcpy((row[0] == 'R' ? &green : &blue)->name, v);
            continue;
        }
        char *end;
        long n = strtol(v, &end, 10);
        if (*end || n < 0 || n > 60000) goto bad;
        if (!strcmp(row, "POLL_MS")) poll_ms = (int)n;
        else if (!strcmp(row, "ON_MS")) pulse_ms = (int)n;
        else if (!strcmp(row, "MAX_HZ")) hz = (int)n;
        else if (!strcmp(row, "DEBUG")) debug = (int)n;
        else if (!strcmp(row, "AUTOSTART")) automatic = (int)n;
        else goto bad;
    }
    if (ferror(f) || !strcmp(green.name, blue.name) || hz < 1 || hz > 20 ||
        poll_ms < 50 || pulse_ms < 1 || debug > 1 || automatic > 1) goto bad;
    int limit = (1000+hz-1)/hz;
    if (poll_ms < limit) poll_ms = limit;
    if (pulse_ms+10 > poll_ms) goto bad;
    rc = 0;
bad:
    fclose(f);
    if (rc) fprintf(stderr, "无效配置 %s\n", CONF);
    return rc;
}
static int identify(unsigned maj, unsigned min) {
    char link[128], p[PATH_MAX], *base;
    snprintf(link, sizeof link, SYS "/dev/block/%u:%u", maj, min);
    if (!realpath(link, p)) return -1;
    if (snprintf(statfile, sizeof statfile, "%s/partition", p) >= (int)sizeof statfile) return -1;
    if (access(statfile, F_OK) == 0) {
        base = strrchr(p, '/');
        if (!base) return -1;
        *base = 0;
    }
    base = strrchr(p, '/');
    if (!base || base-p < 6 || strncmp(base-6, "/block/", 7)) return -1;
    ++base;
    if (strncmp(base, "mmcblk", 6) || !base[6] || base[6+strspn(base+6,"0123456789")] ||
        strlen(base) >= sizeof disk) return -1;
    strcpy(disk, base);
    snprintf(statfile, sizeof statfile, SYS "/class/block/%s/stat", disk);
    return 0;
}
static int sample(Counts *s) {
    FILE *f = fopen(statfile, "re");
    if (!f) return -1;
    unsigned long long a,b,c,d,e;
    int ok = fscanf(f,"%llu %llu %llu %llu %llu %llu %llu",
                    &a,&b,&s->read,&c,&d,&e,&s->written) == 7;
    fclose(f);
    return ok ? 0 : -1;
}
static FILE *attr(Lamp *l, const char *key, const char *mode) {
    char p[256];
    snprintf(p,sizeof p,SYS "/class/leds/%s/%s",l->name,key);
    return fopen(p,mode);
}
static int put(Lamp *l, const char *key, const char *value) {
    FILE *f = attr(l,key,"we");
    if (!f) return -1;
    int n = fprintf(f,"%s\n",value);
    return fclose(f) == 0 && n > 0 ? 0 : -1;
}
static int trigger(Lamp *l, char *out, size_t cap) {
    FILE *f = attr(l,"trigger","re");
    if (!f) return -1;
    char buf[4096];
    int ok = fgets(buf,sizeof buf,f) != NULL;
    fclose(f);
    char *t = ok ? strchr(buf,'[') : NULL;
    if (!t || !strchr(t,']')) return -1;
    strchr(t,']')[1] = 0;
    size_t len = strlen(t);
    if (len >= cap) return -1;
    memcpy(out,t,len+1);
    return 0;
}
static int dark(Lamp *l) {
    l->shot = 0;
    return put(l,"trigger","none") || put(l,"brightness","0");
}
static int prepare(Lamp *l) {
    char ms[24], t[128];
    snprintf(ms,sizeof ms,"%d",pulse_ms);
    if (dark(l)) return -1;
    if (put(l,"trigger","oneshot") || trigger(l,t,sizeof t) || strcmp(t,"[oneshot]") ||
        put(l,"invert","0") || put(l,"delay_on",ms) || put(l,"delay_off","10")) return dark(l);
    l->shot = 1;
    return 0;
}
static int flash(Lamp *l) {
    return put(l,l->shot ? "shot":"brightness","1");
}
static struct timespec after(struct timespec t, int ms) {
    t.tv_sec += ms/1000;
    t.tv_nsec += (ms%1000)*1000000L;
    if (t.tv_nsec >= 1000000000L) { t.tv_sec++; t.tv_nsec -= 1000000000L; }
    return t;
}
static void pause_to(struct timespec t) {
    while (!done && clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,NULL)==EINTR) {}
}
// Both counters belong to a single snapshot. A decrease re-baselines only that counter.
static int events(Counts prev, Counts next) {
    return (next.read > prev.read) | ((next.written > prev.written) << 1);
}
static int emit(int bits, struct timespec now) {
    int fail = 0;
    if (bits & 1) fail |= flash(&green);
    if (bits & 2) fail |= flash(&blue);
    if (((bits & 1) && !green.shot) || ((bits & 2) && !blue.shot)) {
        pause_to(after(now,pulse_ms));
        if ((bits & 1) && !green.shot) fail |= put(&green,"brightness","0");
        if ((bits & 2) && !blue.shot) fail |= put(&blue,"brightness","0");
    }
    return fail;
}
static int monitor(Counts prev) {
    if (prepare(&green) || prepare(&blue)) return 1;
    if (debug) fprintf(stderr,"%s read=%s write=%s interval=%d ms\n", disk,
                       green.shot?"oneshot":"software",blue.shot?"oneshot":"software",poll_ms);
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    while (!done) {
        pause_to(after(t,poll_ms));
        if (!done) {
            Counts cur;
            if (sample(&cur)) return 1;
            clock_gettime(CLOCK_MONOTONIC,&t);
            if (emit(events(prev,cur),t)) return 1;
            prev = cur;
        }
    }
    return 0;
}
int main(int argc,char **argv) {
    if (argc != 2 || config()) return 2;
    const char *op = argv[1];
    if (!strcmp(op,"enabled")) return automatic || access("/run/rockpis-leds-manual",F_OK)==0 ? 0:1;
    if (!strcmp(op,"off")) return dark(&blue) | dark(&green);
    if (!strcmp(op,"restore-default"))
        return put(&blue,"trigger","heartbeat") | put(&green,"trigger","default-on");
    signal(SIGTERM,quit);
    signal(SIGINT,quit);
    if (!strcmp(op,"test")) {
        int rc = dark(&blue) | dark(&green);
        for (int i=1; !rc && i<=3 && !done; ++i) {
            struct timespec t;
            clock_gettime(CLOCK_MONOTONIC,&t);
            pulse_ms=200;
            rc=emit(i,t);
            pause_to(after(t,400));
        }
        return rc | dark(&green) | dark(&blue);
    }
    struct stat root;
    Counts now;
    if (stat("/",&root) || identify(major(root.st_dev),minor(root.st_dev))) {
        fprintf(stderr,"根目录没有直接对应的 MMC 物理盘，不支持 dm、RAID、overlay 或网络根。\n");
        return 1;
    }
    if (sample(&now)) { perror(statfile); return 1; }
    if (!strcmp(op,"status")) {
        char w[128], r[128];
        if (trigger(&blue,w,sizeof w) || trigger(&green,r,sizeof r)) return 1;
        printf("系统盘     /dev/%s\n蓝灯 写入  %s  累计 %llu 个扇区\n绿灯 读取  %s  累计 %llu 个扇区\n",
               disk,w,now.written,r,now.read);
        return 0;
    }
    if (strcmp(op,"run")) return 2;
    int rc=monitor(now);
    if (rc) fprintf(stderr,"LED 或统计接口不可用，将由 systemd 重试。\n");
    return rc | dark(&blue) | dark(&green);
}
