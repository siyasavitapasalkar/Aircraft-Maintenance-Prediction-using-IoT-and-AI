/*
 ==============================================================================
  PROJECT: AIRcraft Maintenance Prediction using IoT and AI
  FIRMWARE: ESP32 MPU6050 (Gyro + Accelerometer) & NTC Thermistor
 ==============================================================================
  Hardware Connections:
  -----------------------------------------------------------------------------
  1. MPU-6050 (6-DOF IMU Sensor):
     - VCC  --> ESP32 3.3V (or 5V if module has 3.3V onboard LDO)
     - GND  --> ESP32 GND
     - SDA  --> ESP32 GPIO 21 (Default I2C SDA)
     - SCL  --> ESP32 GPIO 22 (Default I2C SCL)

  2. NTC 103 (10K) Thermistor (Temperature Sensor):
     Supports BOTH wiring configurations (configurable via WIRING_MODE):

     CONFIGURATION 1 (WIRING_MODE = 1): NTC connected to 3.3V (Pull-Up)
       [3.3V] --- [ NTC 103 Thermistor ] ---+--- [ 10K Fixed Resistor ] --- [GND]
                                            |
                                            +---> ESP32 GPIO 34 (Analog In)

     CONFIGURATION 2 (WIRING_MODE = 2): NTC connected to GND (Pull-Down)
       [3.3V] --- [ 10K Fixed Resistor ] ---+--- [ NTC 103 Thermistor ] --- [GND]
                                            |
                                            +---> ESP32 GPIO 34 (Analog In)

     CONFIGURATION 3 (WIRING_MODE = 3): Pre-assembled 3-pin / 4-pin NTC Module (KY-028)
       VCC -> 3.3V, GND -> GND, AO (Analog Out) -> GPIO 34

  3. Fuel Tank Integrity Toggle Switch (GPIO32):
     - Switch middle/common terminal --> ESP32 GND
     - One outer terminal             --> ESP32 GPIO32 (S / Signal row)
     - Other outer terminal           --> Not connected
     - GPIO32 uses INPUT_PULLUP; no external resistor is required.
     - Toggle ON (contact closed)     --> GPIO32 LOW  -> fuel_tank_failure = 0
     - Toggle OFF (contact open)      --> GPIO32 HIGH -> fuel_tank_failure = 1 (ALERT)

  Serial Protocol:
  - Baud Rate: 115200
  - Output: JSON line formatted telemetry with raw ADC diagnostics.
  - Interactive Commands:
    - "CAL"             : Recalibrates MPU6050 zero offsets
    - "MODE_VCC"        : Switches thermistor formula to NTC-to-3.3V
    - "MODE_GND"        : Switches thermistor formula to NTC-to-GND
    - "R_FIXED:value"   : Sets series resistor (e.g. R_FIXED:10000 or R_FIXED:1000)
    - "CAL_TEMP:room_c" : Auto-calibrates effective resistance to current room temp (e.g. CAL_TEMP:26.5)
 ==============================================================================
*/

#include <Wire.h>
#include <math.h>

// ----------------------------------------------------------------------------
// Pin Configurations
// ----------------------------------------------------------------------------
#define I2C_SDA_PIN          21
#define I2C_SCL_PIN          22
#define THERMISTOR_PIN       34   // ADC1 Channel 6
#define FUEL_SWITCH_PIN      32   // GPIO32 supports INPUT_PULLUP

// ----------------------------------------------------------------------------
// Fuel Tank Failure Switch State & Override
// ----------------------------------------------------------------------------
bool fuel_failure_active   = false;
bool fuel_serial_override  = false;
bool fuel_override_state   = false;

// ----------------------------------------------------------------------------
// MPU6050 I2C Register Map & Config
// ----------------------------------------------------------------------------
#define MPU6050_ADDR         0x68
#define MPU6050_SMPLRT_DIV   0x19
#define MPU6050_CONFIG       0x1A
#define MPU6050_GYRO_CONFIG  0x1B
#define MPU6050_ACCEL_CONFIG 0x1C
#define MPU6050_PWR_MGMT_1   0x6B
#define MPU6050_ACCEL_XOUT_H 0x3B

