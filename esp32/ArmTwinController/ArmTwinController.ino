/*
 * ArmTwin ESP32 controller
 * Hardware: ESP32-S3 + W5500 SPI Ethernet + PCA9685 PWM servo driver
 *
 * W5500 pins (as supplied by the user):
 *   MISO GPIO2, MOSI GPIO1, SCS/CS GPIO7, SCLK GPIO6
 * PCA9685 I2C:
 *   SDA GPIO8, SCL GPIO9
 * PCA9685 channels:
 *   CH0 base, CH1 shoulder, CH2 elbow, CH3 wrist, CH4 gripper
 *
 * Network endpoints share the same TCP command server:
 *   Wi-Fi AP: SSID ArmTwin-ESP32, password ArmTwin123, 192.168.4.1:5000
 *   W5500: static IP 192.168.1.177:5000
 *
 * Install Arduino libraries:
 *   - Adafruit PWM Servo Driver Library
 *   - ArduinoJson 6.x
 * Select an ESP32-S3 board with Arduino-ESP32 core 3.x.
 */

#include <Arduino.h>
#include <math.h>
#include <SPI.h>
#include <Wire.h>
#include <WiFi.h>
#include <ETH.h>
#include <Network.h>
#include <NetworkServer.h>
#include <NetworkClient.h>
#include <Adafruit_PWMServoDriver.h>
#include <ArduinoJson.h>
#include <Preferences.h>

#if defined(CONFIG_IDF_TARGET_ESP32) && !defined(CONFIG_IDF_TARGET_ESP32S3)
#error "This supplied GPIO6-GPIO9 map is intended for ESP32-S3. On classic ESP32 modules GPIO6-GPIO11 are normally used by SPI flash; do not use this pin map."
#endif

// ---------------- Pin assignment ----------------
static constexpr int W5500_MISO = 2;
static constexpr int W5500_MOSI = 1;
static constexpr int W5500_CS   = 7;
static constexpr int W5500_SCLK = 6;
static constexpr int PCA_SDA    = 8;
static constexpr int PCA_SCL    = 9;

// W5500 INT/RST are not connected in the supplied wiring.
// The ESP32 Arduino ETH W5500 driver must support no-IRQ polling for this mode.
static constexpr int W5500_INT = -1;
static constexpr int W5500_RST = -1;

// ---------------- Network configuration ----------------
static constexpr uint16_t TCP_PORT = 5000;
static char WIFI_SSID[33] = "ArmTwin-ESP32";
static char WIFI_PASSWORD[64] = "ArmTwin123";
static IPAddress WIFI_AP_IP(192, 168, 4, 1);
static IPAddress WIFI_AP_GATEWAY(192, 168, 4, 1);
static IPAddress WIFI_AP_SUBNET(255, 255, 255, 0);

static bool ETH_USE_DHCP = false;
static IPAddress ETH_IP(192, 168, 1, 177);
static IPAddress ETH_GATEWAY(192, 168, 1, 1);
static IPAddress ETH_SUBNET(255, 255, 255, 0);
static IPAddress ETH_DNS(192, 168, 1, 1);
static uint32_t networkRebootAt = 0;

// ---------------- PCA9685 / servo calibration ----------------
static constexpr uint8_t PCA9685_ADDRESS = 0x40;
static constexpr float SERVO_FREQUENCY_HZ = 50.0f;
static constexpr float SERVO_MIN_US[5] = {500, 500, 500, 500, 500};
static constexpr float SERVO_MAX_US[5] = {2500, 2500, 2500, 2500, 2500};
static constexpr float JOINT_MIN_DEG[5] = {0, 0, 0, 0, 0};
static constexpr float JOINT_MAX_DEG[5] = {180, 180, 180, 180, 180};
static constexpr float HOME_ANGLE[5] = {90, 90, 90, 90, 45};
static constexpr uint8_t SERVO_CHANNEL[5] = {0, 1, 2, 3, 4};
static constexpr uint32_t SERVO_UPDATE_MS = 20;

