# Hardware Requirements

## Core Components

- **ESP32-CAM (AI-Thinker module)** — use a board with the OV2640 2MP camera. Confirm that the module pins and camera connector match the selected board before purchasing or wiring.
- **Programming interface** — either the ESP32-CAM-MB programmer base or an FTDI FT232RL USB-to-TTL adapter (5 V tolerant recommended, with voltage selection set to 3.3 V for ESP32-CAM signals). The ESP32-CAM should not be powered directly from an FTDI 5 V rail unless the board and supply are confirmed to support it.
- **5 V regulated power supply** — 2 A minimum, with sufficient surge capacity for camera initialization and Wi-Fi operation. A local decoupling capacitor near the ESP32-CAM is recommended.
- **USB data cable** — Micro-USB or Type-C, depending on the programmer adapter. Use a data cable rather than a charge-only cable.
- **OLED screen** — an I²C 0.96-inch or similarly sized display is recommended; verify the controller (for example, SSD1306), voltage (usually 3.3 V or 5 V), and address (commonly 0x3C or 0x3D) against the firmware.

## Indicators and Audio

- **Green LED (5 mm)** — status indicator. Add an appropriate series resistor and confirm the LED’s forward voltage and forward current.
- **Red LED (5 mm)** — warning/error indicator. Add an appropriate series resistor and confirm the LED’s forward voltage and forward current.
- **Resistors** — 2 × 220 Ω (one for each LED) or a value calculated for the selected supply voltage and LED characteristics.
- **Active buzzer** — 3.3 V to 5 V rated. Use an active (self-oscillating) buzzer rather than a passive piezo if the firmware only provides an on/off output.

## Supporting Parts

- **Mini solderless breadboard** — for initial assembly and testing.
- **Jumper wires** — female-to-female for module/programmer connections and male-to-female for breadboard connections; include a small assortment of male-to-male wires as useful.
- **Electrolytic capacitor (optional)** — 100 µF to 470 µF, rated at least 10 V, installed close to the ESP32-CAM power input with correct polarity to reduce supply dips.
- **Small ceramic capacitors (recommended)** — 100 nF across the 5 V/3.3 V supply near the module and OLED, where practical.
- **Current limiting for GPIO outputs** — suitable resistors for LEDs and an external transistor or driver if a buzzer, speaker, or OLED power load exceeds ESP32 GPIO limits.

## Assembly Notes

- ESP32-CAM and the selected OLED/FTDI adapter use 3.3 V logic unless their documentation states otherwise; do not apply 5 V directly to ESP32 GPIO pins.
- Connect grounds of the ESP32-CAM, programmer, OLED, buzzer/indicator circuitry, and power supply together.
- Keep camera and antenna areas clear of large metal objects and avoid routing high-current buzzer or supply wires unnecessarily close to the antenna.
- Verify GPIO assignments and ensure that connected peripherals do not conflict with ESP32-CAM pins used by the camera or boot/flash circuit.
- Keep an external 5 V supply or a USB programmer capable of the required current available; the ESP32-CAM can brown out under Wi-Fi and camera load.