// Sensor Scaling Factors (for default ranges: Accel +/- 2g, Gyro +/- 250 deg/s)
#define ACCEL_SCALE          16384.0f  // 16384 LSB/g
#define GYRO_SCALE           131.0f    // 131 LSB/(deg/s)

// ----------------------------------------------------------------------------
// NTC 103 Thermistor Parameters
// ----------------------------------------------------------------------------
// Wiring Mode:
//   1 = NTC connected between 3.3V and GPIO 34 (10k resistor to GND)
//   2 = Fixed resistor to 3.3V, NTC connected between GPIO 34 and GND (Most Common)
int wiring_mode = 2; // Default to Mode 2 (Matches user's active circuit)

#define BASELINE_ROOM_TEMP    28.0f     // Baseline room temperature for auto-calibration (°C)
float series_resistor     = 82000.0f;   // Calibrated series resistor in Ohms (~82K)
float nominal_resistance  = 10000.0f;   // NTC 103 = 10k at 25C
float nominal_temperature = 298.15f;    // 25 C in Kelvin
float b_coefficient       = 3950.0f;    // Beta value (3950 for NTC 103)
float adc_max_val         = 4095.0f;    // 12-bit ADC
float temp_user_offset    = 0.0f;       // Optional manual offset in degrees C

// ----------------------------------------------------------------------------
// Global Calibration Offsets
// ----------------------------------------------------------------------------
float ax_offset = 0.0f;
float ay_offset = 0.0f;
float az_offset = 0.0f;
float gx_offset = 0.0f;
float gy_offset = 0.0f;
float gz_offset = 0.0f;

// Loop Timing
unsigned long lastTransmission = 0;
const unsigned long transmissionInterval = 200; // 200 ms -> 5 Hz update rate

// ----------------------------------------------------------------------------
// Function Prototypes
// ----------------------------------------------------------------------------
bool initMPU6050();
void calibrateSensors(int samples);
void autoCalibrateThermistor(float roomTempC);
void readMPU6050(float &ax, float &ay, float &az, float &gx, float &gy, float &gz);
float readThermistorTemp(float &outAdc, float &outMv, float &outResistance);
bool isFuelSwitchActive();
void handleSerialCommands(String cmd);

// ============================================================================
// Setup
// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  // Toggle switch: common/middle terminal to GND, one outer terminal to GPIO32.
  // GPIO32 is held HIGH when the switch contact is open (OFF) and LOW when closed (ON).
  pinMode(FUEL_SWITCH_PIN, INPUT_PULLUP);

  // Configure ADC attenuation (up to ~3.3V full range)
  analogReadResolution(12);
  #if defined(ADC_11db)
    analogSetAttenuation(ADC_11db);
  #elif defined(ADC_ATTEN_DB_12)
    analogSetAttenuation(ADC_ATTEN_DB_12);
  #endif

  Serial.println("\n=======================================================");
  Serial.println("  AIRcraft Maintenance IoT Telemetry Unit (ESP32)     ");
  Serial.println("  NTC 103 Thermistor + MPU6050 IMU + Fuel Switch      ");
  Serial.println("=======================================================");

  // Auto-calibrate thermistor to baseline room temperature (28.0 C)
  autoCalibrateThermistor(BASELINE_ROOM_TEMP);

  // Initialize I2C
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(400000); // 400kHz fast mode

  if (!initMPU6050()) {
    Serial.println("{\"error\": \"MPU6050 not detected at 0x68. Check wiring.\"}");
  } else {
    Serial.println("{\"status\": \"MPU6050 detected. Calibrating...\"}");
    calibrateSensors(100);
    Serial.println("{\"status\": \"Sensors calibrated and ready.\"}");
  }
}

