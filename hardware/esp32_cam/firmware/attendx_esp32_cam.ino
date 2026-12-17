/*
 * AttendX ESP32-CAM firmware (AI-Thinker / OV2640)
 *
 * Edit WIFI_SSID, WIFI_PASSWORD and ATTENDX_CAPTURE_URL before uploading.
 * The capture URL should accept a multipart/form-data POST containing:
 *   - "device_id" text field
 *   - "image" JPEG file field
 *
 * LED pins: GPIO33 (red), GPIO2 (green), GPIO15 (active buzzer).
 * OLED: SSD1306 I2C on GPIO13 (SDA) and GPIO14 (SCL), address 0x3C.
 * GPIO4 is reserved for the board flash LED and is not used.
 * Requires Adafruit GFX Library and Adafruit SSD1306.
 */
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "esp_camera.h"

// ---------- Configuration ----------
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Example: http://192.168.1.100:3000/api/attendance/camera-capture
const char* ATTENDX_CAPTURE_URL = "http://192.168.1.100:3000/api/attendance/camera-capture";
const char* DEVICE_ID = "ESP32-CAM-01";

// AI-Thinker GPIOs
#define PIN_RED_LED    33
#define PIN_GREEN_LED  2
#define PIN_BUZZER     15

// SSD1306 OLED I2C pins
#define PIN_OLED_SDA   13
#define PIN_OLED_SCL   14
#define OLED_I2C_ADDR  0x3C

#define LED_ON      LOW
#define LED_OFF     HIGH

// Camera (AI-Thinker)
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

WebServer server(80);
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
bool oledReady = false;
bool cameraReady = false;

void setRed(bool on)  { digitalWrite(PIN_RED_LED, on ? LED_ON : LED_OFF); }
void setGreen(bool on){ digitalWrite(PIN_GREEN_LED, on ? LED_ON : LED_OFF); }
void beep(int count = 1, int ms = 100) {
  for (int i = 0; i < count; i++) {
    digitalWrite(PIN_BUZZER, HIGH); delay(ms);
    digitalWrite(PIN_BUZZER, LOW); delay(ms);
  }
}

void oledMessage(const char* title, const char* line1 = "", const char* line2 = "", const char* line3 = "") {
  if (!oledReady) return;
  oled.clearDisplay();
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0);
  oled.println(title);
  oled.drawLine(0, 9, 127, 9, SSD1306_WHITE);
  oled.setCursor(0, 15); oled.println(line1);
  oled.setCursor(0, 27); oled.println(line2);
  oled.setCursor(0, 39); oled.println(line3);
  oled.display();
}

void oledStatus(const char* action = "Ready") {
  if (!oledReady) return;
  oled.clearDisplay();
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0); oled.println("ATTENDX ESP32-CAM");
  oled.drawLine(0, 9, 127, 9, SSD1306_WHITE);
  oled.setCursor(0, 15); oled.print("Device: "); oled.println(DEVICE_ID);
  oled.setCursor(0, 27); oled.print("WiFi: "); oled.println(WiFi.status() == WL_CONNECTED ? "Connected" : "Disconnected");
  oled.setCursor(0, 39); oled.print("Camera: "); oled.println(cameraReady ? "Ready" : "Failed");
  oled.setCursor(0, 51); oled.print("Action: "); oled.println(action);
  oled.display();
}

bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 12;
  config.fb_count = 2;
  config.grab_mode = CAMERA_GRAB_LATEST;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", err);
    return false;
  }
  sensor_t* s = esp_camera_sensor_get();
  if (s) {
    s->set_whitebal(s, 1);
    s->set_awb_gain(s, 1);
    s->set_exposure_ctrl(s, 1);
    s->set_gain_ctrl(s, 1);
  }
  return true;
}

void handleCapture() {
  oledStatus("Capturing");
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    oledStatus("Capture failed");
    server.send(500, "text/plain", "Camera capture failed");
    return;
  }
  WiFiClient client = server.client();
  server.sendHeader("Content-Type", "image/jpeg");
  server.setContentLength(fb->len);
  server.send(200, "image/jpeg", "");
  client.write(fb->buf, fb->len);
  esp_camera_fb_return(fb);
  oledStatus("Captured");
}

