// bangtai_camera.ino - Bang tai phan loai, giam sat camera qua UDP/Wi-Fi.
//
// Viec ESP32 lam:
//  - Doc E3F (co vat) va LJ12A3 (kim loai), phan loai M/N, dem, gui $ITEM va $STAT (moi giay) len may tinh.
//  - Dieu khien dong co bang START/STOP/RESET tu giao dien; day solenoid dung hang doi (nhieu vat cung luc).
//  - TU DUNG bang khi: nut dung khan bam, camera bao nguy hiem (D) hoac mat tin hieu ,
//    vat ket. Sau khi dung, KHONG tu chay lai: phai co lenh START moi.
//  - Nut dung khan CUNG cat 24V cua L298N #1, doc lap voi phan mem. Day chi la lop bao ve thu hai.
//
// Ban tin (xem docs/giao_thuc_ban_tin.md):  $ITEM,..  $STAT,ms,cntM,cntN,kick,run,estop,fault  $ERR,JAM
// Camera: UDP 42170, 1 byte S/W/D. Lenh khac: $CMD,START|STOP|RESET|KICKTEST   $CFG,KEY,VALUE        (moi ban tin: $NOI_DUNG*CS)
#include <Arduino.h>
#include <HTTPClient.h>
// De SSID rong: ESP32 phat Wi-Fi. Dien SSID, PASS de dung router.
const char WIFI_SSID[] = "";
const char WIFI_PASS[] = "";
// Tuy chon: neu dung server.py, dien IP laptop va cong HTTP cua server.
const char SERVER_IP[] = "";
const uint16_t SERVER_PORT = 8000;

// ---- Cam bien (NPN 24V, ON = keo ve 0V; ESP32 dung INPUT_PULLUP) ----
const int PIN_E3F   = 32;   // E3F-DS30C4: phat hien vat
const int PIN_LJ    = 33;   // LJ12A3-4-Z/BX: phat hien kim loai

// ---- Nut dung khan ----
// Tiep diem NO cua nut LA38 noi GPIO27 voi GND: bam nut -> muc LOW.
// Neu sau nay dung rele (tiep diem dong khi BINH THUONG), doi thanh HIGH.
const int PIN_ESTOP = 27;
#define ESTOP_ACTIVE_LEVEL LOW

// ---- L298N #1: dong co DC (kenh A) va solenoid (kenh B). Da rut jumper ENA, ENB ----
const int PIN_MOT_EN  = 25;   // ENA, PWM
const int PIN_MOT_IN1 = 26;
const int PIN_MOT_IN2 = 13;
const int PIN_SOL_EN  = 18;   // ENB, chan xung cho solenoid
const int PIN_SOL_IN  = 19;   // IN3, firmware dat HIGH co dinh (IN4 noi GND tren module)
#define MOTOR_REVERSE 0       // 1: dao chieu quay dong co

// ---- L298N #2: moi chan OUT dieu khien 1 tai, tai noi tu OUT xuong GND ----
const int PIN_LAMP_G = 16;    // den xanh
const int PIN_LAMP_Y = 17;    // den vang
const int PIN_LAMP_R = 4;     // den do
const int PIN_BUZZ   = 23;    // coi
#include <WiFi.h>
#include <WiFiUdp.h>
static WiFiUDP cameraUdp;
static const uint16_t CAMERA_PORT = 42170;
static bool cameraBound = false;
static IPAddress cameraIP;
static uint32_t lastBindTry = 0;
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
    if (WIFI_SSID[0] ? WiFi.status() == WL_CONNECTED : WiFi.softAPgetStationNum() > 0) {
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
  if (WIFI_SSID[0]) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  } else {
    WiFi.mode(WIFI_AP);
    if (!WiFi.softAP("BangTai-ESP32", "BangTaiCam24")) Serial.println("Loi tao Wi-Fi AP");
  }
  if (!SERVER_IP[0]) return;
  qLine = xQueueCreate(40, sizeof(LineMsg));
  qCmd = xQueueCreate(4, sizeof(CmdMsg));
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
static bool linkOnline() { return !SERVER_IP[0] || (tLastOk && millis() - tLastOk < 5000); }