// ============================================================================
// Main Loop
// ============================================================================
void loop() {
  unsigned long now = millis();

  // Read toggle switch on GPIO32
  fuel_failure_active = isFuelSwitchActive();

  // Check for incoming serial commands
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.length() > 0) {
      handleSerialCommands(cmd);
    }
  }

  // Periodic Telemetry Transmission
  if (now - lastTransmission >= transmissionInterval) {
    lastTransmission = now;

    float ax = 0.0f, ay = 0.0f, az = 0.0f;
    float gx = 0.0f, gy = 0.0f, gz = 0.0f;

    readMPU6050(ax, ay, az, gx, gy, gz);

    float rawAdc = 0.0f;
    float millivolts = 0.0f;
    float ntcResistance = 0.0f;
    float temperature = readThermistorTemp(rawAdc, millivolts, ntcResistance);

    // Compute vibration magnitude vector: |a| = sqrt(ax^2 + ay^2 + az^2)
    float total_accel = sqrt(ax * ax + ay * ay + az * az);
    // Dynamic vibration component (deviation from static 1G gravity)
    float dynamic_vib = fabs(total_accel - 1.0f);

    // Send formatted JSON packet over Serial (with raw ADC diagnostics and Fuel Tank status)
    Serial.print("{\"ax\":");
    Serial.print(ax, 3);
    Serial.print(",\"ay\":");
    Serial.print(ay, 3);
    Serial.print(",\"az\":");
    Serial.print(az, 3);
    Serial.print(",\"gx\":");
    Serial.print(gx, 2);
    Serial.print(",\"gy\":");
    Serial.print(gy, 2);
    Serial.print(",\"gz\":");
    Serial.print(gz, 2);
    Serial.print(",\"vib\":");
    Serial.print(dynamic_vib, 3);
    Serial.print(",\"tot_g\":");
    Serial.print(total_accel, 3);
    Serial.print(",\"temp\":");
    Serial.print(temperature, 1);
    Serial.print(",\"raw_adc\":");
    Serial.print((int)rawAdc);
    Serial.print(",\"v_mv\":");
    Serial.print((int)millivolts);
    Serial.print(",\"r_ntc\":");
    Serial.print((long)ntcResistance);
    Serial.print(",\"mode\":");
    Serial.print(wiring_mode);
    Serial.print(",\"fuel_tank_failure\":");
    Serial.print(fuel_failure_active ? 1 : 0);
    Serial.print(",\"fuel_status\":\"");
    Serial.print(fuel_failure_active ? "FAILURE" : "NORMAL");
    Serial.print("\"");
    Serial.println(",\"status\":\"OK\"}");
  }
}

// ============================================================================
// Toggle Switch Debounced Reader (OFF = HIGH on GPIO32)
// ============================================================================
bool isFuelSwitchActive() {
  if (fuel_serial_override) {
    return fuel_override_state;
  }

  // Required dashboard behaviour:
  // Toggle ON  -> contact closes GPIO32 to GND -> LOW  -> no alarm.
  // Toggle OFF -> contact opens; INPUT_PULLUP holds GPIO32 HIGH -> alarm.
  int highCount = 0;
  for (int i = 0; i < 8; i++) {
    if (digitalRead(FUEL_SWITCH_PIN) == HIGH) {
      highCount++;
    }
    delayMicroseconds(150);
  }
  return (highCount >= 6); // OFF/HIGH confirmed in at least 6 of 8 samples
}