Adafruit_PWMServoDriver pwm(PCA9685_ADDRESS);
NetworkServer commandServer(TCP_PORT);
NetworkClient activeClient;

float currentAngles[5] = {90, 90, 90, 90, 45};
float startAngles[5] = {90, 90, 90, 90, 45};
float targetAngles[5] = {90, 90, 90, 90, 45};
bool poseValid = false;
bool pcaReady = false;
bool isMoving = false;
uint32_t moveStartedAt = 0;
uint32_t moveDurationMs = 0;
uint32_t lastServoUpdate = 0;
char rxLine[1536];
size_t rxLength = 0;

static uint8_t subnetPrefixLength(const IPAddress &subnet) {
  const uint32_t mask = (uint32_t)subnet;
  uint8_t prefix = 0;
  for (int bit = 31; bit >= 0; --bit) {
    if ((mask & (1UL << bit)) == 0) break;
    ++prefix;
  }
  return prefix;
}

static bool validIPv4Config(const IPAddress &ip, const IPAddress &gateway, const IPAddress &subnet) {
  const uint32_t mask = (uint32_t)subnet;
  const uint32_t inverseMask = ~mask;
  if (mask == 0 || mask == 0xFFFFFFFFUL || (inverseMask & (inverseMask + 1)) != 0) return false;
  if (ip == IPAddress(0, 0, 0, 0) || ip == IPAddress(255, 255, 255, 255)) return false;
  return (((uint32_t)ip & mask) == ((uint32_t)gateway & mask));
}

static void loadNetworkConfig() {
  Preferences preferences;
  if (!preferences.begin("armtwin-net", true)) return;

  String ssid = preferences.getString("wifi_ssid", WIFI_SSID);
  String password = preferences.getString("wifi_pass", WIFI_PASSWORD);
  ssid.toCharArray(WIFI_SSID, sizeof(WIFI_SSID));
  password.toCharArray(WIFI_PASSWORD, sizeof(WIFI_PASSWORD));

  String value;
  value = preferences.getString("wifi_ip", "192.168.4.1"); WIFI_AP_IP.fromString(value);
  value = preferences.getString("wifi_gw", "192.168.4.1"); WIFI_AP_GATEWAY.fromString(value);
  value = preferences.getString("wifi_mask", "255.255.255.0"); WIFI_AP_SUBNET.fromString(value);

  ETH_USE_DHCP = preferences.getBool("eth_dhcp", false);
  value = preferences.getString("eth_ip", "192.168.1.177"); ETH_IP.fromString(value);
  value = preferences.getString("eth_gw", "192.168.1.1"); ETH_GATEWAY.fromString(value);
  value = preferences.getString("eth_mask", "255.255.255.0"); ETH_SUBNET.fromString(value);
  value = preferences.getString("eth_dns", "192.168.1.1"); ETH_DNS.fromString(value);
  preferences.end();
}

static void sendJson(JsonDocument &doc);

static void sendNetworkConfig() {
  StaticJsonDocument<768> reply;
  reply["ok"] = true;
  reply["type"] = "network_config";
  JsonObject wifi = reply.createNestedObject("wifi");
  wifi["ssid"] = WIFI_SSID;
  wifi["ip"] = WIFI_AP_IP.toString();
  wifi["gateway"] = WIFI_AP_GATEWAY.toString();
  wifi["subnet"] = WIFI_AP_SUBNET.toString();
  JsonObject ethernet = reply.createNestedObject("ethernet");
  ethernet["dhcp"] = ETH_USE_DHCP;
  ethernet["ip"] = ETH_IP.toString();
  ethernet["gateway"] = ETH_GATEWAY.toString();
  ethernet["subnet"] = ETH_SUBNET.toString();
  ethernet["dns"] = ETH_DNS.toString();
  sendJson(reply);
}

