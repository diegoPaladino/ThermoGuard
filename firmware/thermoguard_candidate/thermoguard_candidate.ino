/* ThermoGuard TG1 ESP32 candidate, UNCOMMISSIONED and NON-ACTUATING.
 * Newly authored protocol implementation; no historical source is embedded.
 * Board, GPIO, relay polarity and physical safety parameters are UNASSIGNED.
 * No pinMode/digitalWrite, relay driver or hardware-enable switch exists.
 * Not compiled for or validated on a physical board; DO NOT FLASH in this increment.
 */
#include <Arduino.h>
#include <esp_system.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static const size_t FRAME_LIMIT = 127;
static const uint32_t CANDIDATE_WATCHDOG_MS = 3000; // software lease, NOT accepted safety value
static const uint32_t MAX_SEQUENCE = 2147483647UL;
static char line[FRAME_LIMIT + 1], session[17] = "", bootId[17];
static size_t used = 0;
static bool discardLine = false, ready = false;
static uint32_t lastActivity = 0, sequence = 0;
static char logicalCommand[4] = "ON", lastKind[5] = "";

static bool token(const char *s) {
  if (strlen(s) != 16) return false;
  for (size_t i = 0; i < 16; ++i)
    if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'A' && s[i] <= 'F'))) return false;
  return true;
}

static bool number(const char *s, uint32_t &value) {
  size_t n = strlen(s);
  if (n == 0 || n > 10 || s[0] < '1' || s[0] > '9') return false;
  uint64_t wide = 0;
  for (size_t i = 0; i < n; ++i) {
    if (s[i] < '0' || s[i] > '9') return false;
    wide = wide * 10 + (s[i] - '0');
  }
  if (wide > MAX_SEQUENCE) return false;
  value = (uint32_t)wide;
  return true;
}

static void send(const char *kind, const char *tail = "") {
  char output[FRAME_LIMIT + 2];
  int n = snprintf(output, sizeof(output), "TG1 %s %s %s%s%s\n", kind, session, bootId,
                   tail[0] ? " " : "", tail);
  // Drop rather than block or queue when UART/USB cannot accept the complete reply.
  // Host timeout then requires fresh reconciliation. No partial reply is intentional.
  if (n > 0 && n <= (int)FRAME_LIMIT + 1 && Serial.availableForWrite() >= n)
    Serial.write((const uint8_t *)output, (size_t)n);
}

static void expire() {
  if (ready && (uint32_t)(millis() - lastActivity) >= CANDIDATE_WATCHDOG_MS) {
    send("FAULT", "WATCHDOG");
    ready = false;
    session[0] = '\0';
    strcpy(logicalCommand, "ON"); // logical demand only; physical state is UNKNOWN
  }
}

static void processLine() {
  // Strict single-space tokenization: empty tokens, extra fields and trailing spaces rejected.
  char *p[7];
  size_t count = 1;
  p[0] = line;
  for (size_t i = 0; i < used; ++i) {
    if (line[i] == ' ') {
      if (i == 0 || line[i - 1] == '\0' || i + 1 == used || count == 7) return;
      line[i] = '\0';
      p[count++] = &line[i + 1];
    }
  }
  if (count < 3 || strcmp(p[0], "TG1") || !token(p[2])) return;
  if (!strcmp(p[1], "HELLO") && count == 3) {
    strcpy(session, p[2]);
    ready = false;
    sequence = 0;
    lastKind[0] = '\0';
    strcpy(logicalCommand, "ON");
    send("ID", "TGESP32-CANDIDATE UNCOMMISSIONED");
    return;
  }
  if (count < 4 || !token(p[3]) || strcmp(p[2], session) || strcmp(p[3], bootId)) return;
  if (!strcmp(p[1], "SYNC") && count == 4 && !ready) {
    ready = true;
    lastActivity = millis();
    send("READY");
    return;
  }
  bool set = !strcmp(p[1], "SET") && count == 6;
  bool ping = !strcmp(p[1], "PING") && count == 5;
  uint32_t incoming;
  if ((!set && !ping) || !ready || !number(p[4], incoming)) return;
  if (set && strcmp(p[5], "ON") && strcmp(p[5], "OFF")) return;
  char tail[24];
  if (incoming <= sequence) {
    if (set && incoming == sequence && !strcmp(lastKind, "SET") && !strcmp(p[5], logicalCommand)) {
      snprintf(tail, sizeof(tail), "%lu %s", (unsigned long)sequence, logicalCommand);
      send("ACK", tail); // duplicate ACK does not renew watchdog
    }
    return;
  }
  sequence = incoming;
  lastActivity = millis();
  strcpy(lastKind, set ? "SET" : "PING");
  if (set) {
    strcpy(logicalCommand, p[5]);
    snprintf(tail, sizeof(tail), "%lu %s", (unsigned long)sequence, logicalCommand);
    send("ACK", tail);
  } else {
    snprintf(tail, sizeof(tail), "%lu", (unsigned long)sequence);
    send("PONG", tail);
  }
}

void setup() {
  snprintf(bootId, sizeof(bootId), "%08lX%08lX", (unsigned long)esp_random(), (unsigned long)esp_random());
  Serial.begin(9600); // candidate wire speed; no deployed-board compatibility claim
}

void loop() {
  expire();
  unsigned int budget = 256;
  while (budget-- && Serial.available() > 0) {
    expire();
    int c = Serial.read();
    if (c < 0) break;
    if (c == '\n') {
      if (!discardLine) {
        line[used] = '\0';
        processLine();
      }
      used = 0;
      discardLine = false;
    } else if (!discardLine) {
      if (c < 32 || c > 126 || used >= FRAME_LIMIT) {
        used = 0;
        discardLine = true;
      } else line[used++] = (char)c;
    }
  }
}
