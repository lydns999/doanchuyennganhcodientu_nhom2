// wifi_link.h - Gui ban tin len may chu (POST /api/line) va nhan lenh START/STOP/RESET trong phan hoi.
// Chay trong tac vu rieng tren loi 0 de mang cham khong lam cham doc cam bien. Chi bien dich cho ESP32.
// TRANG THAI: dua theo dem_vat_wifi.ino (da chay duoc), chua thu cung firmware moi tren phan cung.
#pragma once
#include <WiFi.h>
#include <HTTPClient.h>
#include "config.h"

struct LineMsg { char s[96]; };
struct CmdMsg  { char s[12]; };
static QueueHandle_t qLine = NULL, qCmd = NULL;
static volatile uint32_t tLastOk = 0;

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
    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.setTimeout(800);
      if (http.begin(url)) {
        http.addHeader("Content-Type", "text/plain");
        int code = http.POST((uint8_t*)batch, bl);       // than rong van duoc: dung de hoi lenh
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
  qLine = xQueueCreate(40, sizeof(LineMsg));
  qCmd  = xQueueCreate(4, sizeof(CmdMsg));
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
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
static bool linkOnline() { return WiFi.status() == WL_CONNECTED && (millis() - tLastOk) < 5000; }
