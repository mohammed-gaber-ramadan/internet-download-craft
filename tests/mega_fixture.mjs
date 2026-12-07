// Independent Node/OpenSSL fixture producer for the native MEGA protocol tests.
import { createCipheriv, createHash } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
const dir = process.argv[2];
mkdirSync(dir, { recursive: true });
const key = Buffer.from('00112233445566778899aabbccddeeff', 'hex');
const nonce = Buffer.from('0123456789abcdef', 'hex');
const encrypt = (mode, data, iv) => {
  const c = createCipheriv(mode, key, iv); c.setAutoPadding(false);
  return Buffer.concat([c.update(data), c.final()]);
};
for (const size of [0, 1, 16, 131071, 131072, 131073, 6000001]) {
  const plain = Buffer.alloc(size);
  for (let i = 0; i < size; i++) plain[i] = (i * 17 + (i >>> 8)) % 256;
  let mac = Buffer.alloc(16), pos = 0, chunk = 1;
  while (pos < size) {
    const n = Math.min(size - pos, Math.min(chunk++, 8) * 131072);
    const padded = Buffer.alloc(Math.ceil(n / 16) * 16);
    plain.copy(padded, 0, pos, pos + n);
    const cm = encrypt('aes-128-cbc', padded, Buffer.concat([nonce, nonce])).subarray(-16);
    for (let j = 0; j < 16; j++) mac[j] ^= cm[j];
    mac = encrypt('aes-128-ecb', mac, null); pos += n;
  }
  const metaMac = Buffer.alloc(8);
  for (let j = 0; j < 4; j++) { metaMac[j] = mac[j] ^ mac[j+4]; metaMac[j+4] = mac[j+8] ^ mac[j+12]; }
  const fullKey = Buffer.concat([Buffer.alloc(16), nonce, metaMac]);
  for (let j = 0; j < 16; j++) fullKey[j] = key[j] ^ fullKey[j+16];
  const attrs = Buffer.from('MEGA' + JSON.stringify({ n: 'اختبار-' + size + '.zip' }));
  const paddedAttrs = Buffer.alloc(Math.ceil(attrs.length / 16) * 16); attrs.copy(paddedAttrs);
  writeFileSync(`${dir}/${size}.bin`, encrypt('aes-128-ctr', plain, Buffer.concat([nonce, Buffer.alloc(8)])));
  writeFileSync(`${dir}/${size}.json`, JSON.stringify({key:fullKey.toString('base64url'),
    at:encrypt('aes-128-cbc', paddedAttrs, Buffer.alloc(16)).toString('base64url'),
    sha:createHash('sha256').update(plain).digest('hex'), size }));
}
console.log('Generated independent MEGA fixtures including block/chunk boundaries and multi-chunk files');
