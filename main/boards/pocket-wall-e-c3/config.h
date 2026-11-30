#ifndef POCKET_WALL_E_C3_CONFIG_H
#define POCKET_WALL_E_C3_CONFIG_H

#include <driver/gpio.h>

#define AUDIO_INPUT_SAMPLE_RATE 24000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

// Shared-clock full-duplex I2S: INMP441 + MAX98357A.
#define AUDIO_I2S_GPIO_BCLK GPIO_NUM_2
#define AUDIO_I2S_GPIO_WS GPIO_NUM_1
#define AUDIO_I2S_GPIO_DOUT GPIO_NUM_3
#define AUDIO_I2S_GPIO_DIN GPIO_NUM_8

#define DISPLAY_SDA_PIN GPIO_NUM_21
#define DISPLAY_SCL_PIN GPIO_NUM_20
#define DISPLAY_WIDTH 128
#define DISPLAY_HEIGHT 64
#define DISPLAY_MIRROR_X false
#define DISPLAY_MIRROR_Y false

#define ACTION_BUTTON_GPIO GPIO_NUM_10

// Modul sensor sentuh TTP223 (output HIGH saat disentuh). VCC 3.3V, GND, SIG -> GPIO4.
#define TOUCH_SENSOR_GPIO GPIO_NUM_4
#define TOUCH_SENSOR_ACTIVE_HIGH true
// Kalimat yang dikirim ke AI saat sensor disentuh (AI akan membalas sapaan lalu mendengarkan)
#define TOUCH_GREETING_TEXT "Hi"
// Jeda minimum antar-sentuhan (ms) agar perangkat tidak kebanjiran perintah
#define TOUCH_COOLDOWN_MS 2000

#endif  // POCKET_WALL_E_C3_CONFIG_H
