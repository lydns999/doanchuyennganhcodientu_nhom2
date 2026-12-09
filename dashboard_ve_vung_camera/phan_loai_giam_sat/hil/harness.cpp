// Chay firmware that (file .ino) trong thoi gian ao 1 ms/buoc, doc kich ban tin hieu tu file.
// Dinh dang kich ban: moi dong "t_ms,pin,muc" (muc 0/1) hoac "t_ms,SER,noi_dung_gui_vao_serial"
#include "Arduino.h"
#include <vector>
#include <string>
#include <fstream>
#include <sstream>
#include <algorithm>
#include <map>
void setup();
void loop();
static uint32_t g_now = 0;
static std::map<int,int> g_pin;
static std::string g_in;
SerialMock Serial;
uint32_t millis() { return g_now; }
int digitalRead(int p) { auto it = g_pin.find(p); return it == g_pin.end() ? HIGH : it->second; }
void digitalWrite(int p, int v) { printf("#PIN,%d,%d,%u\n", p, v, g_now); }
void pinMode(int, int) {}
void SerialMock::println(const char* s) { printf("%s\n", s); }
int SerialMock::available() { return (int)g_in.size(); }
int SerialMock::read() { int c = (unsigned char)g_in[0]; g_in.erase(0, 1); return c; }
struct Ev { uint32_t t; int pin; int lvl; std::string txt; };
int main(int argc, char** argv) {
  if (argc < 3) { fprintf(stderr, "dung: harness kich_ban.csv tong_ms\n"); return 1; }
  std::ifstream f(argv[1]); std::string line; std::vector<Ev> ev;
  while (std::getline(f, line)) {
    if (line.empty()) continue;
    std::stringstream ss(line); std::string a, b, c;
    std::getline(ss, a, ','); std::getline(ss, b, ','); std::getline(ss, c);
    Ev e; e.t = (uint32_t)atol(a.c_str());
    if (b == "SER") { e.pin = -1; e.lvl = 0; e.txt = c + "\n"; } else { e.pin = atoi(b.c_str()); e.lvl = atoi(c.c_str()); }
    ev.push_back(e);
  }
  std::stable_sort(ev.begin(), ev.end(), [](const Ev& x, const Ev& y) { return x.t < y.t; });
  uint32_t total = (uint32_t)atol(argv[2]); size_t k = 0;
  setup();
  for (g_now = 0; g_now <= total; ++g_now) {
    while (k < ev.size() && ev[k].t <= g_now) {
      if (ev[k].pin >= 0) g_pin[ev[k].pin] = ev[k].lvl; else g_in += ev[k].txt;
      ++k;
    }
    loop();
  }
  return 0;
}