// ============================================================================
// Interactive Serial Command Handler
// ============================================================================
void handleSerialCommands(String cmd) {
  cmd.toUpperCase();

  if (cmd == "CAL" || cmd == "CALIBRATE") {
    calibrateSensors(100);
    Serial.println("{\"status\": \"Sensor recalibration complete.\"}");
  } 
  else if (cmd == "PING") {
    Serial.println("{\"status\": \"PONG\", \"device\": \"ESP32-Aircraft-Monitor\"}");
  }
  else if (cmd == "FUEL_ON" || cmd == "FUEL_FAIL") {
    fuel_serial_override = true;
    fuel_override_state = true;
    Serial.println("{\"status\": \"Fuel failure manually forced ON (Testing Mode)\"}");
  }
  else if (cmd == "FUEL_OFF" || cmd == "FUEL_NORMAL") {
    fuel_serial_override = true;
    fuel_override_state = false;
    Serial.println("{\"status\": \"Fuel failure manually forced OFF (Testing Mode)\"}");
  }
  else if (cmd == "FUEL_AUTO" || cmd == "FUEL_RESET") {
    fuel_serial_override = false;
    Serial.println("{\"status\": \"Fuel failure reverted to physical GPIO32 switch reading\"}");
  }
  else if (cmd == "MODE_VCC" || cmd == "MODE_1") {
    wiring_mode = 1;
    Serial.println("{\"status\": \"Thermistor Mode set to 1 (NTC to 3.3V, Resistor to GND)\"}");
  }
  else if (cmd == "MODE_GND" || cmd == "MODE_2") {
    wiring_mode = 2;
    Serial.println("{\"status\": \"Thermistor Mode set to 2 (Resistor to 3.3V, NTC to GND)\"}");
  }
  else if (cmd.startsWith("R_FIXED:")) {
    float r = cmd.substring(8).toFloat();
    if (r > 100.0f && r < 1000000.0f) {
      series_resistor = r;
      Serial.print("{\"status\": \"Series resistor set to ");
      Serial.print(series_resistor, 0);
      Serial.println(" Ohms\"}");
    }
  }
  else if (cmd.startsWith("CAL_TEMP:")) {
    // Auto-calibrate effective series resistor to user-specified room temperature (e.g. 26.0)
    float targetC = cmd.substring(9).toFloat();
    if (targetC > -20.0f && targetC < 100.0f) {
      // Calculate target resistance of NTC at targetC using Steinhart-Hart inverse:
      float targetK = targetC + 273.15f;
      float invT = (1.0f / targetK) - (1.0f / nominal_temperature);
      float targetR = nominal_resistance * exp(b_coefficient * invT);

      // Read current raw ADC
      float rawAdc = 0.0f, mv = 0.0f, r = 0.0f;
      readThermistorTemp(rawAdc, mv, r);

      if (rawAdc > 50 && rawAdc < 4000) {
        if (wiring_mode == 1) {
          // Mode 1: V_node = Vref * (R_series / (R_ntc + R_series))
          // R_series = R_ntc / (4095/ADC - 1)
          float ratio = (adc_max_val / rawAdc) - 1.0f;
          if (ratio > 0.01f) {
            series_resistor = targetR / ratio;
          }
        } else {
          // Mode 2: V_node = Vref * (R_ntc / (R_series + R_ntc))
          // R_series = R_ntc * (4095 - ADC) / ADC
          series_resistor = targetR * (adc_max_val - rawAdc) / rawAdc;
        }

        Serial.print("{\"status\": \"Auto-calibrated for ");
        Serial.print(targetC, 1);
        Serial.print("C. New effective series resistor: ");
        Serial.print(series_resistor, 1);
        Serial.println(" Ohms\"}");
      }
    }
  }
  else if (cmd.startsWith("TEMP_OFFSET:")) {
    temp_user_offset = cmd.substring(12).toFloat();
    Serial.print("{\"status\": \"Temperature offset set to ");
    Serial.print(temp_user_offset, 1);
    Serial.println(" C\"}");
  }
}