// ---- Tham so (chinh bang $CFG) ----
uint32_t DEBOUNCE_MS   = 15;
uint32_t MIN_OBJ_MS    = 40;     // ngan hon: coi la nhieu
uint32_t MAX_OBJ_MS    = 3000;   // vat chan E3F lau hon (tinh luc bang CHAY): bao ket
uint32_t LJ_PRE_MS     = 100;    // LJ bat truoc E3F toi da bao lau van tinh
uint32_t LJ_GUARD_MS   = 80;     // keo dai cua so lay mau LJ sau canh xuong E3F
uint32_t KICK_DELAY_MS = 800;    // tu luc duoi vat roi E3F den luc day
uint32_t KICK_PULSE_MS = 200;    // do rong xung solenoid (toi da KICK_PULSE_MAX_MS)
uint32_t DEAD_MS       = 150;
bool     ENABLE_KICK   = false;  // false: chi giam sat, khong day
bool     KICK_CLASS_METAL = true;// true: day vat KIM LOAI ra thung rieng; false: day vat phi kim
uint8_t  SPEED_PCT     = 100;    // toc do bang, % PWM

// ---- Gioi han co dinh (bao ve solenoid va an toan) ----
const uint32_t KICK_PULSE_MAX_MS = 500;   // khong cho xung dai hon, du $CFG dat the nao
const uint32_t KICK_MIN_GAP_MS   = 300;   // nghi giua 2 lan day (cuon day nong)
const uint32_t KICK_LATE_MS      = 1500;  // qua han lau hon nay thi bo, vat da troi qua
const uint32_t CAM_TIMEOUT_MS    = 1000;  // khong co D/S trong ngan nay: coi la mat tin hieu
const uint32_t ESTOP_RELEASE_MS  = 30;    // nha nut phai on dinh ngan nay moi tinh la nha

// ---- Chan ra: chi ghi khi doi muc (giam tai, de quan sat) ----
static int8_t lastOut[40];
static void outPin(int p, bool v) {
  if (lastOut[p] == (int8_t)v) return;
  lastOut[p] = v; digitalWrite(p, v ? HIGH : LOW);
}
#if defined(ARDUINO_ARCH_ESP32)
  #if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
    static void pwmBegin() { ledcAttach(PIN_MOT_EN, 5000, 8); ledcWrite(PIN_MOT_EN, 0); }
    static void pwmWrite(uint8_t d) { ledcWrite(PIN_MOT_EN, d); }
  #else
    static void pwmBegin() { ledcSetup(0, 5000, 8); ledcAttachPin(PIN_MOT_EN, 0); ledcWrite(0, 0); }
    static void pwmWrite(uint8_t d) { ledcWrite(0, d); }
  #endif
#else
  static void pwmBegin() { outPin(PIN_MOT_EN, false); }
  static void pwmWrite(uint8_t d) { outPin(PIN_MOT_EN, d > 0); }   // mo phong: chi bat/tat
#endif

// ---- Chong doi cho cam bien ----
struct Deb {
  int pin; bool raw, state; uint32_t tChange;
  void begin(int p) { pin = p; pinMode(p, INPUT_PULLUP); raw = state = false; tChange = 0; }
  bool update(uint32_t now) {            // true neu trang thai doi
    bool r = (digitalRead(pin) == LOW);  // LOW = cam bien ON (NPN)
    if (r != raw) { raw = r; tChange = now; }
    if (raw != state && now - tChange >= DEBOUNCE_MS) { state = raw; return true; }
    return false;
  }
};

Deb e3f, lj;
enum State { IDLE, PRESENT, GUARD, DEAD };
State st = IDLE;
uint32_t tStart, tEnd, tDead, tLjLast = 0, ljMs = 0, tLjOn = 0, jamAcc = 0, tPrev = 0;
bool metal = false;
uint32_t cntM = 0, cntN = 0, itemId = 0;

// ---- Trang thai an toan va dieu khien ----
bool run = false;          // bang dang chay (ESP32 dang cap dien dong co)
bool estop = false;        // nut dung khan dang bam
bool fault_ = false;       // loi dang giu (vat ket) cho den khi RESET
char camState = 0;         // 'S', 'D' hoac 0 (chua nhan)
uint32_t tCam = 0;
bool camOK = false, danger = false;

