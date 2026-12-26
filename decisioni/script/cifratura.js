// ---------- end-to-end encryption: the browser's Web Crypto when there is one (https, this PC, saved file), otherwise
// the same AES-256-GCM and PBKDF2-SHA256 in JavaScript (noble-cifratura.js). On the home network the page arrives over
// http and the browser does not give crypto.subtle: with this fallback it works all the same, always encrypted.
// A key is { native: CryptoKey } or { raw: Uint8Array(32) }.
const NATIVE_CRYPTO = Boolean(globalThis.crypto?.subtle);
const GIRI_MIN = 600000, GIRI_MAX = 10000000;  // like decision_client.py: /e2e/info arrives in clear, the tunnel can change it
async function deriveKey(password, info, useJs = !NATIVE_CRYPTO) {
  if (!Number.isInteger(info.iterations) || info.iterations < GIRI_MIN || info.iterations > GIRI_MAX) {
    throw new Error(t("The server asks for {n} rounds for the key, below the safe minimum ({min}) or too many: someone in " +
                      "between may have changed the response. Nothing is sent.", { n: info.iterations, min: GIRI_MIN }));
  }
  if (!useJs) {
    const base = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveKey"]);
    return { native: await crypto.subtle.deriveKey(
      { name: "PBKDF2", salt: b64ToBytes(info.salt), iterations: info.iterations, hash: "SHA-256" },
      base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]) };
  }
  // asyncTick: now and then it lets the page breathe (on a phone it takes a few seconds)
  const raw = await nobleCifratura.pbkdf2Async(nobleCifratura.sha256, enc.encode(password), b64ToBytes(info.salt),
                                               { c: info.iterations, dkLen: 32, asyncTick: 20 });
  return { raw };
}
async function sealBytes(key, iv, data, aad) {
  if (key.native) return new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: aad }, key.native, data));
  return nobleCifratura.gcm(key.raw, iv, aad).encrypt(data);
}
async function openBytes(key, iv, data, aad) {
  // altered data or wrong key: an exception, like the Web Crypto
  if (key.native) return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv, additionalData: aad }, key.native, data));
  return nobleCifratura.gcm(key.raw, iv, aad).decrypt(data);
}
