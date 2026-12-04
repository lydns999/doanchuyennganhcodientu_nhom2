// pins.h - Chan ESP32 va cac lua chon cau hinh. Doi day thi chi sua file nay.
// Mach: ESP32 -> L298N #1 (dong co + solenoid), L298N #2 (3 den + coi), 2 cam bien NPN, nut dung khan.
#pragma once

// ---- Cam bien (NPN 24V, ON = keo ve 0V) ----
// Cam bien cua ban co dien tro keo len ben trong: luc khong co vat dau ra ~22V, co vat ~0V (muc THAP = co vat).
// Dau ra 22V KHONG duoc noi thang vao ESP32: dung cau chia ap 68k (tu day den) + 10k (xuong GND), xem docs/so_do_dau_noi.md.
// Sau cau chia ap thi chan ESP32 dung INPUT (khong keo len trong). Cam bien NPN open-collector tran (khong keo len)
// noi thang duoc thi doi thanh INPUT_PULLUP.
#ifndef SENSOR_PIN_MODE
#define SENSOR_PIN_MODE INPUT
#endif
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

// ---- Lua chon cau hinh ----
// CAM_REQUIRED: 1 = chi cho chay khi camera bao AN TOAN (S) lien tuc.
//               0 = chua noi camera, thu tren ban: den vang nhap nhay cham de nhac. Neu camera da gui
//                   D thi van dung. KHI NOI CAMERA THAT PHAI DAT = 1.
#ifndef CAM_REQUIRED
#define CAM_REQUIRED 0
#endif
// USE_WIFI: 1 = gui ban tin len may chu qua Wi-Fi (can config.h). 0 = chi gui qua cap USB.
//           Dung dung 1 duong de khong dem trung: Wi-Fi thi chay "python server.py", USB thi "--serial COMx".
#ifndef USE_WIFI
#define USE_WIFI 1
#endif