static float clampAngle(uint8_t joint, float value) {
  if (value < JOINT_MIN_DEG[joint]) return JOINT_MIN_DEG[joint];
  if (value > JOINT_MAX_DEG[joint]) return JOINT_MAX_DEG[joint];
  return value;
}

static void writeServo(uint8_t joint, float angle) {
  if (joint >= 5) return;
  angle = clampAngle(joint, angle);
  const float ratio = (angle - JOINT_MIN_DEG[joint]) /
                      (JOINT_MAX_DEG[joint] - JOINT_MIN_DEG[joint]);
  const float pulseUs = SERVO_MIN_US[joint] + ratio * (SERVO_MAX_US[joint] - SERVO_MIN_US[joint]);
  const uint16_t ticks = (uint16_t)lroundf(pulseUs * 4096.0f * SERVO_FREQUENCY_HZ / 1000000.0f);
  pwm.setPWM(SERVO_CHANNEL[joint], 0, ticks);
}

static void writeAllServos() {
  for (uint8_t i = 0; i < 5; ++i) writeServo(i, currentAngles[i]);
}

static void beginMove(const float requested[5], float speedDegPerSec) {
  float maxDelta = 0.0f;
  for (uint8_t i = 0; i < 5; ++i) {
    startAngles[i] = currentAngles[i];
    targetAngles[i] = clampAngle(i, requested[i]);
    const float delta = fabsf(targetAngles[i] - startAngles[i]);
    if (delta > maxDelta) maxDelta = delta;
  }
  if (speedDegPerSec < 1.0f) speedDegPerSec = 1.0f;
  moveDurationMs = (uint32_t)max(80.0f, (maxDelta / speedDegPerSec) * 1000.0f);
  moveStartedAt = millis();
  isMoving = maxDelta > 0.05f;
  poseValid = true;
  if (!isMoving) {
    for (uint8_t i = 0; i < 5; ++i) currentAngles[i] = targetAngles[i];
    writeAllServos();
  }
}

static void updateMotion() {
  if (!isMoving) return;
  const uint32_t now = millis();
  if (now - lastServoUpdate < SERVO_UPDATE_MS) return;
  lastServoUpdate = now;
  const uint32_t elapsed = now - moveStartedAt;
  float t = (moveDurationMs == 0) ? 1.0f : (float)elapsed / (float)moveDurationMs;
  if (t >= 1.0f) t = 1.0f;
  for (uint8_t i = 0; i < 5; ++i) {
    currentAngles[i] = startAngles[i] + (targetAngles[i] - startAngles[i]) * t;
  }
  writeAllServos();
  if (t >= 1.0f) isMoving = false;
}

static void sendJson(JsonDocument &doc) {
  if (!activeClient || !activeClient.connected()) return;
  serializeJson(doc, activeClient);
  activeClient.write('\n');
}

static void sendError(const char *message) {
  StaticJsonDocument<256> reply;
  reply["ok"] = false;
  reply["error"] = message;
  sendJson(reply);
}

static void sendStatus(const char *typeName = "status") {
  StaticJsonDocument<512> reply;
  reply["ok"] = true;
  reply["type"] = typeName;
  reply["firmware"] = "ArmTwin-ESP32";
  reply["moving"] = isMoving;
  reply["pose_valid"] = poseValid;
  reply["pca_ready"] = pcaReady;
  reply["eth_ip"] = ETH.localIP().toString();
  reply["wifi_ip"] = WiFi.softAPIP().toString();
  reply["eth_dhcp"] = ETH_USE_DHCP;
  reply["wifi_ssid"] = WIFI_SSID;
  JsonArray joints = reply.createNestedArray("joints");
  for (uint8_t i = 0; i < 5; ++i) joints.add(currentAngles[i]);
  sendJson(reply);
}

