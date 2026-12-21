echo ROCK Pi S V1.3 - Ubuntu 26.04 - microSD
setenv kernel_addr_r 0x00800000
setenv fdt_addr_r 0x05000000
setenv ramdisk_addr_r 0x06000000
setenv fdt_high 0xffffffffffffffff
setenv initrd_high 0xffffffffffffffff
setenv fdtfile rockchip/rk3308-rock-pi-s.dtb
if test -e ${devtype} ${devnum}:${distro_bootpart} /sdnand.on; then
    echo Enabling optional onboard 4-bit SD NAND
    setenv fdtfile rockchip/rk3308-rock-pi-s-sdnand.dtb
fi
setenv bootargs "earlycon=uart8250,mmio32,0xff0a0000 console=ttyS0,1500000n8 root=PARTUUID=@ROOT_PART@ rootwait rw rootfstype=ext4 loglevel=6 panic=15"
if load ${devtype} ${devnum}:${distro_bootpart} ${kernel_addr_r} /Image; then
    if load ${devtype} ${devnum}:${distro_bootpart} ${fdt_addr_r} /${fdtfile}; then
        if fdt addr ${fdt_addr_r} && fdt resize 65536; then
            if load ${devtype} ${devnum}:${distro_bootpart} ${ramdisk_addr_r} /initrd.img; then
                setenv initrdsize ${filesize}
                echo Starting ARM64 Linux with ${fdtfile}
                booti ${kernel_addr_r} ${ramdisk_addr_r}:${initrdsize} ${fdt_addr_r}
            fi
        fi
    fi
fi
echo ROCK Pi S boot failed - check FAT and addresses