// ============================================================================
// MPU6050 Initialization
// ============================================================================
bool initMPU6050() {
  Wire.beginTransmission(MPU6050_ADDR);
  if (Wire.endTransmission() != 0) {
    return false;
  }

  // Wake up MPU6050 (clear sleep bit in PWR_MGMT_1)
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_PWR_MGMT_1);
  Wire.write(0x00);
  Wire.endTransmission(true);
  delay(10);

  // Set sample rate divider (1kHz / (1 + 7) = 125 Hz)
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_SMPLRT_DIV);
  Wire.write(0x07);
  Wire.endTransmission(true);

  // Set Low Pass Filter to ~44Hz bandwidth
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_CONFIG);
  Wire.write(0x03);
  Wire.endTransmission(true);

  // Gyroscope Config: +/- 250 deg/s (0x00)
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_GYRO_CONFIG);
  Wire.write(0x00);
  Wire.endTransmission(true);

  // Accelerometer Config: +/- 2g (0x00)
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_ACCEL_CONFIG);
  Wire.write(0x00);
  Wire.endTransmission(true);

  return true;
}

// ============================================================================
// Sensor Calibration
// ============================================================================
void calibrateSensors(int samples) {
  long raw_ax = 0, raw_ay = 0, raw_az = 0;
  long raw_gx = 0, raw_gy = 0, raw_gz = 0;

  for (int i = 0; i < samples; i++) {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(MPU6050_ACCEL_XOUT_H);
    Wire.endTransmission(false);
    Wire.requestFrom((uint8_t)MPU6050_ADDR, (size_t)14, true);

    if (Wire.available() >= 14) {
      int16_t ax = (Wire.read() << 8) | Wire.read();
      int16_t ay = (Wire.read() << 8) | Wire.read();
      int16_t az = (Wire.read() << 8) | Wire.read();
      Wire.read(); Wire.read(); // Skip internal temp
      int16_t gx = (Wire.read() << 8) | Wire.read();
      int16_t gy = (Wire.read() << 8) | Wire.read();
      int16_t gz = (Wire.read() << 8) | Wire.read();

      raw_ax += ax;
      raw_ay += ay;
      raw_az += az;
      raw_gx += gx;
      raw_gy += gy;
      raw_gz += gz;
    }
    delay(10);
  }

  // Calculate average raw offsets
  ax_offset = ((float)raw_ax / samples) / ACCEL_SCALE;
  ay_offset = ((float)raw_ay / samples) / ACCEL_SCALE;
  // Assume sensor is resting horizontally on aircraft body: Z-axis experiences 1.0g gravity
  az_offset = (((float)raw_az / samples) / ACCEL_SCALE) - 1.0f;

  gx_offset = ((float)raw_gx / samples) / GYRO_SCALE;
  gy_offset = ((float)raw_gy / samples) / GYRO_SCALE;
  gz_offset = ((float)raw_gz / samples) / GYRO_SCALE;
}

// ============================================================================
// Read MPU6050 Raw & Convert to Engineering Units
// ============================================================================
void readMPU6050(float &ax, float &ay, float &az, float &gx, float &gy, float &gz) {
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(MPU6050_ACCEL_XOUT_H);
  Wire.endTransmission(false);
  Wire.requestFrom((uint8_t)MPU6050_ADDR, (size_t)14, true);

  if (Wire.available() >= 14) {
    int16_t raw_ax = (Wire.read() << 8) | Wire.read();
    int16_t raw_ay = (Wire.read() << 8) | Wire.read();
    int16_t raw_az = (Wire.read() << 8) | Wire.read();
    Wire.read(); Wire.read(); // Skip internal temp register
    int16_t raw_gx = (Wire.read() << 8) | Wire.read();
    int16_t raw_gy = (Wire.read() << 8) | Wire.read();
    int16_t raw_gz = (Wire.read() << 8) | Wire.read();

    ax = ((float)raw_ax / ACCEL_SCALE) - ax_offset;
    ay = ((float)raw_ay / ACCEL_SCALE) - ay_offset;
    az = ((float)raw_az / ACCEL_SCALE) - az_offset;

    gx = ((float)raw_gx / GYRO_SCALE) - gx_offset;
    gy = ((float)raw_gy / GYRO_SCALE) - gy_offset;
    gz = ((float)raw_gz / GYRO_SCALE) - gz_offset;
  }
}

