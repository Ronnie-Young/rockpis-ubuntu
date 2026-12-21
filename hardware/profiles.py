"""The only overlays offered by the V1.3 hardware menu. No free-form DTS input."""
from dataclasses import dataclass
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class Profile:
    group: str
    title: str
    resources: tuple
    node: str
    source: str
    status: str = 'okay'


profiles = {}


def add(name, group, title, pins, node, dts, status='okay'):
    assert name not in profiles
    profiles[name] = Profile(group, title, tuple(pins.split()), node, dts, status)


def port(label, group, title, pins, node):
    add(label, group, title, pins, node, '&%s { status = "okay"; };' % label)


# Physical header numbers, not global Linux GPIO numbers.
add('gpio35', 'GPIO', 'Free H1 pins 3/5 for GPIO (disables I2C1)', 'H1.3 H1.5',
    '/i2c@ff050000', '&i2c1 { status = "disabled"; };', 'disabled')
port('i2c0', 'I2C', 'I2C0 SDA/SCL on H1 23/24', 'H1.23 H1.24', '/i2c@ff040000')
port('i2c3', 'I2C', 'I2C3 SDA/SCL on H1 11/13', 'H1.11 H1.13', '/i2c@ff070000')
port('pwm2', 'PWM', 'PWM2 on H1 11', 'H1.11', '/pwm@ff180020')
port('pwm3', 'PWM', 'PWM3 on H1 13', 'H1.13', '/pwm@ff180030')
port('uart1', 'UART', 'UART1 TX/RX on H1 24/23', 'H1.24 H1.23', '/serial@ff0b0000')
port('uart2', 'UART', 'UART2 M0 TX/RX on H1 19/21 (boot debug)', 'H1.19 H1.21', '/serial@ff0c0000')
port('uart3', 'UART', 'UART3 TX/RX on H2 39/40', 'H2.39 H2.40', '/serial@ff0d0000')
for bus, node, pins in [(1, '/spi@ff130000', 'H2.39 H2.40 H2.41 H2.42'),
                         (2, '/spi@ff140000', 'H1.19 H1.21 H1.23 H1.24')]:
    # No impersonation of a real SPI chip. Only this marker may use driver_override.
    add(f'spi{bus}', 'SPI', f'SPI{bus} CS0, spidev on {pins}', pins, node,
        '''&spi%d {
            status = "okay";
            #address-cells = <1>;
            #size-cells = <0>;
            header@0 {
                compatible = "radxa,rockpis-v13-spi-header";
                reg = <0>;
                spi-max-frequency = <1000000>;
            };
        };''' % bus)
for name, compatible, direction, label in [
        ('i2s-out', 'ti,pcm5102a', 'sdo0', 'PCM5102A DAC, H1 12/22/18'),
        ('i2s-in', 'invensense,ics43432', 'sdi0', 'ICS43432 mic, H1 12/22 and H2 28')]:
    data_pin = 'H1.18' if direction == 'sdo0' else 'H2.28'
    add(name, 'I2S / Audio', label, 'H1.12 H1.22 ' + data_pin, '/i2s@ff300000',
        '''&i2s_8ch_0 {
            pinctrl-0 = <&i2s_8ch_0_sclktx &i2s_8ch_0_lrcktx &i2s_8ch_0_%s>;
            status = "okay";
        };
        &{/} {
            external_codec: external-codec {
                compatible = "%s";
                #sound-dai-cells = <0>;
            };
            header-sound {
                compatible = "simple-audio-card";
                simple-audio-card,name = "Header I2S0";
                simple-audio-card,format = "i2s";
                simple-audio-card,mclk-fs = <256>;
                simple-audio-card,cpu { sound-dai = <&i2s_8ch_0>; };
                simple-audio-card,codec { sound-dai = <&external_codec>; };
            };
        };''' % (direction, compatible))
