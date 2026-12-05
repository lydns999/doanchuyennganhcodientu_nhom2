// wifi_link.h - Wi-Fi cho firmware gop (esp32all):
//  1) Nhan trang thai camera qua UDP cong 42170 (1 byte S / W / D) tu camera_wifi.py.
//  2) Neu co SERVER_IP: gui ban tin len may chu (POST /api/line) va nhan lenh START/STOP/RESET trong phan hoi.
// Che do mang: WIFI_SSID rong -> ESP32 tu phat Wi-Fi "BangTai-ESP32" (mat khau BangTaiCam24), laptop noi vao do.
//              WIFI_SSID co gia tri -> ESP32 noi vao router do.
// Khong co config.h van bien dich duoc (mac dinh: tu phat Wi-Fi, khong gui len may chu).
// Gui ban tin len may chu chay trong tac vu rieng tren loi 0 de mang cham khong lam cham doc cam bien.
// TRANG THAI: dua theo dem_vat_wifi.ino va bangtai_camera.ino (nhom), chua bien dich voi loi ESP32 that va chua thu tren phan cung.
#pragma once
#include <WiFi.h>
#include <WiFiUdp.h>
#include <HTTPClient.h>
#if defined(__has_include)
#  if __has_include("config.h")
#    include "config.h"
#  endif
#endif
#ifndef WIFI_SSID
#define WIFI_SSID "ayaya"
#endif
#ifndef WIFI_PASS
#define WIFI_PASS "phu190820005"
#endif
#ifndef SERVER_IP
#define SERVER_IP "10.211.47.151"
#endif
#ifndef SERVER_PORT
#define SERVER_PORT 8765
#endif
#define CAMERA_UDP_PORT 42170

struct LineMsg { char s[96]; };
struct CmdMsg  { char s[12]; };
static QueueHandle_t qLine = NULL, qCmd = NULL;
static volatile uint32_t tLastOk = 0;
static WiFiUDP cameraUdp;
static bool cameraBound = false;
static volatile uint32_t udpPk = 0;
static volatile char lastCamCh = 0;
static uint32_t lastBindTry = 0;

static bool wifiReady() {
  return WIFI_SSID[0] ? (WiFi.status() == WL_CONNECTED) : true;   // che do tu phat: luon san sang
}

static void taskMang(void*) {
  String url = String("http://") + SERVER_IP + ":" + SERVER_PORT + "/api/line";
  static char batch[640];
  size_t bl = 0;
  for (;;) {
    LineMsg m;
    while (bl < sizeof(batch) - 100 && xQueueReceive(qLine, &m, 0) == pdTRUE) {
      size_t n = strlen(m.s);
      memcpy(batch + bl, m.s, n); bl += n; batch[bl++] = '\n';
    }
    bool net = WIFI_SSID[0] ? (WiFi.status() == WL_CONNECTED) : (WiFi.softAPgetStationNum() > 0);
static uint32_t tDbg = 0;
if (millis() - tDbg > 2000) { tDbg = millis(); Serial.printf("[link] net=%d ip=%s udp=%d pk=%u last=%c\n", net, WiFi.localIP().toString().c_str(), cameraBound, (unsigned)udpPk, lastCamCh ? lastCamCh : '-'); }
    if (net) {
      HTTPClient http;
      http.setTimeout(800);
      if (http.begin(url)) {
        http.addHeader("Content-Type", "text/plain");
        int code = http.POST((uint8_t*)batch, bl);
	Serial.printf("POST %s -> %d\n", url.c_str(), code);       // than rong van duoc: dung de hoi lenh
        if (code == 200) {
          bl = 0;
          tLastOk = millis();
          String r = http.getString();
          CmdMsg c; c.s[0] = 0;
          if (r.indexOf("START") >= 0) strcpy(c.s, "START");
          else if (r.indexOf("STOP") >= 0) strcpy(c.s, "STOP");
          else if (r.indexOf("RESET") >= 0) strcpy(c.s, "RESET");
          if (c.s[0]) xQueueSend(qCmd, &c, 0);
        }
        http.end();
      }
    }
    if (bl >= sizeof(batch) - 100) bl = 0;               // mat ket noi lau, bo bot de khong tran bo nho
    vTaskDelay(250 / portTICK_PERIOD_MS);
  }
}

static void linkBegin() {
  if (WIFI_SSID[0]) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
WiFi.setSleep(false);
  } else {
    WiFi.mode(WIFI_AP);
    if (!WiFi.softAP("BangTai-ESP32", "BangTaiCam24")) Serial.println("Loi tao Wi-Fi AP");
  }
	Serial.printf("[link] SSID='%s' SERVER_IP='%s' PORT=%d\n", WIFI_SSID, SERVER_IP, SERVER_PORT);
  if (!SERVER_IP[0]) return;                             // khong co may chu: chi nhan camera
  qLine = xQueueCreate(40, sizeof(LineMsg));
  qCmd  = xQueueCreate(4, sizeof(CmdMsg));
  if (!qLine || !qCmd) return;
  xTaskCreatePinnedToCore(taskMang, "mang", 8192, NULL, 1, NULL, 0);
}
static void linkSend(const char* line) {
  if (!qLine) return;
  LineMsg m; strncpy(m.s, line, sizeof(m.s) - 1); m.s[sizeof(m.s) - 1] = 0;
  xQueueSend(qLine, &m, 0);
}
static bool linkPollCmd(char* out) {
  CmdMsg c;
  if (qCmd && xQueueReceive(qCmd, &c, 0) == pdTRUE) { strcpy(out, c.s); return true; }
  return false;
}
// Khong co may chu thi khong can bao "mat ket noi may chu".
static bool linkOnline() { return !SERVER_IP[0] || (tLastOk && millis() - tLastOk < 5000); }

// Camera qua UDP: tra ve true va ky tu moi nhat (S / W / D) neu vua nhan duoc goi tin.
static bool linkCamPoll(char* out) {
  uint32_t now = millis();
  if (!cameraBound) {
    if (!wifiReady() || now - lastBindTry < 1000) return false;
    lastBindTry = now;
    cameraBound = (cameraUdp.begin(CAMERA_UDP_PORT) == 1);
    return false;
  }
  bool got = false;
  int size;
  while ((size = cameraUdp.parsePacket()) > 0) {
    udpPk++;
    int ch = cameraUdp.read();
    if (ch >= 32 && ch < 127) lastCamCh = (char)ch;
    while (cameraUdp.available()) cameraUdp.read();
    if (ch == 'S' || ch == 'W' || ch == 'D') { *out = (char)ch; got = true; }
  }
  return got;
}