uint8_t cs(const char* s) { uint8_t c = 0; while (*s) c ^= (uint8_t)*s++; return c; }
void emitLine(const char* body) {
  char out[96];
  snprintf(out, sizeof(out), "$%s*%02X", body, cs(body));
  Serial.println(out);
  linkSend(out);
}

// ---- Dong co ----
void motorApply() {
  if (run) {
    outPin(PIN_MOT_IN1, !MOTOR_REVERSE); outPin(PIN_MOT_IN2, MOTOR_REVERSE);
    pwmWrite((uint8_t)((uint32_t)SPEED_PCT * 255 / 100));
  } else {
    pwmWrite(0); outPin(PIN_MOT_IN1, false); outPin(PIN_MOT_IN2, false);
  }
}

// ---- Solenoid va hang doi day (FIFO) ----
const uint8_t KQ = 8;
uint32_t kqDue[KQ]; uint8_t kqHead = 0, kqN = 0;
uint32_t kickFired = 0, kickDropped = 0;
bool solOn = false, solTest = false; uint32_t tSolOn = 0, tSolOff = 0;
void kickPush(uint32_t due) {
  if (kqN >= KQ) { kickDropped++; return; }
  kqDue[(kqHead + kqN) % KQ] = due; kqN++;
}
void kickClear() { kqN = 0; }
void solSet(bool on, uint32_t now) {
  solOn = on; outPin(PIN_SOL_EN, on);
  if (on) tSolOn = now; else tSolOff = now;
}
void kickService(uint32_t now) {
  bool can = !estop && camOK && !fault_ && (run || solTest);
  if (!can) solTest = false;
  if (solOn) {
    uint32_t w = KICK_PULSE_MS > KICK_PULSE_MAX_MS ? KICK_PULSE_MAX_MS : KICK_PULSE_MS;
    if (!can || now - tSolOn >= w) { solSet(false, now); solTest = false; }
    return;
  }
  if (!can) { kickClear(); return; }
  if (solTest) { solSet(true, now); return; }
  while (kqN && (int32_t)(now - kqDue[kqHead]) > (int32_t)KICK_LATE_MS) {    // qua han: bo
    kqHead = (kqHead + 1) % KQ; kqN--; kickDropped++;
  }
  if (kqN && (int32_t)(now - kqDue[kqHead]) >= 0 && now - tSolOff >= KICK_MIN_GAP_MS) {
    solSet(true, now); kickFired++;
    kqHead = (kqHead + 1) % KQ; kqN--;
  }
}

// ---- Den va coi ----
uint8_t buzzLeft = 0; bool buzzOn = false; uint32_t tBuzz = 0;
void beep(uint8_t n) { buzzLeft = n; }
void lampsAndBuzzer(uint32_t now) {
  bool slow = ((now / 500) % 2) == 0, fast = ((now / 150) % 2) == 0;
  bool red = estop || danger;
  bool yel = fault_ || (camOK && camState == 'W') || (!linkOnline() && fast);
  bool grn = run ? (camState != 'W') : ((!red && !fault_) ? slow : false);   // nhap nhay = san sang START
  outPin(PIN_LAMP_R, red); outPin(PIN_LAMP_Y, yel); outPin(PIN_LAMP_G, grn);
  if (buzzOn) { if (now - tBuzz >= 120) { buzzOn = false; tBuzz = now; } }
  else if (buzzLeft && now - tBuzz >= 120) { buzzLeft--; buzzOn = true; tBuzz = now; }
  outPin(PIN_BUZZ, buzzOn);
}