static void handleCommand(char *line) {
  StaticJsonDocument<1536> request;
  const DeserializationError error = deserializeJson(request, line);
  if (error) {
    sendError("Invalid JSON command");
    return;
  }
  const char *cmd = request["cmd"] | "";

  if (strcmp(cmd, "HELLO") == 0 || strcmp(cmd, "GET_STATUS") == 0 || strcmp(cmd, "STATUS") == 0) {
    sendStatus(strcmp(cmd, "HELLO") == 0 ? "hello" : "status");
    return;
  }

  if (strcmp(cmd, "GET_NETWORK_CONFIG") == 0) {
    sendNetworkConfig();
    return;
  }

  if (strcmp(cmd, "SET_NETWORK_CONFIG") == 0) {
    JsonObjectConst wifi = request["wifi"].as<JsonObjectConst>();
    JsonObjectConst ethernet = request["ethernet"].as<JsonObjectConst>();
    const char *ssid = wifi["ssid"] | "";
    const char *password = wifi["password"] | "";
    IPAddress wifiIp, wifiGateway, wifiSubnet;
    IPAddress ethIp, ethGateway, ethSubnet, ethDns;
    const bool dhcp = ethernet["dhcp"] | false;
    const char *wifiIpText = wifi["ip"] | "";
    const char *wifiGatewayText = wifi["gateway"] | "";
    const char *wifiSubnetText = wifi["subnet"] | "";
    const char *ethIpText = ethernet["ip"] | "";
    const char *ethGatewayText = ethernet["gateway"] | "";
    const char *ethSubnetText = ethernet["subnet"] | "";
    const char *ethDnsText = ethernet["dns"] | "";

    if (wifi.isNull() || ethernet.isNull()) {
      sendError("Network settings require wifi and ethernet objects");
      return;
    }
    if (strlen(ssid) == 0 || strlen(ssid) > 32 || strlen(password) < 8 || strlen(password) > 63) {
      sendError("Wi-Fi SSID must be 1-32 bytes and password 8-63 bytes");
      return;
    }
    if (!wifiIp.fromString(wifiIpText) || !wifiGateway.fromString(wifiGatewayText) ||
        !wifiSubnet.fromString(wifiSubnetText) || !validIPv4Config(wifiIp, wifiGateway, wifiSubnet) ||
        subnetPrefixLength(wifiSubnet) < 24 || subnetPrefixLength(wifiSubnet) > 28) {
      sendError("Wi-Fi AP requires a valid IPv4 network and a /24 to /28 subnet mask");
      return;
    }
    if (!dhcp && (!ethIp.fromString(ethIpText) || !ethGateway.fromString(ethGatewayText) ||
        !ethSubnet.fromString(ethSubnetText) || !ethDns.fromString(ethDnsText) ||
        !validIPv4Config(ethIp, ethGateway, ethSubnet))) {
      sendError("Invalid W5500 static IPv4, gateway, DNS or subnet mask");
      return;
    }

    Preferences preferences;
    if (!preferences.begin("armtwin-net", false)) {
      sendError("Unable to open network settings storage");
      return;
    }
    preferences.putString("wifi_ssid", ssid);
    preferences.putString("wifi_pass", password);
    preferences.putString("wifi_ip", wifiIp.toString());
    preferences.putString("wifi_gw", wifiGateway.toString());
    preferences.putString("wifi_mask", wifiSubnet.toString());
    preferences.putBool("eth_dhcp", dhcp);
    preferences.putString("eth_ip", dhcp ? ETH_IP.toString() : ethIp.toString());
    preferences.putString("eth_gw", dhcp ? ETH_GATEWAY.toString() : ethGateway.toString());
    preferences.putString("eth_mask", dhcp ? ETH_SUBNET.toString() : ethSubnet.toString());
    preferences.putString("eth_dns", dhcp ? ETH_DNS.toString() : ethDns.toString());
    preferences.end();

    StaticJsonDocument<256> reply;
    reply["ok"] = true;
    reply["type"] = "network_config_saved";
    reply["rebooting"] = true;
    sendJson(reply);
    if (activeClient) activeClient.flush();
    networkRebootAt = millis() + 1200;
    return;
  }

  if (strcmp(cmd, "MOVEJ") == 0) {
    if (!pcaReady) {
      sendError("PCA9685 not detected; check I2C wiring and 0x40 address");
      return;
    }
    if (!poseValid) {
      sendError("Pose not synchronized; send HOME first");
      return;
    }
    JsonArrayConst values = request["joints"].as<JsonArrayConst>();
    if (values.size() != 5) {
      sendError("MOVEJ requires exactly 5 joint angles");
      return;
    }
    float requested[5];
    for (uint8_t i = 0; i < 5; ++i) requested[i] = values[i].as<float>();
    const float speed = request["speed"] | 60.0f;
    beginMove(requested, speed);
    StaticJsonDocument<192> reply;
    reply["ok"] = true;
    reply["type"] = "move";
    reply["moving"] = isMoving;
    sendJson(reply);
    return;
  }

  if (strcmp(cmd, "GRIP") == 0) {
    if (!pcaReady) {
      sendError("PCA9685 not detected; check I2C wiring and 0x40 address");
      return;
    }
    if (!poseValid) {
      sendError("Pose not synchronized; send HOME first");
      return;
    }
    float requested[5];
    for (uint8_t i = 0; i < 5; ++i) requested[i] = currentAngles[i];
    requested[4] = request["angle"] | 90.0f;
    const float speed = request["speed"] | 90.0f;
    beginMove(requested, speed);
    StaticJsonDocument<192> reply;
    reply["ok"] = true;
    reply["type"] = "grip";
    reply["moving"] = isMoving;
    sendJson(reply);
    return;
  }

  if (strcmp(cmd, "HOME") == 0) {
    if (!pcaReady) {
      sendError("PCA9685 not detected; check I2C wiring and 0x40 address");
      return;
    }
    beginMove(HOME_ANGLE, request["speed"] | 30.0f);
    // Give the physical servos a minimum settling window even if the stored
    // command model already equals HOME (the arm has no position feedback).
    if (moveDurationMs < 1200) moveDurationMs = 1200;
    isMoving = true;
    moveStartedAt = millis();
    // On a fresh boot the commanded model starts at the preset angles but no
    // PWM is emitted until this explicit operator action. Writing the preset
    // pulses here establishes the initial commanded pose.
    writeAllServos();
    poseValid = true;
    sendStatus("home");
    return;
  }

  if (strcmp(cmd, "STOP") == 0) {
    isMoving = false;
    for (uint8_t i = 0; i < 5; ++i) targetAngles[i] = currentAngles[i];
    StaticJsonDocument<192> reply;
    reply["ok"] = true;
    reply["type"] = "stopped";
    reply["moving"] = false;
    sendJson(reply);
    return;
  }

  if (strcmp(cmd, "ADOPT_HOME") == 0) {
    if (!pcaReady) {
      sendError("PCA9685 not detected; check I2C wiring and 0x40 address");
      return;
    }
    // This is a command-position adoption, not sensor feedback. It writes the
    // configured home pulse to all channels; ensure the mechanism is clear.
    for (uint8_t i = 0; i < 5; ++i) currentAngles[i] = HOME_ANGLE[i];
    for (uint8_t i = 0; i < 5; ++i) targetAngles[i] = HOME_ANGLE[i];
    poseValid = true;
    isMoving = false;
    writeAllServos();
    StaticJsonDocument<192> reply;
    reply["ok"] = true;
    reply["type"] = "home";
    sendJson(reply);
    return;
  }

  if (strcmp(cmd, "PING") == 0) {
    StaticJsonDocument<128> reply;
    reply["ok"] = true;
    reply["type"] = "pong";
    reply["millis"] = millis();
    sendJson(reply);
    return;
  }

  sendError("Unknown command");
}

