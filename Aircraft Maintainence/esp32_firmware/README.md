# ESP32 Aircraft Telemetry Unit - Firmware Guide

This firmware reads a 6-Axis **MPU6050** (Gyroscope + Accelerometer) and an **NTC 103 Thermistor** (Temperature Sensor) on an ESP32 board and streams calibrated JSON telemetry over USB Serial (UART) at **115200 baud**.

---

## 1. Hardware Pinout & Wiring Connections

### A. MPU-6050 (I2C)
| MPU-6050 Pin | ESP32 Pin | Notes |
|:---|:---|:---|
| **VCC** | **3.3V** (or 5V if module has onboard 3.3V regulator) | Power supply |
| **GND** | **GND** | Common ground |
| **SCL** | **GPIO 22** | I2C Clock |
| **SDA** | **GPIO 21** | I2C Data |
| **AD0** | **GND** | Sets I2C address to `0x68` |

---

### B. NTC 103 (10K) Thermistor (Analog ADC)
The thermistor requires a standard **Voltage Divider Circuit** using one fixed resistor (typically 10KΩ):

#### Configuration 1 (Default: `MODE_1` / `MODE_VCC`):
NTC connected between 3.3V and GPIO 34:
```text
       3.3V Power Rail
             │
             ▼
      [ NTC 103 Thermistor ]
             │
             ├───► ESP32 GPIO 34 (Analog In / ADC1_CH6)
             │
      [ 10K Fixed Resistor ]
             │
             ▼
            GND
```

#### Configuration 2 (`MODE_2` / `MODE_GND`):
Fixed resistor between 3.3V and GPIO 34, NTC between GPIO 34 and GND:
```text
       3.3V Power Rail
             │
             ▼
      [ 10K Fixed Resistor ]
             │
             ├───► ESP32 GPIO 34 (Analog In / ADC1_CH6)
             │
      [ NTC 103 Thermistor ]
             │
             ▼
            GND
```

---

### C. Fuel Tank Failure Limit Switch (Pin 35 to GND)
Monitors aircraft wing/auxiliary fuel tank integrity, cell pressure loss, or fuel leak emergency:
| Switch Terminal | ESP32 Pin | Logic & Electrical Behavior |
|:---|:---|:---|
| **Terminal 1** | **GPIO 35** | Sense Input (Active LOW). Recommended 10kΩ pull-up to 3.3V. |
| **Terminal 2** | **GND** | Pulls Pin 35 to 0V when switch is closed/pressed. |

```text
       3.3V Rail ───── [ 10K Pull-Up ] ────┬──── [ Switch Terminal 1 ]
                                           │
                                           ├────► ESP32 GPIO 35 (Input-Only GPI)
                                           │
       ESP32 GND ─────────────────────────┴──── [ Switch Terminal 2 ]
```

* **Switch OPEN (Normal Flight)**: GPIO 35 reads `HIGH` (3.3V) $\rightarrow$ `fuel_tank_failure = 0`, `fuel_status = "NORMAL"`.
* **Switch CLOSED (Emergency Event)**: GPIO 35 shorts to `GND` (0V) $\rightarrow$ `fuel_tank_failure = 1`, `fuel_status = "FAILURE"`. Onboard LED flashes rapidly and Web Dashboard triggers a critical emergency alert.

> **Why did temperature read -14.2°C?**
> - An output of `-14.2°C` means the ADC is reading **~485** out of 4095 (~0.39V).
> - This happens when:
>   1. The divider is wired as **Configuration 2** (NTC to GND) while the code was set to Configuration 1.
>   2. The fixed resistor is **1KΩ** (Brown-Black-Red) or **100KΩ** (Brown-Black-Yellow) instead of **10KΩ** (Brown-Black-Orange).
>   3. A pre-made NTC sensor module (like KY-028) is used whose analog trimmer is biased to ~0.39V.
> - **Instant Fix**: Use the interactive **"NTC Settings"** tool in the Web Dashboard or send serial command `CAL_TEMP:26.0` (your room temp). The firmware automatically recalculates the effective series resistance formula!

---

## 2. Flashing using Arduino IDE

1. Open **Arduino IDE**.
2. Open `esp32_firmware/esp32_firmware.ino`.
3. Go to **Tools -> Board -> ESP32 Arduino -> ESP32 Dev Module**.
4. Select the COM port under **Tools -> Port**.
5. Upload at **115200** or **921600** baud.
6. Open Serial Monitor at **115200 baud** to see live output.

---

## 3. Serial Communication Protocol

The firmware outputs single-line JSON strings at 5 Hz (every 200ms):

```json
{"ax":0.018,"ay":-0.024,"az":0.998,"gx":0.12,"gy":-0.25,"gz":0.04,"vib":0.015,"tot_g":1.001,"temp":26.5,"raw_adc":2048,"v_mv":1650,"r_ntc":10000,"mode":2,"fuel_tank_failure":0,"fuel_status":"NORMAL","status":"OK"}
```

When the Pin 35 switch is activated (grounded):
```json
{"ax":0.022,"ay":-0.018,"az":1.002,"gx":0.05,"gy":0.02,"gz":-0.01,"vib":0.018,"tot_g":1.002,"temp":28.4,"raw_adc":2048,"v_mv":1650,"r_ntc":10000,"mode":2,"fuel_tank_failure":1,"fuel_status":"FAILURE","status":"OK"}
```

---

## 4. Interactive Serial Commands

The firmware listens on UART for real-time calibration commands:
* `CAL` or `CALIBRATE`: Recalibrates MPU6050 zero offsets (100 samples).
* `MODE_VCC`: Switches thermistor formula to NTC-to-3.3V (Mode 1).
* `MODE_GND`: Switches thermistor formula to NTC-to-GND (Mode 2).
* `R_FIXED:10000`: Sets series resistor value (e.g. `R_FIXED:1000` or `R_FIXED:100000`).
* `CAL_TEMP:26.5`: **Auto-Calibrates** effective series resistance to your room temperature in °C.
* `FUEL_ON` / `FUEL_FAIL`: Manually forces fuel failure mode ON (for bench testing without physical switch).
* `FUEL_OFF` / `FUEL_NORMAL`: Manually forces fuel failure mode OFF.
* `FUEL_AUTO` / `FUEL_RESET`: Returns to reading the physical Pin 35 hardware switch.
* `PING`: Responds with `{"status": "PONG", "device": "ESP32-Aircraft-Monitor"}`.