// ---- Lenh ----
void doCmd(const char* c) {
  if (!strcmp(c, "START")) {
    if (!run && !estop && camOK && !fault_) { run = true; motorApply(); beep(1); }
  } else if (!strcmp(c, "STOP")) {
    if (run) { run = false; motorApply(); kickClear(); }
  } else if (!strcmp(c, "RESET")) {
    if (!estop) fault_ = false;                      // chi xoa loi, khong tu chay
  } else if (!strcmp(c, "KICKTEST")) {               // thu day khi chua noi bang: 1 xung, chi khi dang dung
    if (!run && !estop && camOK && !fault_ && !solOn) solTest = true;
  }
}
uint32_t clampv(uint32_t v, uint32_t lo, uint32_t hi) { return v < lo ? lo : (v > hi ? hi : v); }
void doCfg(const char* k, uint32_t v) {
  if (!strcmp(k, "DEBOUNCE")) DEBOUNCE_MS = clampv(v, 1, 100);
  else if (!strcmp(k, "KICKDELAY")) KICK_DELAY_MS = clampv(v, 0, 5000);
  else if (!strcmp(k, "KICKPULSE")) KICK_PULSE_MS = clampv(v, 20, KICK_PULSE_MAX_MS);
  else if (!strcmp(k, "LJGUARD")) LJ_GUARD_MS = clampv(v, 0, 500);
  else if (!strcmp(k, "KICK")) { ENABLE_KICK = (v != 0); if (!ENABLE_KICK) kickClear(); }
  else if (!strcmp(k, "KICKCLS")) KICK_CLASS_METAL = (v != 0);
  else if (!strcmp(k, "SPEED")) { SPEED_PCT = (uint8_t)clampv(v, 10, 100); motorApply(); }
  else if (!strcmp(k, "RESET")) { cntM = cntN = itemId = 0; }
}
void handleLine(char* line) {                        // $KIND,a,b*CS
  char* star = strrchr(line, '*');
  if (!star || line[0] != '$' || !star[1] || !star[2]) return;
  *star = 0;
  char hex[3] = { star[1], star[2], 0 };
  if (cs(line + 1) != (uint8_t)strtol(hex, NULL, 16)) return;   // sai checksum: bo
  char* kind = strtok(line + 1, ",");
  char* a = kind ? strtok(NULL, ",") : NULL;
  char* b = a ? strtok(NULL, ",") : NULL;
  if (!kind || !a) return;
  if (!strcmp(kind, "CMD")) doCmd(a);
  else if (!strcmp(kind, "CFG") && b) doCfg(a, (uint32_t)atol(b));
}

// ---- An toan: chay moi vong lap, truoc moi viec khac ----
uint32_t tEstopSeen = 0;
void safetyUpdate(uint32_t now) {
  bool pressed = (digitalRead(PIN_ESTOP) == ESTOP_ACTIVE_LEVEL);
  if (pressed) { estop = true; tEstopSeen = now; }                      // bam: co hieu luc ngay
  else if (estop && now - tEstopSeen >= ESTOP_RELEASE_MS) estop = false; // nha: phai on dinh moi tinh
  bool camFresh = camState && (now - tCam <= CAM_TIMEOUT_MS);
  camOK = cameraBound && camFresh && (camState == 'S' || camState == 'W');
  danger = !camOK;
  if (run && (estop || !camOK || fault_)) { run = false; motorApply(); kickClear(); }
}

// Mot datagram = mot trang thai. Xu ly D truoc khi doc goi tiep theo.
void pollCamera(uint32_t now) {
  IPAddress ip(0, 0, 0, 0);
  if (!WIFI_SSID[0]) ip = WiFi.softAPIP();
  else if (WiFi.status() == WL_CONNECTED) ip = WiFi.localIP();
  if (ip != cameraIP) {
    cameraUdp.stop();
    cameraBound = false;
    camState = 0;
    cameraIP = ip;
    lastBindTry = now - 1000;
  }
  if (!cameraBound && ip != IPAddress(0, 0, 0, 0) && now - lastBindTry >= 1000) {
    lastBindTry = now;
    cameraBound = cameraUdp.begin(CAMERA_PORT) == 1;
    if (cameraBound) {
      Serial.print("Camera UDP 42170 - IP: ");
      Serial.println(ip);
    }
  }
  for (int i = 0; cameraBound && i < 16; ++i) {
    int size = cameraUdp.parsePacket();
    if (size <= 0) break;
    int ch = cameraUdp.read();
    char discard[128];
    while (cameraUdp.available()) cameraUdp.read(discard, sizeof(discard));
    if (size != 1 || (ch != 'S' && ch != 'W' && ch != 'D')) continue;
    camState = (char)ch;
    tCam = now;
    safetyUpdate(now);
  }
}

