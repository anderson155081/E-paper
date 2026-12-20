#include "netclient.h"
#include <ESPmDNS.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include "ca_certs.h"
#include "epd13in3e.h"
#include "secrets.h"

#define FW_VERSION "0.2.0"

static String base_url;
static uint8_t* scratch = nullptr;  // download target; copied to the caller's buffer only when complete
static const bool kTls = String(SERVER_URL).startsWith("https://");
static WiFiClient plain;
static WiFiClientSecure secure;

static WiFiClient& transport() { return kTls ? (WiFiClient&)secure : plain; }

// SERVER_URL without a trailing slash; for http://<name>.local[:port] the name is resolved via mDNS
// (the ESP32's resolver doesn't do .local), https URLs are used as-is.
static String resolve_base() {
  String url = SERVER_URL;
  while (url.endsWith("/")) url.remove(url.length() - 1);
  if (kTls) return url;
  int host_start = url.indexOf("://") + 3;
  int host_end = url.indexOf(':', host_start);
  if (host_end < 0) host_end = url.indexOf('/', host_start);
  if (host_end < 0) host_end = url.length();
  String host = url.substring(host_start, host_end);
  if (!host.endsWith(".local")) return url;
  for (int i = 0; i < 3; i++) {
    IPAddress ip = MDNS.queryHost(host.substring(0, host.length() - 6), 2000);
    if (ip != IPAddress()) return url.substring(0, host_start) + ip.toString() + url.substring(host_end);
  }
  Serial.printf("mdns: could not resolve %s\n", host.c_str());
  return url;
}

static void begin(HTTPClient& http, const String& path) {
  http.begin(transport(), base_url + path);
  http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);
}

void net_begin() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < 20000) delay(250);
  Serial.printf("wifi: %s ip=%s rssi=%d\n", WiFi.status() == WL_CONNECTED ? "connected" : "FAILED",
                WiFi.localIP().toString().c_str(), WiFi.RSSI());
  delay(1000);  // first requests right after association often time out
  MDNS.begin("elec-paper");
  if (kTls) secure.setCACert(LE_ROOT_CAS);
  if (!scratch) scratch = (uint8_t*)ps_malloc(EPD_FRAME_BYTES);
}

bool net_ensure() {
  if (WiFi.status() == WL_CONNECTED) {
    if (base_url.isEmpty()) base_url = resolve_base();
    return true;
  }
  WiFi.reconnect();
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < 10000) delay(250);
  base_url = "";
  return WiFi.status() == WL_CONNECTED && net_ensure();
}

FetchResult fetch_frame(uint8_t* buf, char* hash_inout, uint32_t* next_poll_s) {
  if (!net_ensure() || !scratch) return FetchResult::Error;
  HTTPClient http;
  http.setTimeout(15000);
  const char* keys[] = {"X-Frame-Hash", "X-Next-Poll"};
  http.collectHeaders(keys, 2);
  begin(http, String("/api/device/frame?have=") + hash_inout);
  uint32_t t = millis();
  int code = http.GET();
  if (http.hasHeader("X-Next-Poll")) *next_poll_s = http.header("X-Next-Poll").toInt();
  if (code == 304 || code == 204) { http.end(); return FetchResult::Unchanged; }
  if (code == 401) {
    Serial.println("frame: 裝置金鑰錯誤（401），請檢查 secrets.h 的 DEVICE_TOKEN；5 分鐘後重試");
    http.end();
    return FetchResult::Unauthorized;
  }
  if (code != 200) {
    Serial.printf("frame: http %d\n", code);
    http.end();
    base_url = "";  // re-resolve next time (Mac may have a new IP)
    return FetchResult::Error;
  }
  String hash = http.header("X-Frame-Hash");
  WiFiClient* s = http.getStreamPtr();
  size_t got = 0;
  uint32_t last = millis();
  while (got < EPD_FRAME_BYTES && http.connected() && millis() - last < 10000) {
    size_t avail = s->available();
    if (avail) {
      got += s->readBytes(scratch + got, min(avail, EPD_FRAME_BYTES - got));
      last = millis();
    } else {
      delay(2);
    }
  }
  http.end();
  if (got != EPD_FRAME_BYTES || hash.length() != 16) {
    Serial.printf("frame: short read %u/%u bytes, keeping old picture\n", (unsigned)got, (unsigned)EPD_FRAME_BYTES);
    return FetchResult::Error;
  }
  memcpy(buf, scratch, EPD_FRAME_BYTES);
  strncpy(hash_inout, hash.c_str(), 16);
  hash_inout[16] = 0;
  Serial.printf("frame: 200 %u bytes in %lu ms hash=%s\n", (unsigned)got, millis() - t, hash_inout);
  return FetchResult::NewFrame;
}

// The server answers a button press only after the new page is rendered (may take several
// seconds), so the board's very next fetch gets the new frame instead of a stale 304.
static void post_json(const char* path, const String& body, uint16_t timeout_ms = 5000) {
  if (!net_ensure()) return;
  HTTPClient http;
  http.setTimeout(timeout_ms);
  begin(http, path);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(body);
  if (code != 204) Serial.printf("post %s: http %d\n", path, code);
  http.end();
}

static const char* reset_reason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "poweron";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_WDT: case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: return "watchdog";
    default: return "other";
  }
}

void post_status(uint32_t last_refresh_ms) {
  post_json("/api/device/status", String("{\"fw\":\"") + FW_VERSION + "\",\"rssi\":" + WiFi.RSSI() +
            ",\"last_refresh_ms\":" + last_refresh_ms + ",\"reset_reason\":\"" + reset_reason() + "\"}");
}

void post_button(const char* name) {
  post_json("/api/device/button", String("{\"button\":\"") + name + "\"}", 60000);
}