// ============================================================================
// Read NTC 103 Thermistor with Configurable Divider & Factory eFuse ADC
// ============================================================================
float readThermistorTemp(float &outAdc, float &outMv, float &outResistance) {
  const int NUM_SAMPLES = 16;
  long adcSum = 0;
  long mvSum = 0;

  for (int i = 0; i < NUM_SAMPLES; i++) {
    adcSum += analogRead(THERMISTOR_PIN);
    #if defined(ESP32)
      mvSum += analogReadMilliVolts(THERMISTOR_PIN);
    #endif
    delayMicroseconds(150);
  }

  outAdc = (float)adcSum / NUM_SAMPLES;
  #if defined(ESP32)
    outMv = (float)mvSum / NUM_SAMPLES;
  #else
    outMv = (outAdc / adc_max_val) * 3300.0f;
  #endif

  // Boundary safety checks
  if (outAdc <= 15.0f || outMv <= 20.0f) {
    outResistance = 999999.0f;
    return -99.9f; // Open circuit
  }
  if (outAdc >= adc_max_val - 25.0f || outMv >= 3250.0f) {
    outResistance = 1.0f;
    return 140.0f; // Saturated near 3.3V
  }

  float resistance = 0.0f;

  if (wiring_mode == 1) {
    // Mode 1: 3.3V -> NTC -> GPIO 34 -> Series Resistor -> GND
    // V_out = Vref * (R_series / (R_ntc + R_series))
    // => R_ntc = R_series * (4095 / ADC - 1)
    resistance = series_resistor * ((adc_max_val / outAdc) - 1.0f);
  } else {
    // Mode 2: 3.3V -> Series Resistor -> GPIO 34 -> NTC -> GND
    // V_out = Vref * (R_ntc / (R_series + R_ntc))
    // => R_ntc = R_series * (ADC / (4095 - ADC))
    resistance = series_resistor * (outAdc / (adc_max_val - outAdc));
  }

  outResistance = resistance;

  // Steinhart-Hart Beta equation:
  // 1/T = 1/T0 + (1/B) * ln(R / R0)
  float steinhart = log(resistance / nominal_resistance);
  steinhart /= b_coefficient;
  steinhart += 1.0f / nominal_temperature;
  steinhart = 1.0f / steinhart;

  float tempC = (steinhart - 273.15f) + temp_user_offset;
  return tempC;
}

// ============================================================================
// Auto-Calibrate Thermistor to Room Temperature
// ============================================================================
void autoCalibrateThermistor(float roomTempC) {
  delay(150);
  long adcSum = 0;
  for (int i = 0; i < 25; i++) {
    adcSum += analogRead(THERMISTOR_PIN);
    delay(10);
  }
  float avgAdc = (float)adcSum / 25.0f;

  if (avgAdc > 50.0f && avgAdc < 4000.0f) {
    float targetK = roomTempC + 273.15f;
    float invT = (1.0f / targetK) - (1.0f / nominal_temperature);
    float targetR = nominal_resistance * exp(b_coefficient * invT);

    if (wiring_mode == 2) {
      // Mode 2 (NTC to GND): R_series = R_ntc * (4095 - ADC) / ADC
      series_resistor = targetR * (adc_max_val - avgAdc) / avgAdc;
    } else {
      // Mode 1 (NTC to 3.3V): R_series = R_ntc / (4095/ADC - 1)
      float ratio = (adc_max_val / avgAdc) - 1.0f;
      if (ratio > 0.01f) {
        series_resistor = targetR / ratio;
      }
    }

    Serial.print("{\"status\": \"Thermistor auto-calibrated for ");
    Serial.print(roomTempC, 1);
    Serial.print("C baseline. Series R = ");
    Serial.print(series_resistor, 0);
    Serial.println(" Ohms\"}");
  }
}
