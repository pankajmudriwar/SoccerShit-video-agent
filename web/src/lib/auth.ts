export const SESSION_COOKIE_NAME = "reelshort_session";
const SESSION_TTL_SECONDS = 60 * 60 * 24 * 30; // 30 days

function getSigningSecret(): string {
  const secret =
    process.env.SESSION_SECRET ||
    `${process.env.APP_ACCESS_PIN || "dev-pin"}::${process.env.SUPABASE_SERVICE_ROLE_KEY || "local-fallback"}`;
  return secret;
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function fromBase64Url(str: string): Uint8Array {
  const pad = str.length % 4 === 0 ? "" : "=".repeat(4 - (str.length % 4));
  const b64 = str.replace(/-/g, "+").replace(/_/g, "/") + pad;
  const binary = atob(b64);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    out[i] = binary.charCodeAt(i);
  }
  return out;
}

async function importHmacKey(secret: string): Promise<CryptoKey> {
  const enc = new TextEncoder();
  return crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"]
  );
}

export function constantTimeEqual(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const bufA = enc.encode(a);
  const bufB = enc.encode(b);
  const maxLen = Math.max(bufA.length, bufB.length);
  let diff = bufA.length ^ bufB.length;
  for (let i = 0; i < maxLen; i += 1) {
    diff |= (bufA[i] ?? 0) ^ (bufB[i] ?? 0);
  }
  return diff === 0;
}

export async function createSignedToken(payloadObj: Record<string, unknown>): Promise<string> {
  const enc = new TextEncoder();
  const payloadStr = JSON.stringify(payloadObj);
  const payloadB64 = toBase64Url(enc.encode(payloadStr));
  const key = await importHmacKey(getSigningSecret());
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(payloadB64));
  return `${payloadB64}.${toBase64Url(new Uint8Array(sig))}`;
}

export async function verifySignedToken<T extends Record<string, unknown>>(
  token: string | undefined | null
): Promise<T | null> {
  if (!token || !token.includes(".")) return null;
  const [payloadB64, sigB64] = token.split(".", 2);
  if (!payloadB64 || !sigB64) return null;
  try {
    const enc = new TextEncoder();
    const key = await importHmacKey(getSigningSecret());
    const sigBytes = fromBase64Url(sigB64);
    const sigBuffer = sigBytes.buffer.slice(
      sigBytes.byteOffset,
      sigBytes.byteOffset + sigBytes.byteLength
    ) as ArrayBuffer;
    const ok = await crypto.subtle.verify(
      "HMAC",
      key,
      sigBuffer,
      enc.encode(payloadB64)
    );
    if (!ok) return null;
    const jsonStr = new TextDecoder().decode(fromBase64Url(payloadB64));
    const parsed = JSON.parse(jsonStr) as T & { exp?: number };
    if (typeof parsed.exp === "number" && Date.now() / 1000 > parsed.exp) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export async function createSessionCookieValue(): Promise<string> {
  const exp = Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS;
  return createSignedToken({ role: "studio_owner", exp });
}

export function verifyAccessPin(submittedPin: string): boolean {
  const expectedPin = process.env.APP_ACCESS_PIN || "";
  if (!expectedPin) {
    throw new Error("APP_ACCESS_PIN is not configured on the server.");
  }
  return constantTimeEqual(submittedPin.trim(), expectedPin.trim());
}