add('codec', 'I2S / Audio', 'Internal RK3308 codec on I2S2', '', '/codec@ff560000',
    '''&i2s_8ch_2 { status = "okay"; };
    &codec { status = "okay"; };
    &{/} {
        onboard-sound {
            compatible = "simple-audio-card";
            simple-audio-card,name = "RK3308 Codec";
            simple-audio-card,format = "i2s";
            simple-audio-card,mclk-fs = <256>;
            simple-audio-card,cpu { sound-dai = <&i2s_8ch_2>; };
            simple-audio-card,codec { sound-dai = <&codec>; };
        };
    };''')
for name, compat, title in [('w1', 'w1-gpio', '1-Wire / DS18B20'), ('dht11', 'dht11', 'DHT11')]:
    add(name, '1-Wire' if name == 'w1' else 'Sensors', title+' on H1 15 (external pull-up)',
        'H1.15', '/'+name, '''&{/} {
            %s { compatible = "%s"; gpios = <&gpio0 17 0>; status = "okay"; };
        };''' % (name, compat))

# Addresses are opt-in. Never probe or write to unknown chips.
for model, compat, addresses in [
        ('bme280', 'bosch,bme280', (0x76, 0x77)), ('bmp280', 'bosch,bmp280', (0x76, 0x77)),
        ('bme680', 'bosch,bme680', (0x76, 0x77)), ('sht3x', 'sensirion,sht3x', (0x44, 0x45)),
        ('sht4x', 'sensirion,sht4x', (0x44, 0x45)), ('bh1750', 'rohm,bh1750', (0x23, 0x5c)),
        ('ina219', 'ti,ina219', (0x40, 0x41)), ('ina226', 'ti,ina226', (0x40, 0x41)),
        ('ads1115', 'ti,ads1115', (0x48, 0x49, 0x4a, 0x4b)),
        ('mpu6050', 'invensense,mpu6050', (0x68, 0x69)), ('lm75', 'national,lm75', (0x48, 0x49))]:
    for addr in addresses:
        name = f'{model}-{addr:02x}'
        add(name, 'Sensors', f'{model.upper()} I2C1 address 0x{addr:02x}', f'i2c1@{addr:02x}',
            f'/i2c@ff050000/sensor@{addr:x}', '''&i2c1 {
                #address-cells = <1>;
                #size-cells = <0>;
                sensor@%x { compatible = "%s"; reg = <0x%x>; status = "okay"; };
            };''' % (addr, compat, addr))


def validate(names):
    names = sorted(set(names))
    used = {}
    for name in names:
        if name not in profiles:
            raise ValueError('Unknown profile '+name)
        for res in profiles[name].resources:
            if res in used:
                raise ValueError(f'{name} and {used[res]} both need {res}')
            if 'gpio35' in names and res.startswith('i2c1@'):
                raise ValueError('Disable gpio35 before using I2C1 sensors')
            used[res] = name
    return names


def get(dtb, node, prop):
    return subprocess.check_output(['fdtget', '-t', 's', dtb, node, prop], text=True).strip()


def compose(base, folder, names, output):
    names = validate(names)
    if not names:
        raise ValueError('No profiles to merge')
    subprocess.run(['fdtoverlay', '-i', base, '-o', output,
                    *(Path(folder)/(n+'.dtbo') for n in names)], check=True)
    subprocess.run(['fdtput', '-t', 's', output, '/chosen', 'rockpis,profiles', ','.join(names)], check=True)
    if get(output, '/chosen', 'rockpis,profiles') != ','.join(names):
        raise ValueError('Invalid merged profile list')
    for n in names:
        profile = profiles[n]
        if get(output, profile.node, 'status') != profile.status:
            raise ValueError('Failed to apply '+n)
    for node in ['/serial@ff0a0000', '/serial@ff0e0000', '/ethernet@ff4e0000',
                 '/mmc@ff480000', '/mmc@ff490000', '/mmc@ff4a0000', '/pwm@ff180000']:
        if get(output, node, 'status') != get(base, node, 'status'):
            raise ValueError('Unexpected change to '+node)
    if get(output, '/', 'compatible') != 'radxa,rockpis rockchip,rk3308' or Path(output).stat().st_size > 262144:
        raise ValueError('Incompatible hardware tree')