void sendStat(uint32_t now) {
  char b[64];
  snprintf(b, sizeof(b), "STAT,%lu,%lu,%lu,%d,%d,%d,%d", (unsigned long)now, (unsigned long)cntM,
           (unsigned long)cntN, ENABLE_KICK ? 1 : 0, run ? 1 : 0, estop ? 1 : 0, fault_ ? 1 : 0);
  emitLine(b);
}

void setup() {
  for (int i = 0; i < 40; i++) lastOut[i] = -1;
  const int outs[] = { PIN_MOT_IN1, PIN_MOT_IN2, PIN_SOL_EN, PIN_LAMP_G, PIN_LAMP_Y, PIN_LAMP_R, PIN_BUZZ };
  for (unsigned i = 0; i < sizeof(outs) / sizeof(outs[0]); i++) { pinMode(outs[i], OUTPUT); outPin(outs[i], false); }
  pinMode(PIN_MOT_EN, OUTPUT); pwmBegin();
  pinMode(PIN_SOL_IN, OUTPUT); outPin(PIN_SOL_IN, true);   // IN3 co dinh HIGH; solenoid chi chay khi ENB co xung
  pinMode(PIN_ESTOP, INPUT_PULLUP);
  Serial.begin(115200);
  e3f.begin(PIN_E3F); lj.begin(PIN_LJ);
  estop = (digitalRead(PIN_ESTOP) == ESTOP_ACTIVE_LEVEL);
  tPrev = millis();
  linkBegin();
}

void loop() {
  uint32_t now = millis(), dt = now - tPrev; tPrev = now;
  bool eChg = e3f.update(now), lChg = lj.update(now);
  if (lj.state) { tLjLast = now; }
  if (lChg && lj.state) tLjOn = now;
  if (lChg && !lj.state) ljMs += now - tLjOn;

  bool pEstop = estop, pDanger = danger, pFault = fault_, pRun = run;
  safetyUpdate(now);
  pollCamera(now);
  safetyUpdate(now);

  static char buf[64]; static uint8_t n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { if (n) { buf[n] = 0; handleLine(buf); n = 0; } }
    else if (n < sizeof(buf) - 1) buf[n++] = c;
  }
  char rc[12];
  if (linkPollCmd(rc)) doCmd(rc);

  switch (st) {
    case IDLE:
      if (eChg && e3f.state) {
        tStart = now; ljMs = 0; jamAcc = 0;
        metal = lj.state || (now - tLjLast <= LJ_PRE_MS && tLjLast != 0);
        if (lj.state) tLjOn = now;
        st = PRESENT;
      }
      break;
    case PRESENT:
      if (lj.state) metal = true;
      if (run) jamAcc += dt;                         // chi tinh luc bang chay: dung bang khong gay bao ket gia
      if (eChg && !e3f.state) {
        tEnd = now;
        if (tEnd - tStart < MIN_OBJ_MS) st = IDLE;
        else st = GUARD;
      } else if (jamAcc > MAX_OBJ_MS) {
        emitLine("ERR,JAM");
        fault_ = true; run = false; motorApply(); kickClear();
        st = DEAD; tDead = now;
      }
      break;
    case GUARD:
      if (lj.state) metal = true;
      if (now - tEnd >= LJ_GUARD_MS) {
        if (lj.state) ljMs += now - tLjOn;           // chot do dai neu van dang ON
        itemId++;
        if (metal) cntM++; else cntN++;
        char b[64];
        snprintf(b, sizeof(b), "ITEM,%lu,%c,%lu,%lu,%lu", (unsigned long)itemId, metal ? 'M' : 'N',
                 (unsigned long)(tEnd - tStart), (unsigned long)ljMs, (unsigned long)now);
        emitLine(b);
        if (ENABLE_KICK && run && metal == KICK_CLASS_METAL) kickPush(tEnd + KICK_DELAY_MS);
        st = DEAD; tDead = now;
      }
      break;
    case DEAD:
      if (now - tDead >= DEAD_MS && !e3f.state) st = IDLE;
      break;
  }

  kickService(now);
  if ((estop && !pEstop) || (danger && !pDanger) || (fault_ && !pFault)) beep(3);
  lampsAndBuzzer(now);

  static uint32_t tStat = 0;
  bool changed = (run != pRun) || (estop != pEstop) || (fault_ != pFault);
  if (changed || now - tStat >= 1000) { tStat = now; sendStat(now); }
}