static void acceptClient() {
  NetworkClient incoming = commandServer.accept();
  if (!incoming) return;
  if (activeClient && activeClient.connected()) {
    incoming.println("{\"ok\":false,\"error\":\"Controller is busy with another client\"}");
    incoming.stop();
    return;
  }
  activeClient = incoming;
  activeClient.setNoDelay(true);
  rxLength = 0;
  Serial.println("ArmTwin TCP client connected");
}

static void processClient() {
  if (!activeClient || !activeClient.connected()) {
    if (activeClient) activeClient.stop();
    rxLength = 0;
    return;
  }
  while (activeClient.available()) {
    const int c = activeClient.read();
    if (c < 0) break;
    if (c == '\r') continue;
    if (c == '\n') {
      rxLine[rxLength] = '\0';
      if (rxLength > 0) handleCommand(rxLine);
      rxLength = 0;
    } else if (rxLength < sizeof(rxLine) - 1) {
      rxLine[rxLength++] = (char)c;
    } else {
      rxLength = 0;
      sendError("Command line too long");
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("ArmTwin controller booting...");
  Network.begin();
  loadNetworkConfig();

  // PCA9685 I2C bus: Wire.begin(SDA, SCL, frequency)
  Wire.begin(PCA_SDA, PCA_SCL, 400000);
  if (!pwm.begin()) {
    pcaReady = false;
    Serial.println("ERROR: PCA9685 not detected at I2C 0x40");
  } else {
    pcaReady = true;
    pwm.setPWMFreq(SERVO_FREQUENCY_HZ);
    delay(10);
    // Deliberately do not force servos to HOME on boot. Without joint encoders,
    // the actual arm pose is unknown until the operator explicitly issues HOME.
    // Program and manual MOVEJ commands are rejected until HOME is confirmed.
    Serial.println("PCA9685 ready; servo outputs will be updated on first motion command.");
  }

  // ESP32-S3 GPIO mapping supplied for the W5500 SPI bus.
  SPI.begin(W5500_SCLK, W5500_MISO, W5500_MOSI, W5500_CS);
  ETH.setHostname("ArmTwin-W5500");
  ETH.setPollPeriod(20);  // no W5500 INT wire in the current pin map
  const bool ethStarted = ETH.begin(ETH_PHY_W5500, 1, W5500_CS, W5500_INT, W5500_RST, SPI, 25);
  if (ethStarted) {
    if (!ETH_USE_DHCP) {
      ETH.config(ETH_IP, ETH_GATEWAY, ETH_SUBNET, ETH_DNS);
    }
    Serial.print("W5500 IP: ");
    Serial.println(ETH.localIP());
    Serial.println(ETH_USE_DHCP ? "W5500 address mode: DHCP" : "W5500 address mode: static");
  } else {
    Serial.println("WARNING: W5500 failed to start. Check SPI wiring, power and Arduino-ESP32 core support.");
  }

  WiFi.mode(WIFI_AP);
  WiFi.softAPConfig(WIFI_AP_IP, WIFI_AP_GATEWAY, WIFI_AP_SUBNET);
  const bool apStarted = WiFi.softAP(WIFI_SSID, WIFI_PASSWORD, 6, 0, 2);
  if (apStarted) {
    Serial.print("Wi-Fi AP started: ");
    Serial.print(WIFI_SSID);
    Serial.print("  IP: ");
    Serial.println(WiFi.softAPIP());
  } else {
    Serial.println("WARNING: Wi-Fi AP failed to start.");
  }

  commandServer.begin();
  Serial.print("ArmTwin TCP server listening on port ");
  Serial.println(TCP_PORT);
}

void loop() {
  acceptClient();
  processClient();
  updateMotion();
  if (networkRebootAt != 0 && (int32_t)(millis() - networkRebootAt) >= 0) {
    Serial.println("Applying saved network settings; restarting controller...");
    delay(100);
    ESP.restart();
  }
  delay(1);
}
