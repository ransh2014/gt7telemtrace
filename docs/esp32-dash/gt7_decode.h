// gt7_decode.h -- decrypt a GT7 telemetry datagram and read the few fields a dash needs. No libraries.
// Same scheme as src/gt7telem/core/udp.py (_decrypt). Header-only so it also compiles on a PC for testing.
#pragma once
#include <stdint.h>
#include <string.h>

namespace gt7 {

static inline uint32_t rotl(uint32_t v, int c) { return (v << c) | (v >> (32 - c)); }
static inline uint32_t le32(const uint8_t *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t)p[3] << 24); }

// One 64-byte Salsa20 keystream block (20 rounds), key = 32 bytes, nonce = 8 bytes, block counter = ctr.
static void salsa_block(const uint8_t key[32], const uint8_t nonce[8], uint64_t ctr, uint8_t out[64]) {
  uint32_t in[16], x[16];
  in[0] = 0x61707865; in[5] = 0x3320646e; in[10] = 0x79622d32; in[15] = 0x6b206574;   // "expand 32-byte k"
  for (int i = 0; i < 4; i++) { in[1 + i] = le32(key + 4 * i); in[11 + i] = le32(key + 16 + 4 * i); }
  in[6] = le32(nonce); in[7] = le32(nonce + 4);
  in[8] = (uint32_t)ctr; in[9] = (uint32_t)(ctr >> 32);
  memcpy(x, in, sizeof x);
#define QR(a, b, c, d) x[b] ^= rotl(x[a] + x[d], 7); x[c] ^= rotl(x[b] + x[a], 9); \
                       x[d] ^= rotl(x[c] + x[b], 13); x[a] ^= rotl(x[d] + x[c], 18);
  for (int r = 0; r < 10; r++) {
    QR(0, 4, 8, 12) QR(5, 9, 13, 1) QR(10, 14, 2, 6) QR(15, 3, 7, 11)      // columns
    QR(0, 1, 2, 3) QR(5, 6, 7, 4) QR(10, 11, 8, 9) QR(15, 12, 13, 14)      // rows
  }
#undef QR
  for (int i = 0; i < 16; i++) { uint32_t v = x[i] + in[i]; out[4 * i] = v; out[4 * i + 1] = v >> 8; out[4 * i + 2] = v >> 16; out[4 * i + 3] = v >> 24; }
}

// Decrypts the first `want` bytes (<= len) in place. Returns false when the packet is too short or the magic is wrong.
static bool decrypt(uint8_t *d, int len, int want = 0x98) {
  static const uint8_t KEY[32] = {'S','i','m','u','l','a','t','o','r',' ','I','n','t','e','r','f','a','c','e',' ','P','a','c','k','e','t',' ','G','T','7',' ','v'};
  if (len < 0x44) return false;
  if (want > len) want = len;
  uint32_t seed = le32(d + 0x40);
  uint32_t xorc = (len == 344) ? 0x55FABB4F : (len == 296) ? 0xDEADBEAF : 0xDEADBEEF;
  uint32_t iv2 = seed ^ xorc;
  uint8_t nonce[8] = {(uint8_t)iv2, (uint8_t)(iv2 >> 8), (uint8_t)(iv2 >> 16), (uint8_t)(iv2 >> 24),
                      (uint8_t)seed, (uint8_t)(seed >> 8), (uint8_t)(seed >> 16), (uint8_t)(seed >> 24)};
  uint8_t ks[64];
  for (int blk = 0; blk * 64 < want; blk++) {
    salsa_block(KEY, nonce, blk, ks);
    for (int i = 0; i < 64 && blk * 64 + i < want; i++) d[blk * 64 + i] ^= ks[i];
  }
  return le32(d) == 0x47375330;      // "0S7G" little-endian
}

static inline float f32(const uint8_t *d, int o) { float v; memcpy(&v, d + o, 4); return v; }

struct Dash { float speed_kmh, rpm, fuel; int gear; };

static Dash read(const uint8_t *d) {
  Dash r;
  r.rpm = f32(d, 0x3C);
  r.fuel = f32(d, 0x44);
  r.speed_kmh = f32(d, 0x4C) * 3.6f;
  r.gear = d[0x90] & 0x0F;
  return r;
}

}  // namespace gt7
