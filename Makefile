.PHONY: prepare fetch analyze-stock bootloader kernel leds rootfs image verify all
all prepare fetch analyze-stock bootloader kernel leds rootfs image verify:
	./build.sh $@
