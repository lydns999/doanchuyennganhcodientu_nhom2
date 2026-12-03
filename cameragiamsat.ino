/*
  He thong canh bao vung nguy hiem - firmware ESP32

  Nhan 1 ky tu tu laptop qua USB serial (115200):
    S = Safe     (an toan)
    W = Warning  (canh bao)
    D = Danger   (nguy hiem)

  An toan:
    - Khoi dong o trang thai D cho den khi nhan lenh dau tien.
    - Qua TIMEOUT_MS khong nhan duoc lenh hop le -> tu dong ve D.

  Giai doan thu camera: de ENABLE_CONVEYOR = false va ENABLE_TOWER_LIGHT = false,
  chi dung den LED onboard (GPIO2) de kiem tra:
    S = tat, W = nhay cham, D = sang lien tuc.
*/

// ======================= CAU HINH =======================
#define ENABLE_CONVEYOR     false   // true khi da noi L298N + motor 24V
#define ENABLE_TOWER_LIGHT  false   // true khi da noi module relay + den thap 24V

const unsigned long TIMEOUT_MS = 1000;
const bool RELAY_ACTIVE_LOW = true;   // da so module relay kich muc thap

// Chan
const int PIN_STATUS_LED = 2;         // LED onboard
const int PIN_ENA = 25;               // L298N ENA (PWM)
const int PIN_IN1 = 26;               // L298N IN1
const int PIN_IN2 = 27;               // L298N IN2
const int PIN_RELAY_RED = 16;         // relay IN1 -> den do
const int PIN_RELAY_YELLOW = 17;      // relay IN2 -> den vang
const int PIN_RELAY_GREEN = 18;       // relay IN3 -> den xanh

// Toc do bang tai (0-255), chinh khi thu thuc te
const int SPEED_RUN = 255;
const int SPEED_SLOW = 160;           // neu motor khong quay duoc thi tang len

const int PWM_FREQ = 1000;
const int PWM_BITS = 8;
const int PWM_CHANNEL = 0;            // chi dung voi core ESP32 2.x
// ========================================================

char state = 'D';
char lastApplied = 0;
unsigned long lastRx = 0;
bool timedOut = false;

// ---------- PWM (tuong thich core 2.x va 3.x) ----------
void pwmBegin() {
#if ENABLE_CONVEYOR
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_ENA, PWM_FREQ, PWM_BITS);
#else
  ledcSetup(PWM_CHANNEL, PWM_FREQ, PWM_BITS);
  ledcAttachPin(PIN_ENA, PWM_CHANNEL);
#endif
#endif
}

void pwmWrite(int duty) {
#if ENABLE_CONVEYOR
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PIN_ENA, duty);
#else
  ledcWrite(PWM_CHANNEL, duty);
#endif
#endif
}

// ---------- Bang tai ----------
void conveyorRun(int speed) {
#if ENABLE_CONVEYOR
  digitalWrite(PIN_IN1, HIGH);
  digitalWrite(PIN_IN2, LOW);
  pwmWrite(speed);
#endif
}

void conveyorStop() {
#if ENABLE_CONVEYOR
  pwmWrite(0);
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, LOW);
#endif
}

// ---------- Den thap ----------
void setLight(int pin, bool on) {
#if ENABLE_TOWER_LIGHT
  digitalWrite(pin, (RELAY_ACTIVE_LOW ? !on : on) ? HIGH : LOW);
#endif
}

void setLights(bool red, bool yellow, bool green) {
  setLight(PIN_RELAY_RED, red);
  setLight(PIN_RELAY_YELLOW, yellow);
  setLight(PIN_RELAY_GREEN, green);
}

// ---------- Ap dung dau ra theo trang thai ----------
void applyOutputs(char s) {
  switch (s) {
    case 'S':
      conveyorRun(SPEED_RUN);
      setLights(false, false, true);
      break;
    case 'W':
      conveyorRun(SPEED_SLOW);
      setLights(false, true, false);
      break;
    default:  // 'D'
      conveyorStop();
      setLights(true, false, false);
      break;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_STATUS_LED, OUTPUT);

#if ENABLE_CONVEYOR
  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
  pinMode(PIN_ENA, OUTPUT);
#endif
  pwmBegin();

#if ENABLE_TOWER_LIGHT
  pinMode(PIN_RELAY_RED, OUTPUT);
  pinMode(PIN_RELAY_YELLOW, OUTPUT);
  pinMode(PIN_RELAY_GREEN, OUTPUT);
#endif

  state = 'D';
  applyOutputs(state);
  lastApplied = state;
  lastRx = millis();
  Serial.println("READY");
}

void loop() {
  // 1. Doc lenh tu laptop
  while (Serial.available()) {
    char c = Serial.read();
    if (c == 'S' || c == 'W' || c == 'D') {
      state = c;
      lastRx = millis();
      timedOut = false;
    }
  }

  // 2. Mat tin hieu -> ve trang thai nguy hiem
  if (millis() - lastRx > TIMEOUT_MS) {
    state = 'D';
    if (!timedOut) {
      timedOut = true;
      Serial.println("TIMEOUT");
    }
  }

  // 3. Chi cap nhat dau ra khi trang thai doi
  if (state != lastApplied) {
    applyOutputs(state);
    lastApplied = state;
    Serial.print("STATE:");
    Serial.println(state);
  }

  // 4. LED onboard de kiem tra
  if (state == 'S')      digitalWrite(PIN_STATUS_LED, LOW);
  else if (state == 'W') digitalWrite(PIN_STATUS_LED, (millis() / 500) % 2);
  else                   digitalWrite(PIN_STATUS_LED, HIGH);
}