void handleStream() {
  oledStatus("Streaming");
  WiFiClient client = server.client();
  if (!client.connected()) return;
  client.printf("HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=frame\r\n\r\n");
  while (client.connected()) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) { delay(100); continue; }
    client.printf("--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", fb->len);
    client.write(fb->buf, fb->len);
    client.print("\r\n");
    esp_camera_fb_return(fb);
    if (!client.connected()) break;
    delay(50);
  }
  oledStatus("Ready");
}

String htmlPage() {
  return String("<!doctype html><html><head><meta name=viewport content='width=device-width'>"
                "<title>AttendX Camera</title></head><body style='font-family:sans-serif;text-align:center'>"
                "<h2>AttendX ESP32-CAM</h2><img src='/stream' style='max-width:95%'><br><br>"
                "<button onclick=location='/capture'>Capture</button> "
                "<button onclick=location='/attendx'>Send to AttendX</button><p id=st></p></body></html>");
}

bool postToAttendX() {
  if (WiFi.status() != WL_CONNECTED) return false;
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return false;

  HTTPClient http;
  WiFiClient tcp;
  const String boundary = "----AttendXESP32CAM";
  String head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n" + DEVICE_ID + "\r\n";
  head += "--" + boundary + "\r\nContent-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String tail = "\r\n--" + boundary + "--\r\n";

  if (!http.begin(tcp, ATTENDX_CAPTURE_URL)) {
    esp_camera_fb_return(fb);
    return false;
  }
  http.addHeader("Content-Type", "multipart/form-data; boundary=" + boundary);
  http.setTimeout(10000);

  String body = head;
  body.reserve(body.length() + fb->len + tail.length());
  for (uint32_t i = 0; i < fb->len; i++) body += (char)fb->buf[i];
  body += tail;
  esp_camera_fb_return(fb);
  int code = http.POST((uint8_t*)body.c_str(), body.length());
  http.end();
  return code > 0 && code < 400;
}

void handleAttendX() {
  setRed(true);
  setGreen(false);
  oledStatus("Uploading");
  bool ok = postToAttendX();
  setGreen(ok);
  setRed(!ok);
  if (ok) {
    oledStatus("Upload OK");
    beep(1, 80);
  } else {
    oledStatus("Upload failed");
    beep(3, 80);
  }
  server.send(ok ? 200 : 502, "text/plain", ok ? "Sent to AttendX" : "Upload failed");
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_RED_LED, OUTPUT);
  pinMode(PIN_GREEN_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  setRed(false); setGreen(false); digitalWrite(PIN_BUZZER, LOW);

  Wire.begin(PIN_OLED_SDA, PIN_OLED_SCL);
  Wire.setClock(100000);
  oledReady = oled.begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDR);
  if (oledReady) oledMessage("ATTENDX", "OLED ready", "Starting...", "");
  else Serial.println("OLED init failed");

  cameraReady = initCamera();
  if (!cameraReady) {
    setRed(true);
    oledMessage("ATTENDX", "Camera: FAILED", "Check camera", "");
    Serial.println("Fatal: camera not initialized");
  }

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 20000) {
    oledMessage("ATTENDX", "WiFi connecting", WIFI_SSID, "");
    delay(300); Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("IP: "); Serial.println(WiFi.localIP());
    setGreen(true); beep(1, 70);
  } else {
    setRed(true); beep(3, 70);
  }
  oledStatus("Ready");

  server.on("/", HTTP_GET, []() { server.send(200, "text/html", htmlPage()); });
  server.on("/capture", HTTP_GET, handleCapture);
  server.on("/stream", HTTP_GET, handleStream);
  server.on("/attendx", HTTP_GET, handleAttendX);
  server.on("/status", HTTP_GET, []() {
    oledStatus("Status request");
    server.send(200, "application/json", "{\"device\":\"" DEVICE_ID "\",\"wifi\":\"" + (WiFi.status() == WL_CONNECTED ? String("connected") : String("disconnected")) + "\"}");
  });
  server.begin();
}

void loop() {
  server.handleClient();
}
