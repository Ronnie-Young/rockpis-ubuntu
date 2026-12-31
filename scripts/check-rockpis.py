#!/usr/bin/python3 -I
"""ROCK Pi S V1.3 acceptance checks. Standard library only, no persistent installation."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import ipaddress
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import uuid
import zlib

BASELINE = '6.18.70-rockpis-v13'
GW1 = '6.18.70-rockpis-v13-gw1'
GW2 = '6.18.70-rockpis-v13-gw2'
RELEASES = (BASELINE, GW1, GW2)
KERNEL = os.uname().release
MODEL = 'Radxa ROCK Pi S V1.3 (early, microSD)'
ROOT_ID = '9a0619f0-ee61-4020-afc2-bfd68ee7734f'
BOOT_ID = 'ae2d4abe-2406-4a87-8c20-04454f00634a'
DISK_ID = 'e80add76-4647-41dd-a5c8-c130d1300003'
ROOT_UUID = '4e0a56a4-df52-406e-b776-8b7b15e92604'
LEGACY_ROOT_START = 262144
ROOT_START = 165888
COMPACT_START = 32768
COMPACT_DISK = '87e123c2-06e0-47c8-a527-9f72643b25a0'
COMPACT_ID = '694eca04-8390-4efe-91d8-257958ad7d89'
COMPACT_UUID = '3bb8c0a3-d826-4a67-b3f1-0915317fa2a8'
SWAP_ID = '603c6e48-6557-4b79-8b80-97006d8025df'
SWAP_MIB = Path('/usr/lib/rockpis/swap-mib')
MIB = 1024*1024
# Exact ranges verified in the 20210924 stock image. No arbitrary device parameter.
REGIONS = (
    ('idbloader', 32768, 129164, '6434bad39d2ac7f63f3bc7ec44683f1f77d9827bb035741a993b6d1ea5654a2c'),
    ('U-Boot', 8388608, 1048576, 'b681e4849504f469b16a75623308ae91fb820fbceb01c07f39d49e2cce898b51'),
    ('trust', 12582912, 1048576, '57ec54fb61de8c7f844be60229bc25677818abff4f7839bfac0cb4db749cb98f'),
)
# Published v26.04-rc2, Actions 50738383271. Exclude credentials and optional overlays.
BOOT_FILES = {
    'Image': '33e4ba40e5b71aefd071a0a67d97b7534df6b3efca2f13545f4341ca8fd38fc6',
    'boot.scr': '4d743dd099665408f0d5d8f0ccfd8eaf4df3d1e4e441c8a08804ad1e37b36e5a',
    'initrd.img': 'b1b547086950999c96057327fa3bcfec8a636cc7e1bfbc3e0acb5eef379aab0e',
    'rockchip/rk3308-rock-pi-s.dtb': '633d62410483215b5c5f2a02cb0c5e379fb5b9c6412543c54457346596a6763a',
    'rockchip/rk3308-rock-pi-s-sdnand.dtb': 'a317b67bae546d4ebb56afc7199de56493b372b03d58cdf0b900eb9b9b7f13cb',
}
REQUIRED = """ARCH_ROCKCHIP=y SMP=y ARM_PSCI_FW=y CPUFREQ_DT=y SERIAL_8250_CONSOLE=y SERIAL_8250_DW=y
MMC=y MMC_DW_ROCKCHIP=y MMC_BLOCK=y PWRSEQ_SIMPLE=y REGULATOR_FIXED_VOLTAGE=y
REGULATOR_PWM=y PWM_ROCKCHIP=y CLK_RK3308=y ROCKCHIP_IODOMAIN=y ROCKCHIP_THERMAL=y
GPIO_ROCKCHIP=y DWMAC_ROCKCHIP=y STMMAC_ETH=y REALTEK_PHY=y RTW88_8723DS=m BT_HCIUART_RTL=y
EXT4_FS=y EFI_PARTITION=y VFAT_FS=y BLK_DEV_INITRD=y RD_GZIP=y DEVTMPFS=y CGROUPS=y MEMCG=y
SECCOMP=y BPF_SYSCALL=y SECURITY_APPARMOR=y ZRAM=y FW_LOADER_COMPRESS_ZSTD=y NEW_LEDS=y
LEDS_CLASS=y LEDS_GPIO=y LEDS_TRIGGERS=y LEDS_TRIGGER_ONESHOT=y LEDS_TRIGGER_TIMER=y
LEDS_TRIGGER_HEARTBEAT=y LEDS_TRIGGER_DEFAULT_ON=y GPIO_CDEV=y I2C_RK3X=y I2C_CHARDEV=m
SPI_ROCKCHIP=m IIO=y HWMON=y ROCKCHIP_SARADC=y SND_SOC_ROCKCHIP_I2S_TDM=m SND_SOC_RK3308=m
SND_SIMPLE_CARD=m USB_DWC2_DUAL_ROLE=y USB_CONFIGFS=m USB_CONFIGFS_ACM=y USB_CONFIGFS_ECM=y
OF_OVERLAY=y USB_CONFIGFS_SERIAL=y USB_CONFIGFS_NCM=y USB_CONFIGFS_RNDIS=y
USB_CONFIGFS_MASS_STORAGE=y USB_CONFIGFS_F_FS=y USB_CONFIGFS_F_UAC1=y USB_CONFIGFS_F_UAC2=y
USB_CONFIGFS_F_MIDI=y USB_CONFIGFS_F_HID=y HIDRAW=y SPI_SPIDEV=m USB_ACM=m USB_SERIAL=m
USB_SERIAL_CH341=m USB_SERIAL_CP210X=m USB_SERIAL_FTDI_SIO=m USB_SERIAL_PL2303=m
USBIP_CORE=m USBIP_VHCI_HCD=m USBIP_HOST=m USBIP_VUDC=m SND_USB_AUDIO=m
SND_SOC_ROCKCHIP_I2S=m SND_SOC_PCM5102A=m SND_SOC_ICS43432=m W1=m W1_MASTER_GPIO=m
W1_SLAVE_THERM=m SENSORS_LM75=m SENSORS_INA2XX=m SENSORS_SHT3x=m SENSORS_SHT4x=m
TI_ADS1015=m BMP280=m BME680=m DHT11=m BH1750=m INV_MPU6050_I2C=m""".split()
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8', 'HOME': '/nonexistent',
       'SYSTEMD_COLORS': '0', 'SYSTEMD_PAGER': 'cat'}
EXPANSION_REQUIRED = Path('/usr/lib/rockpis/expansion.required')
EXPANSION_MODULES = Path('/usr/lib/rockpis/expansion.modules')
FIRMWARE_ROOTS = (Path('/lib/firmware'), Path('/usr/lib/firmware'))
GW2_TOOLS = ('mkfs.exfat', 'fsck.exfat', 'wg')
GW2_FEATURE_MODULES = ('exfat', 'ntfs3', 'wireguard', 'uvcvideo')
# Software that must be in the image for the drivers and tools promised by GW2.
# Hardware that merely uses one of these files is optional and is never rated PASS.
GW2_FIRMWARE = (
    'rtlwifi/rtl8723aufw_A.bin',
    'rtlwifi/rtl8723aufw_B.bin',
    'rtlwifi/rtl8723aufw_B_NoBT.bin',
    'rtlwifi/rtl8188eufw.bin',
    'rtlwifi/rtl8192cufw_A.bin',
    'rtlwifi/rtl8192cufw_B.bin',
    'rtlwifi/rtl8192cufw_TMSC.bin',
    'rtlwifi/rtl8192eu_nic.bin',
    'rtlwifi/rtl8723bu_nic.bin',
    'rtlwifi/rtl8188fufw.bin',
    'rtlwifi/rtl8710bufw_SMIC.bin',
    'rtlwifi/rtl8710bufw_UMC.bin',
    'rtlwifi/rtl8192fufw.bin',
    'rtlwifi/rtl8192cufw.bin',
    'rtw88/rtw8723d_fw.bin',
    'rt2870.bin',
    'mt7601u.bin',
    'ath9k_htc/htc_7010-1.4.0.fw',
    'ath9k_htc/htc_9271-1.4.0.fw',
    'rtl_bt/rtl8723ds_fw.bin',
    'rtl_bt/rtl8723ds_config.bin',
)
EVENTS = Counter()


class CheckError(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise CheckError(reason)


def result(state, label, detail=''):
    EVENTS[state] += 1
    print(f'[{state}] {label}' + ('  ' + str(detail) if detail else ''), flush=True)


def check(label, func, *args, severity='FAIL'):
    try:
        return func(*args)
    except CheckError as exc:
        result(severity, label, str(exc))
    except subprocess.TimeoutExpired as exc:
        tool = exc.cmd[0] if isinstance(exc.cmd, (list, tuple)) else '命令'
        result(severity, label, f'{tool} 查询超时')
    except subprocess.CalledProcessError as exc:
        result(severity, label, f'{exc.cmd[0]} 返回 {exc.returncode}')
    except (OSError, ValueError, IndexError, KeyError, struct.error, EOFError) as exc:
        # Command output and kernel logs may contain addresses or credentials.
        result(severity, label, f'无法取得完整证据（{type(exc).__name__}）')
    return None


def run(*args, timeout=6, data=None):
    return subprocess.run(args, input=data if data is not None else b'', stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=ENV, timeout=timeout, check=True).stdout


def command(*args):
    return run(*args).decode('utf-8', 'replace').strip()


def read(path):
    return Path(path).read_text(errors='replace').rstrip('\0\n ')


def settings(path):
    return dict(line.split('=', 1) for line in read(path).splitlines()
                if '=' in line and not line.startswith('#'))


def identity():
    require(sys.platform == 'linux' and os.uname().machine == 'aarch64', '需要在目标 ARM64 Linux 板上运行')
    require(os.geteuid() == 0, '请使用 sudo，不要在电脑上直接运行板端程序')
    osinfo = settings('/etc/os-release')
    require(osinfo.get('ID') == 'ubuntu' and osinfo.get('VERSION_ID', '').strip('"') == '26.04'
            and osinfo.get('VERSION_CODENAME') == 'resolute', '不是目标 Ubuntu 26.04，已停止')
    require(read('/proc/device-tree/model') == MODEL and
            read('/proc/device-tree/compatible').split('\0')[:2] == ['radxa,rockpis', 'rockchip,rk3308'],
            '设备树和 V1.3 工程不匹配，已停止')
    require(KERNEL in RELEASES,
            f'当前内核 {KERNEL} 不在检查基准（{", ".join(RELEASES)}）中，已停止')
    result('PASS', '系统与运行中设备树', 'Ubuntu 26.04 arm64 · RK3308 · ' + KERNEL)
    return True


def cpu():
    online = set()
    for group in read('/sys/devices/system/cpu/online').split(','):
        bounds = group.split('-')
        online.update(range(int(bounds[0]), int(bounds[-1])+1))
    require(online == {0, 1, 2, 3}, f'在线 {len(online)}/4 核，请检查 SMP 和 PSCI')
    result('PASS', 'CPU', '4/4 核在线')
    models = re.findall(r'^model name[ \t]*:[ \t]*(.*)$', read('/proc/cpuinfo'), re.M)
    if models == ['RK3308 Cortex-A35'] * 4:
        result('PASS', 'CPU 型号', models[0] + ' · /proc/cpuinfo')
    else:
        result('INFO', '未读到四核 RK3308 Cortex-A35 名称，旧版内核可能省略此字段')
    policy = Path('/sys/devices/system/cpu/cpufreq/policy0')
    if (policy/'scaling_cur_freq').exists():
        result('INFO', 'CPU 频率', f"{int(read(policy/'scaling_cur_freq'))/1000:g} MHz")
    else:
        result('WARN', '未发现 CPU 调频策略')


def arm_pmu(devices=Path('/sys/bus/event_source/devices')):
    # The PMU belongs to a platform device on RK3308. The perf bus exposes
    # it by name regardless of where the parent sits under /sys/devices.
    pmu = devices/'armv8_cortex_a35'
    if not (pmu/'type').is_file() or not read(pmu/'type').isdigit():
        result('WARN', 'ARM PMU', '未找到 Cortex-A35 PMU 的有效事件源，请检查内核启动日志')
        return
    result('PASS', 'ARM PMU', str(pmu.resolve(strict=True)))


def memory():
    values = dict(re.findall(r'^(\w+):\s+(\d+)', read('/proc/meminfo'), re.M))
    total, avail = (int(values[x])/1024 for x in ['MemTotal', 'MemAvailable'])
    result('INFO', 'Linux 内存', f'总量 {total:.1f} MiB，可用 {avail:.1f} MiB，物理容量以 DDR 日志为准')
    result('INFO', '运行时间与 1 分钟负载',
           f"{float(read('/proc/uptime').split()[0])/3600:.2f} h，{float(read('/proc/loadavg').split()[0]):.2f}")
    devices = {row[0]: (int(row[2]), int(row[4])) for row in
               (line.split() for line in read('/proc/swaps').splitlines()[1:])}
    swaps = {k: v[0] for k, v in devices.items()}
    # Compare with the policy applied at boot, never with a pending edit.
    record = Path('/run/rockpis-memory.json')
    expected = None
    managed = {'/dev/zram0'}
    if record.exists():
        policy = json.loads(read(record))
        expected, disk = policy['zram_mib'], policy['disk_mib']
        require(type(expected) is int and ((expected == 0 and '/dev/zram0' not in swaps) or
                (64 <= expected <= total and devices.get('/dev/zram0', (0, 0))[1] == 100)),
                '运行中的 zram 容量记录或优先级有误')
        if 'limit_mib' in policy:
            require(int(read('/sys/block/zram0/mm_stat').split()[3]) == policy['limit_mib'] * MIB,
                    'ZRAM 内存池上限与开机记录不符')
        if 'zswap_pct' in policy:
            require(not expected and disk and read('/sys/module/zswap/parameters/enabled') in ('Y', '1')
                    and int(read('/sys/module/zswap/parameters/max_pool_percent')) == policy['zswap_pct'],
                    'ZSWAP 状态或缓存上限与开机记录不符')
            result('PASS', 'ZSWAP', f"内存池上限 {policy['zswap_pct']}%")
        if disk:
            path = '/var/lib/rockpis-memory/swapfile'
            if SWAP_MIB.is_file():
                path = str(Path('/dev/disk/by-partuuid', SWAP_ID).resolve(strict=True))
                require(disk == int(read(SWAP_MIB)), '磁盘交换分区与构建选项不符')
            require(type(disk) is int and 64 <= disk <= 1024 and
                    devices.get(path) == (disk * 1024 - os.sysconf('SC_PAGE_SIZE') // 1024, 10),
                    '磁盘交换大小或优先级有误')
            managed.add(path)
            result('PASS', '磁盘交换', f'{path} {disk} MiB，优先级 10')
    elif SWAP_MIB.is_file():
        raise CheckError('未找到开机策略，请查看 rockpis-zram 和 rockpis-grow 日志')
    if expected != 0:
        require('/dev/zram0' in swaps, 'zram0 未启用')
        result('PASS', 'zram0', f"{swaps['/dev/zram0']/1024:g} MiB 交换容量")
    if swaps.keys() - managed:
        result('WARN', '存在额外的磁盘交换设备或文件')
    return int(values['MemTotal']), swaps.get('/dev/zram0', 0), expected


def capacities(mem_kib, swap_kib, expected=None, compact=False):
    if expected is None:
        expected = 256 if mem_kib >= 393216 else 128
    require(swap_kib == expected*1024, f'zram0 交换容量应为 {expected} MiB，实测 {swap_kib} KiB')
    if expected:
        require(int(read('/sys/block/zram0/disksize')) == expected*MIB+os.sysconf('SC_PAGE_SIZE'),
                'zram0 总容量与交换区头页不符')
    if compact:
        for path in ('/tmp', '/boot'):
            require(command('findmnt', '-nro', 'TARGET', '-T', path) == '/', path+' 应在根文件系统内')
        require(stat.S_IMODE(os.stat('/tmp').st_mode) == 0o1777, '/tmp 权限异常')
        result('PASS', '统一根分区', '/boot 和 /tmp 均在 ext4 根分区')
        return
    require(command('findmnt', '-nro', 'FSTYPE', '-M', '/tmp') == 'tmpfs', '/tmp 未挂载 tmpfs')
    for mount, mib in (('/tmp', 128), ('/boot', 64)):
        fs = os.statvfs(mount)
        size = fs.f_blocks*fs.f_frsize
        require(size == mib*MIB, f'{mount} 应为 {mib} MiB，实测 {size/MIB:.3f} MiB')
        result('PASS', mount+' 容量', f'{mib} MiB，剩余 {fs.f_bavail*fs.f_frsize/MIB:.2f} MiB')


def thermal():
    temps = [int(read(p/'temp'))/1000 for p in Path('/sys/class/thermal').glob('thermal_zone*')
             if (p/'temp').exists()]
    require(temps and all(-40 < t < 150 for t in temps), '温度传感器无数据或读数异常')
    result('PASS', '热区读数', '，'.join(f'{t:.1f} °C' for t in temps))


def gpt(read_at, sectors, root_start=LEGACY_ROOT_START):
    compact = root_start == COMPACT_START
    require(root_start in (LEGACY_ROOT_START, ROOT_START, COMPACT_START) and sectors > root_start+33, '卡容量或根分区起点不符合布局')
    copies = []
    for now, other, table in ((1, sectors-1, 2), (sectors-1, 1, sectors-33)):
        raw = read_at(now*512, 512)
        sig, rev, size, crc, _, current, backup, first, last, guid, pos, count, width, check_crc = \
            struct.unpack_from('<8s4I4Q16sQIII', raw)
        require((sig, rev, size, current, backup, pos, count, width) ==
                (b'EFI PART', 65536, 92, now, other, table, 128, 128),
                'GPT 主表或末尾备份表位置异常，请查 sudo journalctl -b -u rockpis-grow')
        require(zlib.crc32(raw[:16]+bytes(4)+raw[20:92]) == crc, 'GPT 表头 CRC 异常')
        require(str(uuid.UUID(bytes_le=guid)) == (COMPACT_DISK if compact else DISK_ID) and 34 <= first <= 64 and last == sectors-34,
                '磁盘标识或 GPT 可用边界不匹配')
        entries = read_at(pos*512, 16384)
        require(zlib.crc32(entries) == check_crc, 'GPT 分区表 CRC 异常')
        copies.append((first, last, entries))
    require(copies[0] == copies[1] and not any(entries[256:]), 'GPT 副本不一致或有额外分区')
    if compact:
        mib = int(read(SWAP_MIB))
        require(mib in (64, 128, 256, 512, 1024), '未知 swap 分区大小')
        limit = (sectors-33)//2048*2048
        start = limit-mib*2048
        for i, part_id, kind, bounds in (
            (0, COMPACT_ID, '0fc63daf-8483-4772-8e79-3d69d8477de4', (COMPACT_START, start-1, 4)),
            (128, SWAP_ID, '0657fd6d-a4ab-43c4-84e5-0933c84b4f4f', (start, limit-1, 0))):
            require(start > COMPACT_START and str(uuid.UUID(bytes_le=entries[i:i+16])) == kind
                    and str(uuid.UUID(bytes_le=entries[i+16:i+32])) == part_id
                    and struct.unpack_from('<QQQ', entries, i+32) == bounds, '根分区或 swap 身份、边界不符')
        return start-COMPACT_START
    for i, start, part_id in [(0, 32768, BOOT_ID), (128, root_start, ROOT_ID)]:
        begin, end = struct.unpack_from('<QQ', entries, i+32)
        require(begin == start and str(uuid.UUID(bytes_le=entries[i+16:i+32])) == part_id,
                '分区起点或 PARTUUID 不匹配')
        require(end == root_start-1 if not i else last-2048 <= end <= last, '分区未扩展到卡尾或边界不符')
    return end-root_start+1


def disk_name(path, compact=False):
    match = re.search(r'/ff480000\.mmc/.*/block/(mmcblk[0-9]+)/\1p'+('1' if compact else '2')+'$', str(path))
    require(match, '根分区与 TF 控制器或分区编号不符')
    return match.group(1)


def tf(report=True):
    dev = os.stat('/').st_dev
    node = Path(f'/sys/dev/block/{os.major(dev)}:{os.minor(dev)}').resolve(strict=True)
    start = int(read(node/'start'))
    compact = start == COMPACT_START
    disk = disk_name(node, compact)
    require(read(node/'partition') == ('1' if compact else '2') and start in (LEGACY_ROOT_START, ROOT_START, COMPACT_START) and
            (Path('/sys/class/block')/disk).resolve(strict=True) == node.parent,
            'TF 根设备标识不符')
    require(command('findmnt', '-nro', 'FSTYPE', '-M', '/') == 'ext4', '根卷不是 ext4')
    if compact:
        require(command('findmnt', '-nro', 'TARGET', '-T', '/boot') == '/', '/boot 应在根分区')
        pairs = [(COMPACT_ID, 'p1'), (SWAP_ID, 'p2')]
    else:
        require(command('findmnt', '-nro', 'FSTYPE', '-M', '/boot') == 'vfat' and
                command('findmnt', '-nro', 'SOURCE', '-M', '/boot') == '/dev/'+disk+'p1',
                '需要同一张 TF 上的 FAT 启动分区')
        pairs = [(ROOT_ID, 'p2'), (BOOT_ID, 'p1')]
    for guid, suffix in pairs:
        expected = Path('/dev/'+disk+suffix)
        require(Path('/dev/disk/by-partuuid', guid).resolve(strict=True) == expected,
                '运行分区 PARTUUID 不匹配')
    require(Path('/dev/disk/by-uuid', COMPACT_UUID if compact else ROOT_UUID).resolve(strict=True) == Path('/dev/'+node.name),
            '根文件系统 UUID 不匹配')
    require(read(node.parent/'queue/logical_block_size') == '512', '仅接受 512 字节逻辑扇区')
    require(not os.statvfs('/').f_flag & os.ST_RDONLY, '根文件系统为只读')
    if not compact and not os.statvfs('/boot').f_flag & os.ST_RDONLY:
        result('WARN', '启动分区当前可写')
    if report:
        result('PASS', 'TF 启动和文件系统', '/dev/'+disk+'，ext4 根分区可写')
    return node


def root_blocks(node, sectors):
    # The whole disk and the mounted partition have separate block-device
    # mappings. Read live ext4 metadata through the same device as the mount.
    root = os.stat('/').st_dev
    fd = os.open('/dev/'+node.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        require(stat.S_ISBLK(st.st_mode) and st.st_rdev == root and
                f'{os.major(root)}:{os.minor(root)}' == read(node/'dev'),
                '根分区设备号与挂载点不匹配，拒绝读取')
        sb = os.pread(fd, 1024, 1024)
    finally:
        os.close(fd)
    require(len(sb) == 1024, '根分区 ext4 超级块短读')
    expected_uuid = COMPACT_UUID if node.name.endswith('p1') else ROOT_UUID
    require(sb[56:58] == b'\x53\xef' and str(uuid.UUID(bytes=sb[104:120])) == expected_uuid,
            'ext4 超级块不匹配')
    require(struct.unpack_from('<I', sb, 24)[0] == 2, 'ext4 块大小与镜像的 4096 字节不符')
    blocks = struct.unpack_from('<I', sb, 4)[0] | (struct.unpack_from('<I', sb, 336)[0] << 32)
    gap = sectors*512 - blocks*4096
    detail = f'根分区 {sectors} 扇区，ext4 {blocks} 个 4 KiB 块，差额 {gap} 字节'
    require(gap >= 0, 'ext4 超出分区边界，'+detail)
    require(gap < 1048576, 'ext4 尚未扩到分区大小，'+detail+'，请查 sudo journalctl -b -u rockpis-grow')
    return blocks


def layout(node, mem=None):
    disk = node.parent
    root_start = int(read(node/'start'))
    sectors = int(read(disk/'size'))
    # A verified whole-card descriptor is opened for reading only.
    with open('/dev/'+disk.name, 'rb', buffering=0, opener=lambda p, flags: os.open(
            p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)) as f:
        st = os.fstat(f.fileno())
        require(stat.S_ISBLK(st.st_mode) and
                f'{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}' == read(disk/'dev'),
                '设备号不匹配，拒绝读取')

        def part(start, length):
            data = os.pread(f.fileno(), length, start)
            require(len(data) == length, 'TF 短读')
            return data

        size = gpt(part, sectors, root_start)
        require(int(read(node/'size')) == size, '内核分区大小仍未刷新')
        result('PASS', 'GPT 主表、备份表和分区边界', f'TF {sectors/2097152:.2f} GiB')
        for name, off, length, expected in REGIONS:
            require(hashlib.sha256(part(off, length)).hexdigest() == expected, name+' 与原厂基准不一致')
        result('PASS', '原厂引导区', 'idbloader、U-Boot、trust 哈希一致')
    if root_start in (ROOT_START, COMPACT_START) and mem:
        check('文件系统与交换容量', capacities, *mem, root_start == COMPACT_START)
    blocks = root_blocks(node, size)
    require(Path('/var/lib/rockpis/grown').is_file(), '首次扩容标记缺失，请等初始化完成后重试')
    free = os.statvfs('/')
    result('PASS', 'ext4 扩容', f'{node.name}，{blocks} 个 4 KiB 块，共 {blocks/262144:.2f} GiB，'
           f'可用 {free.f_bavail*free.f_frsize/1073741824:.2f} GiB')
    return True


def boot_reference(path):
    if not path.exists():
        return '公开 rc2', BOOT_FILES
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024,
            '启动文件校验清单异常')
    entries = {}
    for line in path.read_text(encoding='ascii').splitlines():
        digest, _, name = line.partition('  ')
        require(name in BOOT_FILES and name not in entries and re.fullmatch('[0-9a-f]{64}', digest),
                '启动文件校验清单含未知项目、重复项或无效摘要')
        entries[name] = digest
    require(entries.keys() == BOOT_FILES.keys(), '启动文件校验清单不完整')
    return '本次镜像', entries


def boot_files():
    label, reference = boot_reference(Path('/usr/lib/rockpis/boot.sha256'))
    changed = []
    for name, expected in reference.items():
        path = Path('/boot')/name
        require(path.is_file(), '缺少启动文件 '+name)
        with path.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
                changed.append(name)
    require(not changed, '与'+label+'清单不同的文件为 '+'、'.join(changed))
    result('PASS', label+'启动文件', '内核、initramfs、boot.scr 和两份基础 DTB 哈希匹配')
    return True


def services():
    names = ['ssh', 'NetworkManager', 'rockpis-provision', 'rockpis-leds', 'rockpis-zram', 'systemd-resolved']
    units = command('systemctl', 'show', '-p', 'Id,ActiveState,UnitFileState,NRestarts',
                    *(n+'.service' for n in names))
    states = {}
    for block in units.split('\n\n'):
        state = dict(x.split('=', 1) for x in block.splitlines() if '=' in x)
        states[state.get('Id')] = state
    for n in names:
        state = states.get(n+'.service', {})
        ok = state.get('ActiveState') == 'active' and state.get('UnitFileState') == 'enabled'
        restarts = int(state.get('NRestarts') or 0)
        severity = 'WARN' if n == 'rockpis-leds' else 'FAIL'
        result(('WARN' if restarts >= 3 else 'PASS') if ok else severity, n,
               f"运行={state.get('ActiveState','?')}，自启={state.get('UnitFileState','?')}，重启={restarts}")
    failed = command('systemctl', '--failed', '--no-legend', '--no-pager', '--plain')
    result('WARN' if failed else 'PASS', 'systemd 失败单元', len(failed.splitlines()) if failed else '0')
    if 'rockpis-grow.service' in failed:
        result('INFO', '自动扩容失败', 'sudo journalctl -b -u rockpis-grow --no-pager')
    elif failed:
        result('INFO', '在板上查看详情', 'systemctl --failed')


def ssh():
    listening = command('ss', '-H', '-ltn')
    require(any(line.split()[3].endswith(':22') for line in listening.splitlines() if len(line.split()) >= 4),
            '未发现 TCP 22 监听')
    require(Path('/var/lib/rockpis/ssh-seeded').is_file() and Path('/etc/machine-id').stat().st_size >= 32,
            '首启标记或 machine-id 缺失')
    result('PASS', 'SSH 与首次初始化', 'TCP 22 正在监听，凭据初始化标记存在')


def ethernet():
    cards = [p for p in Path('/sys/class/net').iterdir()
             if 'ff4e0000.ethernet' in (p/'device').resolve().parts]
    require(len(cards) == 1, '未定位板载 ff4e0000 网卡，检查 MAC、PHY 和设备树')
    card = cards[0]
    require(read(card/'carrier') == '1', '板载网口无链路，检查网线与路由器端口')
    speed = read(card/'speed') if (card/'speed').exists() else '-1'
    result('PASS', '板载以太网链路', f'{int(speed)} Mb/s' if int(speed) > 0 else '已连接')
    info = json.loads(command('ip', '-j', '-4', 'address', 'show', 'dev', card.name))
    ips = [ipaddress.ip_address(a['local']) for dev in info for a in dev['addr_info']
           if a['scope'] == 'global']
    require(any(not ip.is_link_local for ip in ips), '有物理链路，未取得可用 IPv4 地址')
    result('PASS', '板载网口 IPv4', '已分配地址')
    dhcp = command('nmcli', '-g', 'DHCP4.OPTION', 'device', 'show', card.name)
    leased = bool(re.search(r'dhcp_server_identifier|dhcp_lease_time|ip_address', dhcp))
    if not leased and Path('/etc/rockpis-gateway/lan').is_file():
        result('INFO', '板载网口使用静态地址，请运行 rockpis-gateway-check 核实地址和路由')
    else:
        result('PASS' if leased else 'WARN', 'NetworkManager DHCP 租约',
               '可见租约选项' if leased else '未见租约，请检查是否手动配址')
    route = json.loads(command('ip', '-j', '-4', 'route', 'show', 'default'))
    result('PASS' if any(r.get('dev') == card.name for r in route) else 'WARN', '板载网口默认路由')


def wireless():
    wifi = [p for p in Path('/sys/class/net').iterdir() if (p/'phy80211').exists() or (p/'wireless').is_dir()]
    onboard = [p for p in wifi if 'ff4a0000.mmc' in (p/'device').resolve().parts]
    if onboard:
        result('PASS', '板载 SDIO Wi-Fi 接口', '已连接链路' if read(onboard[0]/'operstate') == 'up' else '已识别，未确认连接')
    else:
        result('WARN', '未识别板载 Wi-Fi', '核对 SDIO、rfkill、固件和实际焊接的无线芯片')
    bt = any(Path('/sys/class/bluetooth').glob('hci*'))
    result('INFO' if bt else 'SKIP', '蓝牙控制器',
           '已枚举，仍需确认固件初始化和配对' if bt else '未枚举，需确认硬件')


def packages():
    require('en_us.utf8' in command('locale', '-a').lower().replace('utf-8', 'utf8')
            and Path('/etc/localtime').resolve().as_posix().endswith('/Asia/Shanghai'),
            '检查 en_US.UTF-8 和 Asia/Shanghai')
    result('PASS', '语言与时区', 'en_US.UTF-8、Asia/Shanghai')
    source = read('/etc/apt/sources.list.d/ubuntu.sources')
    pins = read('/etc/apt/preferences.d/rockpis-boot')
    require(all(x in source for x in ['resolute', 'resolute-security', 'universe', 'archive.ubuntu.com'])
            and all(x in pins for x in ['Pin-Priority: -1', 'flash-kernel', 'u-boot-*', 'linux-image-*']),
            'APT 源或引导保护规则已变化')
    result('PASS', 'APT 配置', 'Ubuntu 软件源和引导软件包限制规则存在')


def online():
    url = 'https://archive.ubuntu.com/ubuntu/dists/resolute/InRelease'
    signed = run('curl', '-q', '-fsS', '--proto', '=https', '--max-time', '12',
                 '--max-filesize', '4194304', url, timeout=15)
    require(b'\nCodename: resolute\n' in signed, '未取得 resolute 发行元数据')
    run('gpgv', '--keyring', '/usr/share/keyrings/ubuntu-archive-keyring.gpg', '-', data=signed)
    result('PASS', 'Ubuntu 归档', 'DNS、HTTPS 和 resolute InRelease 签名验证通过，未更新索引')


def leds(node):
    cfg = settings('/etc/default/rockpis-leds')
    mode = command('set-leds', 'mode')
    require(mode in ('io', 'reverse', 'blue', 'green', 'classic', 'heartbeat', 'power', 'off'),
            'LED 预设无法识别')
    active = []
    for name in ['rockpis:blue:user', 'rockpis:green:power']:
        trigger = read(Path('/sys/class/leds')/name/'trigger')
        match = re.search(r'\[([a-z0-9_-]+)\]', trigger)
        require(match, 'LED trigger 不可读')
        active.append(match.group(1))
    result('PASS', '双灯设备', f'模式 {mode}，蓝灯 {active[0]}，绿灯 {active[1]}')
    if mode != 'io' or cfg.get('WRITE_LED') != 'rockpis:blue:user' or cfg.get('READ_LED') != 'rockpis:green:power':
        result('SKIP', '当前未选默认蓝写绿读，保留原设置')
        return False
    require(node is not None, '未确认系统盘')
    output = command('/usr/lib/rockpis-leds/monitor', 'status')
    require(re.search(r'^Disk\s+/dev/'+re.escape(node.parent.name)+r'$', output, re.M),
            'LED 监控目标与根分区父盘不一致')
    result('PASS' if active == ['oneshot', 'oneshot'] else 'WARN', '蓝写绿读监控对象',
           '匹配系统盘' if active == ['oneshot', 'oneshot'] else '核对软件回退或服务状态')
    return True


def expansion_entries():
    require(EXPANSION_REQUIRED.is_file(), '缺少 GW2 扩展配置清单 '+str(EXPANSION_REQUIRED))
    entries = []
    for line in read(EXPANSION_REQUIRED).splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        require(re.fullmatch(r'[A-Za-z0-9_]+=[ym]', line), 'GW2 扩展配置清单格式异常')
        entries.append(line)
    require(entries, 'GW2 扩展配置清单为空')
    return entries


def expansion_modules():
    require(EXPANSION_MODULES.is_file(), '缺少 GW2 扩展模块清单 '+str(EXPANSION_MODULES))
    modules = []
    for line in read(EXPANSION_MODULES).splitlines():
        name = line.strip()
        if not name or name.startswith('#'):
            continue
        require(re.fullmatch(r'[A-Za-z0-9_.+-]+', name), 'GW2 扩展模块清单格式异常')
        modules.append(name)
    require(modules, 'GW2 扩展模块清单为空')
    require(len(modules) == len(set(modules)), 'GW2 扩展模块清单有重复项')
    return modules


def config_requirements(release):
    require(release in RELEASES, f'未知内核版本 {release}')
    required = ['CONFIG_'+name for name in REQUIRED]
    if release == GW2:
        required.extend('CONFIG_'+entry for entry in expansion_entries())
    return required


def kernel_flags():
    with gzip.open('/proc/config.gz', 'rt') as f:
        return set(f.read().splitlines())


def tool_path(name):
    return shutil.which(name, path=ENV['PATH'])


def missing_firmware():
    missing = []
    for name in GW2_FIRMWARE:
        found = False
        for root in FIRMWARE_ROOTS:
            for candidate in (root/name, root/(name+'.zst')):
                try:
                    if candidate.is_file() and candidate.stat().st_size > 0:
                        found = True
                        break
                except OSError:
                    pass
            if found:
                break
        if not found:
            missing.append(name)
    return missing


def drivers():
    flags = kernel_flags()
    required = config_requirements(KERNEL)
    missing = [k for k in required if k not in flags]
    require(not missing, '缺失或配置不同 '+' '.join(missing[:8]))
    result('PASS', '运行中内核', f'{len(required)} 项必需配置与工程一致')
    if 'CONFIG_ARM_PMUV3=y' in required:
        check('ARM PMU', arm_pmu, severity='WARN')
    mods = ['spidev', 'spi-rockchip', 'i2c-dev', 'usb_f_hid', 'usbip-host', 'vhci-hcd', 'w1_therm',
            'snd-soc-rockchip-i2s-tdm', 'bmp280-i2c', 'rtw88_8723ds']
    if KERNEL == GW2:
        mods.extend(expansion_modules())
    mods = list(dict.fromkeys(mods))
    bad = []
    for name in mods:
        try:
            if command('modinfo', '-F', 'vermagic', name).split()[:1] == [KERNEL]:
                continue
        except subprocess.CalledProcessError:
            pass
        bad.append(name)
    require(not bad, f'模块版本异常 {len(bad)}/{len(mods)} '+' '.join(bad[:8]))
    result('PASS', '驱动抽查', f'{len(mods)} 个模块版本匹配，检查过程未主动加载模块')


def gw2_features():
    missing_tools = [name for name in GW2_TOOLS if not tool_path(name)]
    missing_files = missing_firmware()
    bad_modules = []
    for name in GW2_FEATURE_MODULES:
        try:
            if command('modinfo', '-F', 'vermagic', name).split()[:1] == [KERNEL]:
                continue
        except subprocess.CalledProcessError:
            pass
        bad_modules.append(name)
    problems = []
    if missing_tools:
        problems.append('缺少工具 '+' '.join(missing_tools))
    if missing_files:
        problems.append('缺少固件 '+' '.join(missing_files[:8]))
    if bad_modules:
        problems.append('关键模块或版本异常 '+' '.join(bad_modules))
    require(not problems, '；'.join(problems))
    result('PASS', 'GW2 工具', 'mkfs.exfat、fsck.exfat、wg 可用')
    result('PASS', 'GW2 固件', f'{len(GW2_FIRMWARE)} 项存在（允许 .zst 压缩）')
    result('PASS', 'GW2 关键模块', 'exfat、ntfs3、wireguard、uvcvideo 版本与运行内核一致')
    videos = sorted(p.name for p in Path('/dev').glob('video*'))
    if videos:
        result('MANUAL', 'UVC 摄像头', '已发现视频节点，仍需插入摄像头并实际采集验证')
    else:
        result('SKIP', 'UVC 摄像头', '未发现视频节点，未验证摄像头输入')
    result('MANUAL', 'GW2 外接设备', 'USB 网卡、CAN、RTC、显示与无线硬件的插拔和功能需实测')


def headers():
    folder = Path('/usr/share/rockpis-hardware/overlays')
    choices = {p.stem for p in folder.glob('*.dtbo')}
    require(len(choices) == 39 and Path('/usr/sbin/set-hardware').is_file(), '检查 set-hardware 和 39 项配置')
    live = Path('/proc/device-tree/chosen/rockpis,profiles')
    selected = set(read(live).split(',')) if live.exists() else set()
    require(selected <= choices, '发现未知设备树配置')
    result('PASS', '外设配置', '39 项可用，生效 '+(', '.join(sorted(selected)) or '板级默认'))
    for label, pattern in [('GPIO', 'gpiochip*'), ('UART0', 'ttyS0'), ('I²C1', 'i2c-1')]:
        if label == 'I²C1' and 'gpio35' in selected:
            result('SKIP', 'I²C1 已手动释放为 GPIO')
        else:
            result('PASS' if any(Path('/dev').glob(pattern)) else 'WARN', label+' 设备节点')
    for item in sorted(selected):
        dev = {'spi1': 'spidev1.0', 'spi2': 'spidev2.0', 'uart1': 'ttyS1', 'uart2': 'ttyS2',
               'uart3': 'ttyS3', 'i2c0': 'i2c-0', 'i2c3': 'i2c-3'}.get(item)
        if dev:
            result('PASS' if Path('/dev', dev).exists() else 'WARN', item+' 设备节点', '/dev/'+dev)
        if re.fullmatch(r'[a-z0-9]+-[0-9a-f]{2}', item):
            bus = Path('/sys/bus/i2c/devices/1-00'+item[-2:])
            result('PASS' if (bus/'driver').exists() else 'WARN', item+' I²C 驱动绑定')
    udc = Path('/sys/class/udc/ff400000.usb')
    result('PASS' if udc.exists() else 'WARN', 'USB Gadget 控制器枚举')
    enabled = Path('/etc/rockpis-gadget').exists()
    result('INFO', 'USB Gadget 配置', '有自选模式' if enabled else '默认关闭')
    open_port = any(line.split()[3].endswith(':3240') for line in command('ss', '-H', '-ltn').splitlines()
                    if len(line.split()) >= 4)
    result('WARN' if open_port else 'PASS', 'USB/IP', 'TCP 3240 正在监听，请核实用途' if open_port else '未监听 TCP 3240')


def logs():
    text = command('dmesg', '--color=never', '--level=emerg,alert,crit,err,warn')
    patterns = [
        ('FAIL', '内核严重错误', r'kernel panic|oops:|internal error:|BUG: unable to|soft lockup'),
        ('FAIL', '根卷或 MMC 错误', r'ext4-fs (error|warning)|buffer i/o error|i/o error, dev mmcblk|mmcblk\d+.*(?:timeout|error)'),
        ('WARN', 'MMC 或 SDIO 异常', r'mmc\d+:.*(?:timeout|timed out|error -\d+)'),
        ('WARN', 'RTL8723DS 蓝牙固件或配置加载失败',
         r'rtl_bt/rtl8723ds_(?:fw|config).*(?:fail|not found)'),
        ('WARN', '其他固件加载异常', r'^(?!.*rtl_bt/rtl8723ds_(?:fw|config)).*firmware.*(?:fail|not found)'),
        ('WARN', 'Wi-Fi 硬件 MAC 无效，驱动使用随机地址，请核对同一连接重启后的地址',
         r'rtw88.*efuse MAC invalid, using random'),
        ('WARN', '内存不足', r'out of memory|oom-kill|killed process'),
        ('WARN', '温度告警', r'critical temperature|thermal.*throttl'),
    ]
    hits = 0
    for state, title, pattern in patterns:
        count = sum(bool(re.search(pattern, line, re.I)) for line in text.splitlines())
        if count:
            result(state, title, f'{count} 条，详见板上 sudo journalctl -k -b')
            hits += count
    if not hits:
        result('PASS', '本次内核缓冲区', '未匹配预设严重错误和硬件异常特征')


def counters(disk):
    fields = read(disk/'stat').split()
    return int(fields[2]), int(fields[6])


def exercise(fd, disk, default_leds):
    size = 65536
    expected = []
    with mmap.mmap(-1, size) as buf:
        def write(index):
            buf[:] = os.urandom(size)
            expected.append(hashlib.sha256(buf).digest())
            require(os.pwrite(fd, buf, index*size) == size, '临时文件短写')
            os.fdatasync(fd)

        def verify(index):
            buf[:] = bytes(size)
            require(os.preadv(fd, [buf], index*size) == size and hashlib.sha256(buf).digest() == expected[index],
                    '回读校验失败，请立即检查测试卡和供电')

        for step, title in enumerate(('写入', '读取', '交替读写')):
            hint = ('观察蓝灯', '观察绿灯', '观察两灯独立响应')[step] if default_leds else '保留自选灯效'
            result('INFO', title+'阶段', hint)
            before = counters(disk)
            for n in range(8):
                if step != 1:
                    write(n+8 if step == 2 else n)
                if step != 0:
                    verify(n+8 if step == 2 else n)
                time.sleep(.36)
            after = counters(disk)
            r, w = (a-b for a, b in zip(after, before))
            observed = (step == 0 or r >= 1024) and (step == 1 or w >= 1024)
            result('PASS' if observed else 'WARN', title+'阶段磁盘计数', f'读 +{r}，写 +{w} 扇区')
            time.sleep(.85)
    result('PASS', '直接 I/O', '共 1 MiB 临时数据逐块回读一致，未清空全局缓存')


def io_test(node, default_leds):
    require(tf(report=False) == node, '运行盘发生变化，取消测试')
    dest = os.open('/var/tmp', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        root = os.stat('/').st_dev
        space = os.fstatvfs(dest)
        require(os.fstat(dest).st_dev == root and space.f_bavail*space.f_frsize >= 64*1024**2,
                '/var/tmp 不在已验证的根分区或剩余空间不足 64 MiB')
        if not hasattr(os, 'O_TMPFILE') or not hasattr(os, 'O_DIRECT'):
            result('SKIP', '缺少匿名临时文件或直接 I/O 支持')
            return
        fd = os.open('.', os.O_TMPFILE | os.O_RDWR | os.O_DIRECT | os.O_CLOEXEC, 0o600, dir_fd=dest)
        try:
            record = os.fstat(fd)
            require(stat.S_ISREG(record.st_mode) and record.st_nlink == 0 and record.st_dev == root,
                    '只允许在已确认根分区中的匿名普通文件测试')
            exercise(fd, node.parent, default_leds)
        finally:
            os.close(fd)
    finally:
        os.close(dest)


def main(full):
    EVENTS.clear()
    print('\n=== ROCKPIS CHECK BEGIN ===', flush=True)
    print('ROCK Pi S V1.3 · Ubuntu 26.04 · '+('扩展检查' if full else '只读检查'),
          datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), flush=True)
    identified = check('目标环境', identity)
    if identified:
        check('CPU', cpu)
        mem = check('内存与 zram', memory)
        check('温度', thermal, severity='WARN')
        node = check('TF 身份', tf)
        layout_ok = node and check('引导区与扩容', layout, node, mem)
        boot_ok = node and check('启动文件', boot_files)
        check('系统服务', services)
        check('SSH 首启', ssh)
        check('板载网络', ethernet)
        check('无线', wireless, severity='WARN')
        check('语言、时区和软件源', packages)
        default_leds = check('双灯', leds, node)
        check('内核与模块', drivers)
        check('外设', headers, severity='WARN')
        if KERNEL == GW2:
            check('GW2 驱动功能', gw2_features)
        if full:
            check('官方归档访问或签名检查', online, severity='WARN')
            if layout_ok and boot_ok:
                check('TF 临时文件读写', io_test, node, default_leds)
            else:
                result('SKIP', '未通过目标盘或引导校验，拒绝临时文件写入')
        else:
            result('SKIP', '常规模式不访问外网，不执行写盘测试')
        check('内核异常检查', logs, severity='WARN')
        result('MANUAL', '实物核对', '灯光颜色和空闲状态、Wi-Fi 连接、外接模块和网线重连需观察')
        result('MANUAL', '稳定性', '冷启动 3 次，重启 5 次，运行 24 小时后复测')
    code = 3 if not identified else 1 if EVENTS['FAIL'] else 2 if EVENTS['WARN'] else 0
    counts = '  '.join(f'{s}={EVENTS[s]}' for s in ('PASS', 'FAIL', 'WARN', 'SKIP', 'MANUAL'))
    print('\n'+counts)
    print(('已执行项目未发现异常，跳过项和实物仍需确认', '存在失败项，请先检查 FAIL',
           '存在待确认项，请查看 WARN', '未通过目标身份检查，未执行验收')[code])
    print('=== ROCKPIS CHECK END ===', flush=True)
    return code


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true',
                        help='Check the Ubuntu archive and test a 1 MiB anonymous file on the verified TF root')
    sys.exit(main(parser.parse_args().full))
