const enc = new TextEncoder();
const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
export const id = () => crypto.randomUUID();
export const token = () => hex(crypto.getRandomValues(new Uint8Array(32)));
export const sha = async (s) => hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
// PBKDF2-SHA512, 3 chained rounds of 100,000 (the Workers per-call ceiling), then an HMAC with a server-side secret.
export async function hashPw(pw, salt, pepper) {
  if (!pepper || pepper.length < 32) throw new Error('PEPPER is not configured');
  let bits = enc.encode(pw.normalize('NFKC'));
  for (let i = 0; i < 3; i++) { const k = await crypto.subtle.importKey('raw', bits, 'PBKDF2', false, ['deriveBits']); bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-512', salt: enc.encode(`${salt}:${i}`), iterations: 100000 }, k, 512); }
  const h = await crypto.subtle.importKey('raw', enc.encode(pepper), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return hex(await crypto.subtle.sign('HMAC', h, bits));
}
export const same = (a, b) => { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; };
export const pwProblem = (pw, email = '') => typeof pw !== 'string' || pw.length < 12 ? 'Use at least 12 characters.' : pw.length > 200 ? 'Use 200 characters or fewer.' : new Set(pw).size < 5 || /^(password|baseline|strength|qwerty|123456)/i.test(pw) || pw.toLowerCase().includes(email.split('@')[0].toLowerCase()) ? 'Choose something harder to guess, such as four unrelated words.' : null;
export const COOKIE = '__Host-bs';
export const setCookie = (t, age) => `${COOKIE}=${t}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${age}`;
export const readCookie = (req) => (req.headers.get('cookie') || '').split(/;\s*/).find((c) => c.startsWith(COOKIE + '='))?.slice(COOKIE.length + 1);
