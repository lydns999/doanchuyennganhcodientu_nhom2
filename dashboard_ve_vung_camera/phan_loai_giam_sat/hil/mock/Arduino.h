// Gia lap toi thieu API Arduino de bien dich firmware .ino tren may tinh (khong can ESP32)
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#define LOW 0
#define HIGH 1
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
uint32_t millis();
int digitalRead(int pin);
void digitalWrite(int pin, int v);
void pinMode(int pin, int mode);
struct SerialMock {
  void begin(long) {}
  void println(const char* s);
  int available();
  int read();
};
extern SerialMock Serial;
