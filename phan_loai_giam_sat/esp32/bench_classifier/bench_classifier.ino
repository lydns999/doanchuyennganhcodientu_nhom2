// bench_classifier.ino - BAN NHAP, chua bien dich va chua chay tren phan cung
// Doc E3F (phat hien vat) va LJ12A3 (kim loai), phan loai M/N, dem, gui ban tin qua serial.
#include <Arduino.h>

// Khi thu tren Wokwi (nut nhan noi GND, khong co dien tro keo len): bo dau // o dong duoi
// #define WOKWI_SIM

// ---- Chan (de xuat) ----
const int PIN_E3F    = 32;   // NPN: ON = muc LOW, keo len 3V3 bang 10k
const int PIN_LJ     = 33;
const int PIN_KICK_M = 25;   // chi dung o che do bench (driver solenoid rieng)
const int PIN_KICK_N = 26;

// ---- Tham so (chinh bang $CFG) ----
uint32_t DEBOUNCE_MS   = 15;
uint32_t MIN_OBJ_MS    = 40;     // ngan hon: coi la nhieu
uint32_t MAX_OBJ_MS    = 3000;   // dai hon: bao ket
uint32_t LJ_PRE_MS     = 100;    // LJ bat truoc E3F toi da bao lau van tinh
uint32_t LJ_GUARD_MS   = 80;     // keo dai cua so lay mau LJ sau canh xuong E3F
uint32_t KICK_DELAY_MS = 800;
uint32_t KICK_PULSE_MS = 400;
uint32_t DEAD_MS       = 150;
bool     ENABLE_KICK   = false;  // false: chi giam sat, khong dieu khien gat

struct Deb {
  int pin; bool raw, state; uint32_t tChange;
  void begin(int p) { pin = p;
#ifdef WOKWI_SIM
    pinMode(p, INPUT_PULLUP);
#else
    pinMode(p, INPUT);
#endif
    raw = state = false; tChange = 0; }
  bool update(uint32_t now) {            // tra ve true neu trang thai doi
    bool r = (digitalRead(pin) == LOW);  // LOW = cam bien ON (NPN)
    if (r != raw) { raw = r; tChange = now; }
    if (raw != state && now - tChange >= DEBOUNCE_MS) { state = raw; return true; }
    return false;
  }
};

Deb e3f, lj;
enum State { IDLE, PRESENT, GUARD, WAIT_KICK, KICKING, DEAD };
State st = IDLE;
uint32_t tStart, tEnd, tKick, tDead, tLjLast = 0, ljMs = 0, tLjOn = 0;
bool metal = false;
uint32_t cntM = 0, cntN = 0, itemId = 0;

uint8_t cs(const char* s) { uint8_t c = 0; while (*s) c ^= (uint8_t)*s++; return c; }
void sendLine(const char* body) {
  char out[96];
  snprintf(out, sizeof(out), "$%s*%02X", body, cs(body));
  Serial.println(out);
}

void handleCfg(char* line) {             // $CFG,KEY,VALUE*CS
  char* star = strrchr(line, '*');
  if (!star || line[0] != '$') return;
  *star = 0;
  char hex[3] = { star[1], star[2], 0 };
  if (cs(line + 1) != (uint8_t)strtol(hex, NULL, 16)) return;
  strtok(line + 1, ",");                 // bo "CFG"
  char* key = strtok(NULL, ",");
  char* val = strtok(NULL, ",");
  if (!key || !val) return;
  uint32_t v = (uint32_t)atol(val);
  if (!strcmp(key, "DEBOUNCE")) DEBOUNCE_MS = v;
  else if (!strcmp(key, "KICKDELAY")) KICK_DELAY_MS = v;
  else if (!strcmp(key, "KICKPULSE")) KICK_PULSE_MS = v;
  else if (!strcmp(key, "LJGUARD")) LJ_GUARD_MS = v;
  else if (!strcmp(key, "KICK")) ENABLE_KICK = (v != 0);
  else if (!strcmp(key, "RESET")) { cntM = cntN = itemId = 0; }
}

void setup() {
  Serial.begin(115200);
  e3f.begin(PIN_E3F); lj.begin(PIN_LJ);
  pinMode(PIN_KICK_M, OUTPUT); pinMode(PIN_KICK_N, OUTPUT);
  digitalWrite(PIN_KICK_M, LOW); digitalWrite(PIN_KICK_N, LOW);
}

void loop() {
  uint32_t now = millis();
  bool eChg = e3f.update(now), lChg = lj.update(now);
  if (lj.state) { tLjLast = now; }
  if (lChg && lj.state) tLjOn = now;
  if (lChg && !lj.state) ljMs += now - tLjOn;

  switch (st) {
    case IDLE:
      if (eChg && e3f.state) {
        tStart = now; ljMs = 0;
        metal = lj.state || (now - tLjLast <= LJ_PRE_MS && tLjLast != 0);
        if (lj.state) tLjOn = now;
        st = PRESENT;
      }
      break;
    case PRESENT:
      if (lj.state) metal = true;
      if (eChg && !e3f.state) {
        tEnd = now;
        if (tEnd - tStart < MIN_OBJ_MS) { st = IDLE; }
        else st = GUARD;
      } else if (now - tStart > MAX_OBJ_MS) {
        sendLine("ERR,JAM"); st = DEAD; tDead = now;
      }
      break;
    case GUARD:
      if (lj.state) metal = true;
      if (now - tEnd >= LJ_GUARD_MS) {
        if (lj.state) ljMs += now - tLjOn;       // chot do dai neu van dang ON
        itemId++;
        if (metal) cntM++; else cntN++;
        char b[64];
        snprintf(b, sizeof(b), "ITEM,%lu,%c,%lu,%lu,%lu", (unsigned long)itemId, metal ? 'M' : 'N',
                 (unsigned long)(tEnd - tStart), (unsigned long)ljMs, (unsigned long)now);
        sendLine(b);
        if (ENABLE_KICK) st = WAIT_KICK; else { st = DEAD; tDead = now; }
      }
      break;
    case WAIT_KICK:                              // gia dinh mot vat tai mot thoi diem
      if (now - tEnd >= KICK_DELAY_MS) {
        digitalWrite(metal ? PIN_KICK_M : PIN_KICK_N, HIGH);
        tKick = now; st = KICKING;
      }
      break;
    case KICKING:
      if (now - tKick >= KICK_PULSE_MS) {
        digitalWrite(PIN_KICK_M, LOW); digitalWrite(PIN_KICK_N, LOW);
        st = DEAD; tDead = now;
      }
      break;
    case DEAD:
      if (now - tDead >= DEAD_MS && !e3f.state) st = IDLE;
      break;
  }

  static uint32_t tStat = 0;
  if (now - tStat >= 1000) {
    tStat = now;
    char b[64];
    snprintf(b, sizeof(b), "STAT,%lu,%lu,%lu,%d", (unsigned long)now,
             (unsigned long)cntM, (unsigned long)cntN, ENABLE_KICK ? 1 : 0);
    sendLine(b);
  }

  static char buf[64]; static uint8_t n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { if (n) { buf[n] = 0; handleCfg(buf); n = 0; } }
    else if (n < sizeof(buf) - 1) buf[n++] = c;
  }
}
