// Time-based one-time codes (RFC 6238, SHA-1, 30 s, 6 digits). Secrets are stored encrypted with a key derived from PEPPER.
const enc = new TextEncoder(), A = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
export const newSecret = () => { const b = crypto.getRandomValues(new Uint8Array(20)); let bits = '', o = ''; for (const x of b) bits += x.toString(2).padStart(8, '0'); for (let i = 0; i < 160; i += 5) o += A[parseInt(bits.slice(i, i + 5), 2)]; return o; };
const bytes = (s) => { let bits = ''; for (const c of s) bits += A.indexOf(c).toString(2).padStart(5, '0'); return Uint8Array.from(bits.match(/.{8}/g), (x) => parseInt(x, 2)); };
export async function codeAt(secret, step) {
  const k = await crypto.subtle.importKey('raw', bytes(secret), { name: 'HMAC', hash: 'SHA-1' }, false, ['sign']), m = new DataView(new ArrayBuffer(8)); m.setUint32(0, Math.floor(step / 2 ** 32)); m.setUint32(4, step >>> 0);
  const h = new Uint8Array(await crypto.subtle.sign('HMAC', k, m.buffer)), o = h[19] & 15; return String((((h[o] & 127) << 24) | (h[o + 1] << 16) | (h[o + 2] << 8) | h[o + 3]) % 1e6).padStart(6, '0');
}
// Returns the matching time step, or 0. A step at or before `last` is refused, so a code works once.
export async function checkCode(secret, code, last, now) { const s = Math.floor(now / 3e4); let hit = 0; for (const x of [s - 1, s, s + 1]) if ((await codeAt(secret, x)) === code && x > last) hit = x; return hit; }
const key = async (pepper) => crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', enc.encode('mfa:' + pepper)), 'AES-GCM', false, ['encrypt', 'decrypt']);
const b64 = (u) => btoa(String.fromCharCode(...u)), un = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
export async function seal(text, pepper) { const iv = crypto.getRandomValues(new Uint8Array(12)); return b64(iv) + '.' + b64(new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await key(pepper), enc.encode(text)))); }
export async function open(s, pepper) { const [iv, d] = s.split('.').map(un); return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv }, await key(pepper), d)); }
export const recoveryCodes = () => Array.from({ length: 8 }, () => { const h = [...crypto.getRandomValues(new Uint8Array(8))].map((x) => A[x & 31]).join('').toLowerCase(); return `${h.slice(0, 4)}-${h.slice(4)}`; });
