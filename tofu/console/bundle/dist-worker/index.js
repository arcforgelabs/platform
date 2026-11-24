var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });
var __export = (target, all) => {
  for (var name in all)
    __defProp(target, name, { get: all[name], enumerable: true });
};

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/buffer_utils.js
var encoder = new TextEncoder();
var decoder = new TextDecoder();
var strictDecoder = new TextDecoder("utf-8", { fatal: true });
var UINT32_RANGE = 2 ** 32;
function concat(...buffers) {
  const size = buffers.reduce((acc, { length }) => acc + length, 0), buf = new Uint8Array(size);
  let i = 0;
  for (const buffer of buffers)
    buf.set(buffer, i), i += buffer.length;
  return buf;
}
__name(concat, "concat");
var NON_ASCII = /[^\x00-\x7f]/;
function encode(string) {
  if (typeof string == "string" && string.length >= 128) {
    if (NON_ASCII.test(string))
      throw new TypeError("non-ASCII string encountered in encode()");
    return encoder.encode(string);
  }
  const bytes = new Uint8Array(string.length);
  for (let i = 0; i < string.length; i++) {
    const code = string.charCodeAt(i);
    if (code > 127)
      throw new TypeError("non-ASCII string encountered in encode()");
    bytes[i] = code;
  }
  return bytes;
}
__name(encode, "encode");
function decodeBase64(encoded, url = false) {
  if (Uint8Array.fromBase64)
    return Uint8Array.fromBase64(encoded, { alphabet: url ? "base64url" : "base64" });
  if (url) {
    if (encoded.includes("+") || encoded.includes("/"))
      throw new TypeError("Invalid base64url");
    encoded = encoded.replace(/-/g, "+").replace(/_/g, "/");
  }
  const binary = atob(encoded), bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++)
    bytes[i] = binary.charCodeAt(i);
  return bytes;
}
__name(decodeBase64, "decodeBase64");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/util/errors.js
var JOSEError = class extends Error {
  static {
    __name(this, "JOSEError");
  }
  static code = "ERR_JOSE_GENERIC";
  code = "ERR_JOSE_GENERIC";
  constructor(message2, options) {
    super(message2, options), this.name = this.constructor.name, Error.captureStackTrace?.(this, this.constructor);
  }
};
var JWTClaimValidationFailed = class extends JOSEError {
  static {
    __name(this, "JWTClaimValidationFailed");
  }
  static code = "ERR_JWT_CLAIM_VALIDATION_FAILED";
  code = "ERR_JWT_CLAIM_VALIDATION_FAILED";
  claim;
  reason;
  payload;
  constructor(message2, payload, claim2 = "unspecified", reason = "unspecified") {
    super(message2, { cause: { claim: claim2, reason, payload } }), this.claim = claim2, this.reason = reason, this.payload = payload;
  }
};
var JWTExpired = class extends JOSEError {
  static {
    __name(this, "JWTExpired");
  }
  static code = "ERR_JWT_EXPIRED";
  code = "ERR_JWT_EXPIRED";
  claim;
  reason;
  payload;
  constructor(message2, payload, claim2 = "unspecified", reason = "unspecified") {
    super(message2, { cause: { claim: claim2, reason, payload } }), this.claim = claim2, this.reason = reason, this.payload = payload;
  }
};
var JOSEAlgNotAllowed = class extends JOSEError {
  static {
    __name(this, "JOSEAlgNotAllowed");
  }
  static code = "ERR_JOSE_ALG_NOT_ALLOWED";
  code = "ERR_JOSE_ALG_NOT_ALLOWED";
};
var JOSENotSupported = class extends JOSEError {
  static {
    __name(this, "JOSENotSupported");
  }
  static code = "ERR_JOSE_NOT_SUPPORTED";
  code = "ERR_JOSE_NOT_SUPPORTED";
};
var JWSInvalid = class extends JOSEError {
  static {
    __name(this, "JWSInvalid");
  }
  static code = "ERR_JWS_INVALID";
  code = "ERR_JWS_INVALID";
};
var JWTInvalid = class extends JOSEError {
  static {
    __name(this, "JWTInvalid");
  }
  static code = "ERR_JWT_INVALID";
  code = "ERR_JWT_INVALID";
};
var JWKSInvalid = class extends JOSEError {
  static {
    __name(this, "JWKSInvalid");
  }
  static code = "ERR_JWKS_INVALID";
  code = "ERR_JWKS_INVALID";
};
var JWKSNoMatchingKey = class extends JOSEError {
  static {
    __name(this, "JWKSNoMatchingKey");
  }
  static code = "ERR_JWKS_NO_MATCHING_KEY";
  code = "ERR_JWKS_NO_MATCHING_KEY";
  constructor(message2 = "no applicable key found in the JSON Web Key Set", options) {
    super(message2, options);
  }
};
var JWKSMultipleMatchingKeys = class extends JOSEError {
  static {
    __name(this, "JWKSMultipleMatchingKeys");
  }
  [Symbol.asyncIterator] = async function* () {
  };
  static code = "ERR_JWKS_MULTIPLE_MATCHING_KEYS";
  code = "ERR_JWKS_MULTIPLE_MATCHING_KEYS";
  constructor(message2 = "multiple matching keys found in the JSON Web Key Set", options) {
    super(message2, options);
  }
};
var JWKSTimeout = class extends JOSEError {
  static {
    __name(this, "JWKSTimeout");
  }
  static code = "ERR_JWKS_TIMEOUT";
  code = "ERR_JWKS_TIMEOUT";
  constructor(message2 = "request timed out", options) {
    super(message2, options);
  }
};
var JWSSignatureVerificationFailed = class extends JOSEError {
  static {
    __name(this, "JWSSignatureVerificationFailed");
  }
  static code = "ERR_JWS_SIGNATURE_VERIFICATION_FAILED";
  code = "ERR_JWS_SIGNATURE_VERIFICATION_FAILED";
  constructor(message2 = "signature verification failed", options) {
    super(message2, options);
  }
};

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/util/base64url.js
var invalid = "The input to be decoded is not correctly encoded.";
function decode(input2) {
  try {
    return decodeBase64(typeof input2 == "string" ? input2 : decoder.decode(input2), true);
  } catch (cause) {
    throw new TypeError(invalid, { cause });
  }
}
__name(decode, "decode");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/validate.js
function isObject(input2) {
  if (typeof input2 != "object" || input2 === null || Object.prototype.toString.call(input2) !== "[object Object]")
    return false;
  const prototype = Object.getPrototypeOf(input2);
  return prototype === null || Object.getPrototypeOf(prototype) === null;
}
__name(isObject, "isObject");
function isJwkSet(input2) {
  return isObject(input2) && Array.isArray(input2.keys) && Array.from(input2.keys).every(isObject);
}
__name(isJwkSet, "isJwkSet");
function isDisjoint(...headers2) {
  const parameters = /* @__PURE__ */ new Set();
  for (const header of headers2)
    if (header)
      for (const parameter of Object.keys(header)) {
        if (parameters.has(parameter))
          return false;
        parameters.add(parameter);
      }
  return true;
}
__name(isDisjoint, "isDisjoint");
function decodeBase64url(value, label, ErrorClass) {
  try {
    return decode(value);
  } catch (cause) {
    throw new ErrorClass(`Failed to base64url decode the ${label}`, { cause });
  }
}
__name(decodeBase64url, "decodeBase64url");
function encodeAsciiMember(value, label, ErrorClass) {
  try {
    return encode(value);
  } catch (cause) {
    throw new ErrorClass(`The ${label} is not a valid base64url string`, { cause });
  }
}
__name(encodeAsciiMember, "encodeAsciiMember");
function parseJoseHeader(encodedProtectedHeader, ErrorClass, message2) {
  let parsed;
  try {
    parsed = JSON.parse(strictDecoder.decode(decode(encodedProtectedHeader)));
  } catch (cause) {
    throw new ErrorClass(message2, { cause });
  }
  if (!isObject(parsed))
    throw new ErrorClass(message2);
  return parsed;
}
__name(parseJoseHeader, "parseJoseHeader");
var JWS_RECOGNIZED = { __proto__: null, b64: true };
function validateAlgorithms(option, algorithms) {
  if (algorithms !== void 0 && (!Array.isArray(algorithms) || algorithms.some((s) => typeof s != "string")))
    throw new TypeError(`"${option}" option must be an array of strings`);
  return algorithms === void 0 ? void 0 : new Set(algorithms);
}
__name(validateAlgorithms, "validateAlgorithms");
function validateCrit(Err, recognizedDefault, recognizedOption, protectedHeader, joseHeader) {
  if (joseHeader.crit !== void 0 && protectedHeader?.crit === void 0)
    throw new Err('"crit" (Critical) Header Parameter MUST be integrity protected');
  if (!protectedHeader || protectedHeader.crit === void 0)
    return [];
  if (!Array.isArray(protectedHeader.crit) || protectedHeader.crit.length === 0 || protectedHeader.crit.some((input2) => typeof input2 != "string" || input2.length === 0))
    throw new Err('"crit" (Critical) Header Parameter MUST be an array of non-empty strings when present');
  const recognized = recognizedOption === void 0 ? recognizedDefault : { __proto__: null, ...recognizedOption, ...recognizedDefault };
  for (const parameter of protectedHeader.crit) {
    if (!(parameter in recognized))
      throw new JOSENotSupported(`Extension Header Parameter "${parameter}" is not recognized`);
    if (!Object.hasOwn(joseHeader, parameter) || joseHeader[parameter] === void 0)
      throw new Err(`Extension Header Parameter "${parameter}" is missing`);
    if (recognized[parameter] && (!Object.hasOwn(protectedHeader, parameter) || protectedHeader[parameter] === void 0))
      throw new Err(`Extension Header Parameter "${parameter}" MUST be integrity protected`);
  }
  return protectedHeader.crit;
}
__name(validateCrit, "validateCrit");
function validateB64(protectedHeader, extensions) {
  if (extensions.includes("b64")) {
    const b64 = protectedHeader.b64;
    if (typeof b64 != "boolean")
      throw new JWSInvalid('The "b64" (base64url-encode payload) Header Parameter must be a boolean');
    return b64;
  }
  return true;
}
__name(validateB64, "validateB64");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/key.js
var tag = /* @__PURE__ */ __name((key) => key[Symbol.toStringTag], "tag");
var jwkMatchesOp = /* @__PURE__ */ __name((entry, key, usage) => {
  const { alg } = entry;
  if (key.use !== void 0) {
    const expected = usage === "sign" || usage === "verify" ? "sig" : "enc";
    if (key.use !== expected)
      throw new TypeError(`Invalid key for this operation, its "use" must be "${expected}" when present`);
  }
  if (key.alg !== void 0 && key.alg !== alg)
    throw new TypeError(`Invalid key for this operation, its "alg" must be "${alg}" when present`);
  if (Array.isArray(key.key_ops)) {
    const expectedKeyOp = usage === "encrypt" || usage === "decrypt" ? entry.ops?.[usage === "encrypt" ? 0 : 1] : usage;
    if (expectedKeyOp && !key.key_ops.includes(expectedKeyOp))
      throw new TypeError(`Invalid key for this operation, its "key_ops" must include "${expectedKeyOp}" when present`);
  }
}, "jwkMatchesOp");
async function prepareKey(entry, key, usage) {
  const { alg, secret } = entry, requiresPrivateKey = usage === "decrypt" || usage === "sign";
  if (secret && key instanceof Uint8Array)
    return key;
  let normalized, keyObject;
  if (isObject(key)) {
    if (normalized = normalizeJwk(key), typeof normalized.kty != "string")
      throw invalidKeyType(alg, key, secret);
    if (!(secret ? normalized.kty === "oct" && typeof normalized.k == "string" : normalized.kty !== "oct" && (requiresPrivateKey ? normalized.kty === "AKP" && typeof normalized.priv == "string" || typeof normalized.d == "string" : normalized.d === void 0 && normalized.priv === void 0)))
      throw new TypeError(secret ? 'JSON Web Key for symmetric algorithms must have JWK "kty" (Key Type) equal to "oct" and the JWK "k" (Key Value) present' : `JSON Web Key for this operation must be a ${requiresPrivateKey ? "private" : "public"} JWK`);
    if (jwkMatchesOp(entry, normalized, usage), normalized.kty === "oct")
      return decode(normalized.k);
    if (!Object.isFrozen(key)) {
      const { key_ops } = key;
      Array.isArray(key_ops) && Object.freeze(key_ops), Object.freeze(key);
    }
  } else {
    if (!isKeyLike(key))
      throw invalidKeyType(alg, key, secret);
    const expectedType = secret ? "secret" : requiresPrivateKey ? "private" : "public";
    if (key.type !== expectedType && (secret || ["secret", "public", "private"].includes(key.type)))
      throw new TypeError(`${tag(key)} instances must be of type "${expectedType}" for the ${alg} algorithm`);
    if (isCryptoKey(key))
      return key;
    if (keyObject = key, keyObject.type === "secret")
      return keyObject.export();
  }
  cache ||= /* @__PURE__ */ new WeakMap();
  const cacheKey = key;
  let cached = cache.get(cacheKey);
  if (cached?.[alg])
    return cached[alg];
  if (cached || cache.set(cacheKey, cached = {}), keyObject && typeof keyObject.toCryptoKey == "function") {
    const isPublic = keyObject.type === "public", crv = nist[keyObject.asymmetricKeyDetails?.namedCurve], params = entry.resolve?.({ crv, asymmetricKeyType: keyObject.asymmetricKeyType }) ?? entry.subtle;
    return cached[alg] = keyObject.toCryptoKey(params, isPublic, entry.usages[isPublic ? 0 : 1]);
  }
  return normalized ??= keyObject.export({ format: "jwk" }), normalized.alg = alg, cached[alg] = await jwkToKey(entry, normalized);
}
__name(prepareKey, "prepareKey");
var cache;
var nist = {
  __proto__: null,
  prime256v1: "P-256",
  secp384r1: "P-384",
  secp521r1: "P-521"
};
var isCryptoKey = /* @__PURE__ */ __name((key) => {
  if (key?.[Symbol.toStringTag] === "CryptoKey")
    return true;
  try {
    return key instanceof CryptoKey;
  } catch {
    return false;
  }
}, "isCryptoKey");
var isKeyObject = /* @__PURE__ */ __name((key) => key?.[Symbol.toStringTag] === "KeyObject", "isKeyObject");
var isKeyLike = /* @__PURE__ */ __name((key) => isCryptoKey(key) || isKeyObject(key), "isKeyLike");
function message(msg, actual, ...types) {
  if (types.length > 2) {
    const last = types.pop();
    msg += `one of type ${types.join(", ")}, or ${last}.`;
  } else types.length === 2 ? msg += `one of type ${types[0]} or ${types[1]}.` : msg += `of type ${types[0]}.`;
  return actual == null ? msg += ` Received ${actual}` : typeof actual == "function" && actual.name ? msg += ` Received function ${actual.name}` : typeof actual == "object" && actual != null && actual.constructor?.name && (msg += ` Received an instance of ${actual.constructor.name}`), msg;
}
__name(message, "message");
function invalidKeyType(alg, actual, secret) {
  const types = ["CryptoKey", "KeyObject", "JSON Web Key"];
  return secret && types.push("Uint8Array"), new TypeError(message(`Key for the ${alg} algorithm must be `, actual, ...types));
}
__name(invalidKeyType, "invalidKeyType");
var unusable = /* @__PURE__ */ __name((name, prop = "algorithm.name") => new TypeError(`CryptoKey does not support this operation, its ${prop} must be ${name}`), "unusable");
function checkUsage(key, usage) {
  if (usage && !key.usages.includes(usage))
    throw new TypeError(`CryptoKey does not support this operation, its usages must include ${usage}.`);
}
__name(checkUsage, "checkUsage");
function checkModulusLength(alg, key) {
  const { modulusLength } = key.algorithm;
  if (typeof modulusLength != "number" || modulusLength < 2048)
    throw new TypeError(`${alg} requires key modulusLength to be 2048 bits or larger`);
}
__name(checkModulusLength, "checkModulusLength");
function checkCryptoKey(key, expected, usage) {
  const algorithm = key.algorithm;
  if (algorithm.name !== expected.name)
    throw unusable(expected.name);
  if (expected.hash && algorithm.hash?.name !== expected.hash)
    throw unusable(expected.hash, "algorithm.hash");
  if (expected.namedCurve && algorithm.namedCurve !== expected.namedCurve)
    throw unusable(expected.namedCurve, "algorithm.namedCurve");
  if (expected.length !== void 0 && algorithm.length !== expected.length)
    throw unusable(expected.length, "algorithm.length");
  checkUsage(key, usage);
}
__name(checkCryptoKey, "checkCryptoKey");
function snapshotJwk(jwk) {
  return { __proto__: null, ...jwk };
}
__name(snapshotJwk, "snapshotJwk");
function normalizeJwk(jwk) {
  const normalized = snapshotJwk(jwk);
  if (normalized.ext !== void 0 && typeof normalized.ext != "boolean")
    throw new TypeError('"ext" (Extractable) Parameter must be a boolean');
  if (normalized.key_ops !== void 0) {
    const value = normalized.key_ops, keyOps = Array.isArray(value) ? [...value] : void 0;
    if (!keyOps || keyOps.some((operation) => typeof operation != "string") || new Set(keyOps).size !== keyOps.length)
      throw new TypeError('"key_ops" (Key Operations) Parameter must be an array of unique strings');
    normalized.key_ops = keyOps;
  }
  return normalized;
}
__name(normalizeJwk, "normalizeJwk");
async function jwkToKey(entry, jwk, extractable) {
  if (!entry.kty.includes(jwk.kty))
    throw new JOSENotSupported('Invalid or unsupported JWK "alg" (Algorithm) Parameter value');
  const algorithm = entry.resolve?.({ kty: jwk.kty, crv: jwk.crv }) ?? entry.subtle, isPrivate = !!(jwk.d || jwk.priv), keyData = { ...jwk, ext: extractable ?? jwk.ext };
  return keyData.kty !== "AKP" && delete keyData.alg, delete keyData.use, crypto.subtle.importKey("jwk", keyData, algorithm, keyData.ext ?? !isPrivate, jwk.key_ops ?? entry.usages[isPrivate ? 1 : 0]);
}
__name(jwkToKey, "jwkToKey");
async function rawKey(key, expected, usage, extractable = false) {
  return key instanceof Uint8Array && (key = await crypto.subtle.importKey("raw", key, expected, extractable, [usage])), checkCryptoKey(key, expected, usage), key;
}
__name(rawKey, "rawKey");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/key_descriptor.js
function table(entries) {
  const out = { __proto__: null };
  for (const alg in entries)
    out[alg] = { ...entries[alg], alg };
  return out;
}
__name(table, "table");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/jws_algorithms.js
var sig = [["verify"], ["sign"]];
function hmac(bits) {
  const subtle = { name: "HMAC", hash: `SHA-${bits}` };
  return { kty: ["oct"], secret: true, subtle, signing: subtle, usages: sig };
}
__name(hmac, "hmac");
function rsa(bits, saltLength) {
  const subtle = { name: saltLength ? "RSA-PSS" : "RSASSA-PKCS1-v1_5", hash: `SHA-${bits}` };
  return {
    kty: ["RSA"],
    subtle,
    signing: saltLength ? { ...subtle, saltLength } : subtle,
    usages: sig,
    minRsaBits: 2048
  };
}
__name(rsa, "rsa");
function ecdsa(crv, bits) {
  return {
    kty: ["EC"],
    crv,
    subtle: { name: "ECDSA", namedCurve: crv },
    signing: { name: "ECDSA", hash: `SHA-${bits}` },
    usages: sig
  };
}
__name(ecdsa, "ecdsa");
function eddsa() {
  const subtle = { name: "Ed25519" };
  return {
    kty: ["OKP"],
    crv: "Ed25519",
    subtle,
    signing: subtle,
    usages: sig
  };
}
__name(eddsa, "eddsa");
function mldsa(parameterSet) {
  const subtle = { name: `ML-DSA-${parameterSet}` };
  return {
    kty: ["AKP"],
    subtle,
    signing: subtle,
    usages: sig
  };
}
__name(mldsa, "mldsa");
var JWS = table({
  HS256: hmac(256),
  HS384: hmac(384),
  HS512: hmac(512),
  RS256: rsa(256),
  RS384: rsa(384),
  RS512: rsa(512),
  PS256: rsa(256, 32),
  PS384: rsa(384, 48),
  PS512: rsa(512, 64),
  ES256: ecdsa("P-256", 256),
  ES384: ecdsa("P-384", 384),
  ES512: ecdsa("P-521", 512),
  EdDSA: eddsa(),
  Ed25519: eddsa(),
  "ML-DSA-44": mldsa(44),
  "ML-DSA-65": mldsa(65),
  "ML-DSA-87": mldsa(87)
});
function jwsAlgorithm(alg) {
  const entry = typeof alg == "string" ? JWS[alg] : void 0;
  if (!entry)
    throw new JOSENotSupported(`alg ${alg} is not supported either by JOSE or your javascript runtime`);
  return entry;
}
__name(jwsAlgorithm, "jwsAlgorithm");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/jws_verify.js
function prepareVerify(options) {
  return [options && validateAlgorithms("algorithms", options.algorithms), options?.crit];
}
__name(prepareVerify, "prepareVerify");
function parseProtectedHeader(encodedProtectedHeader) {
  return encodedProtectedHeader === void 0 ? {} : parseJoseHeader(encodedProtectedHeader, JWSInvalid, "JWS Protected Header is invalid");
}
__name(parseProtectedHeader, "parseProtectedHeader");
function encodeCompactUnencodedPayload(payload) {
  try {
    return encode(payload);
  } catch (cause) {
    throw new JWSInvalid("JWS Compact Serialization payload must use only ASCII characters", {
      cause
    });
  }
}
__name(encodeCompactUnencodedPayload, "encodeCompactUnencodedPayload");
async function verifySignature(jws, shared, key, encodeUnencodedPayload, parsedProtected) {
  const { protected: encodedProtectedHeader, header, payload: inputPayload } = jws, protectedHeader = parsedProtected ?? parseProtectedHeader(encodedProtectedHeader);
  if (!isDisjoint(protectedHeader, header))
    throw new JWSInvalid("JWS Protected and JWS Unprotected Header Parameter names must be disjoint");
  const joseHeader = { ...protectedHeader, ...header }, b64 = validateB64(protectedHeader, validateCrit(JWSInvalid, JWS_RECOGNIZED, shared[1], protectedHeader, joseHeader)), { alg } = joseHeader;
  if (typeof alg != "string" || !alg)
    throw new JWSInvalid('JWS "alg" (Algorithm) Header Parameter missing or invalid');
  if (shared[0] && !shared[0].has(alg))
    throw new JOSEAlgNotAllowed('"alg" (Algorithm) Header Parameter value not allowed');
  if (b64) {
    if (typeof inputPayload != "string")
      throw new JWSInvalid("JWS Payload must be a string");
  } else if (typeof inputPayload != "string" && !(inputPayload instanceof Uint8Array))
    throw new JWSInvalid("JWS Payload must be a string or an Uint8Array instance");
  const signingPayload = b64 || typeof inputPayload != "string" ? inputPayload : encodeUnencodedPayload(inputPayload);
  let resolvedKey = false;
  typeof key == "function" && (key = await key(protectedHeader, jws), resolvedKey = true);
  const entry = jwsAlgorithm(alg), signingInput = concat(encodedProtectedHeader !== void 0 ? encode(encodedProtectedHeader) : new Uint8Array(), encode("."), typeof signingPayload == "string" ? shared[2] ??= encodeAsciiMember(signingPayload, "payload", JWSInvalid) : signingPayload), signature = decodeBase64url(jws.signature, "signature", JWSInvalid), verificationKey = await prepareKey(entry, key, "verify"), cryptoKey = await rawKey(verificationKey, entry.subtle, "verify");
  entry.minRsaBits && checkModulusLength(entry.alg, cryptoKey);
  let verified = false;
  try {
    verified = await crypto.subtle.verify(entry.signing, cryptoKey, signature, signingInput);
  } catch (cause) {
    throw new JWSSignatureVerificationFailed(void 0, { cause });
  }
  if (!verified)
    throw new JWSSignatureVerificationFailed();
  const result = { payload: typeof signingPayload == "string" ? decodeBase64url(signingPayload, "payload", JWSInvalid) : signingPayload };
  return encodedProtectedHeader !== void 0 && (result.protectedHeader = protectedHeader), header !== void 0 && (result.unprotectedHeader = header), resolvedKey ? [{ ...result, key: verificationKey }, b64] : [result, b64];
}
__name(verifySignature, "verifySignature");
async function verifyCompact(jws, shared, key) {
  if (jws instanceof Uint8Array && (jws = decoder.decode(jws)), typeof jws != "string")
    throw new JWSInvalid("Compact JWS must be a string or Uint8Array");
  const { 0: protectedHeader, 1: payload, 2: signature, length } = jws.split(".");
  if (length !== 3)
    throw new JWSInvalid("Invalid Compact JWS");
  return verifySignature({ payload, protected: protectedHeader, signature }, shared, key, encodeCompactUnencodedPayload);
}
__name(verifyCompact, "verifyCompact");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/lib/jwt_claims_set.js
var epoch = /* @__PURE__ */ __name((date) => Math.floor(date.getTime() / 1e3), "epoch");
var multipliers = {
  s: 1,
  m: 60,
  h: 3600,
  d: 86400,
  w: 604800,
  y: 31557600
};
var REGEX = /^(\+|\-)? ?(\d+|\d+\.\d+) ?(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w|years?|yrs?|y)(?: (ago|from now))?$/i;
var checkFailed = "check_failed";
function invalidDuration() {
  throw new TypeError("Invalid time period format");
}
__name(invalidDuration, "invalidDuration");
function secs(str) {
  typeof str != "string" && invalidDuration();
  const matched = REGEX.exec(str);
  (!matched || matched[4] && matched[1]) && invalidDuration();
  const value = parseFloat(matched[2]), durationSeconds = Math.round(value * multipliers[matched[3][0].toLowerCase()]);
  return Number.isFinite(durationSeconds) || invalidDuration(), matched[1] === "-" || matched[4] === "ago" ? -durationSeconds : durationSeconds;
}
__name(secs, "secs");
function validateInput(label, input2) {
  if (!Number.isFinite(input2))
    throw new TypeError(`Invalid ${label} input`);
  return input2;
}
__name(validateInput, "validateInput");
var normalizeTyp = /* @__PURE__ */ __name((value) => {
  const normalized = value.toLowerCase();
  return value.includes("/") ? normalized : `application/${normalized}`;
}, "normalizeTyp");
var checkAudiencePresence = /* @__PURE__ */ __name((audPayload, audOption) => typeof audPayload == "string" ? audOption.includes(audPayload) : Array.isArray(audPayload) ? audOption.some((aud) => audPayload.includes(aud)) : false, "checkAudiencePresence");
function validateNumericDate(claimsSet, claim2, required = false) {
  const value = claimsSet[claim2];
  if (!(value === void 0 && !required)) {
    if (typeof value != "number")
      throw new JWTClaimValidationFailed(`"${claim2}" claim must be a number`, claimsSet, claim2, "invalid");
    return value;
  }
}
__name(validateNumericDate, "validateNumericDate");
function unexpectedClaim(claimsSet, claim2) {
  throw new JWTClaimValidationFailed(`unexpected "${claim2}" claim value`, claimsSet, claim2, checkFailed);
}
__name(unexpectedClaim, "unexpectedClaim");
function validateClaimsSet(protectedHeader, claimsSetBytes, options = {}) {
  let claimsSet;
  try {
    claimsSet = JSON.parse(strictDecoder.decode(claimsSetBytes));
  } catch (cause) {
    throw new JWTInvalid("JWT Claims Set must be a top-level JSON object", { cause });
  }
  if (!isObject(claimsSet))
    throw new JWTInvalid("JWT Claims Set must be a top-level JSON object");
  const { typ } = options;
  if (typ !== void 0 && (typeof protectedHeader.typ != "string" || normalizeTyp(protectedHeader.typ) !== normalizeTyp(typ)))
    throw new JWTClaimValidationFailed('unexpected "typ" JWT header value', claimsSet, "typ", checkFailed);
  const { requiredClaims = [], issuer, subject, audience, maxTokenAge } = options, presenceCheck = [...requiredClaims];
  maxTokenAge !== void 0 && presenceCheck.push("iat"), audience !== void 0 && presenceCheck.push("aud"), subject !== void 0 && presenceCheck.push("sub"), issuer !== void 0 && presenceCheck.push("iss");
  for (const claim2 of new Set(presenceCheck.reverse()))
    if (!Object.hasOwn(claimsSet, claim2))
      throw new JWTClaimValidationFailed(`missing required "${claim2}" claim`, claimsSet, claim2, "missing");
  issuer !== void 0 && !(Array.isArray(issuer) ? issuer : [issuer]).includes(claimsSet.iss) && unexpectedClaim(claimsSet, "iss"), subject !== void 0 && claimsSet.sub !== subject && unexpectedClaim(claimsSet, "sub"), audience !== void 0 && !checkAudiencePresence(claimsSet.aud, typeof audience == "string" ? [audience] : audience) && unexpectedClaim(claimsSet, "aud");
  const { clockTolerance } = options;
  let tolerance = 0;
  if (typeof clockTolerance == "string")
    tolerance = secs(clockTolerance);
  else if (clockTolerance !== void 0) {
    if (typeof clockTolerance != "number")
      throw new TypeError("Invalid clockTolerance option type");
    tolerance = clockTolerance;
  }
  validateInput("clockTolerance option", tolerance);
  const { currentDate } = options, now = validateInput("currentDate option", epoch(currentDate === void 0 ? /* @__PURE__ */ new Date() : currentDate)), iat = validateNumericDate(claimsSet, "iat", maxTokenAge !== void 0), nbf = validateNumericDate(claimsSet, "nbf");
  if (nbf !== void 0 && nbf > now + tolerance)
    throw new JWTClaimValidationFailed('"nbf" claim timestamp check failed', claimsSet, "nbf", checkFailed);
  const exp = validateNumericDate(claimsSet, "exp");
  if (exp !== void 0 && exp <= now - tolerance)
    throw new JWTExpired('"exp" claim timestamp check failed', claimsSet, "exp", checkFailed);
  if (maxTokenAge !== void 0) {
    const age = now - iat, max = validateInput("maxTokenAge option", typeof maxTokenAge == "number" ? maxTokenAge : secs(maxTokenAge));
    if (age - tolerance > max)
      throw new JWTExpired('"iat" claim timestamp check failed (too far in the past)', claimsSet, "iat", checkFailed);
    if (age < -tolerance)
      throw new JWTClaimValidationFailed('"iat" claim timestamp check failed (it should be in the past)', claimsSet, "iat", checkFailed);
  }
  return claimsSet;
}
__name(validateClaimsSet, "validateClaimsSet");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/jwt/verify.js
async function jwtVerify(jwt, key, options) {
  const [verified, b64] = await verifyCompact(jwt, prepareVerify(options), key);
  if (!b64)
    throw new JWTInvalid("JWTs MUST NOT use unencoded payload");
  const payload = validateClaimsSet(verified.protectedHeader, verified.payload, options);
  return { ...verified, payload };
}
__name(jwtVerify, "jwtVerify");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/jwks/local.js
function isUsableJWK(jwk, entry, alg, kid) {
  const { kty, key_ops: keyOps, ext, kid: jwkKid, alg: jwkAlg, use, crv } = jwk;
  return (ext === void 0 || typeof ext == "boolean") && (keyOps === void 0 || Array.isArray(keyOps) && keyOps.every((operation, index) => typeof operation == "string" && keyOps.indexOf(operation) === index) && keyOps.includes("verify")) && entry.kty.includes(kty) && (kid === void 0 || typeof kid == "string" && kid === jwkKid) && (jwkAlg === void 0 ? kty !== "AKP" : alg === jwkAlg) && (use === void 0 || use === "sig") && (!entry.crv || crv === entry.crv);
}
__name(isUsableJWK, "isUsableJWK");
async function importWithAlgCache(cache2, jwk, entry) {
  const cached = cache2.get(jwk) || cache2.set(jwk, {}).get(jwk), { alg } = entry;
  if (cached[alg] === void 0) {
    const pending = jwkToKey(entry, jwk, true).then((key) => {
      if (key.type !== "public")
        throw new JWKSInvalid("JSON Web Key Set members must be public keys");
      return cached[alg] = key, key;
    }).catch((error) => {
      throw cached[alg] === pending && delete cached[alg], error;
    });
    cached[alg] = pending;
  }
  return cached[alg];
}
__name(importWithAlgCache, "importWithAlgCache");
function createLocalJWKSet(jwks) {
  let snapshot;
  try {
    snapshot = structuredClone(jwks);
  } catch (cause) {
    throw new JWKSInvalid("JSON Web Key Set malformed", { cause });
  }
  if (!isJwkSet(snapshot))
    throw new JWKSInvalid("JSON Web Key Set malformed");
  const metadata = snapshot.keys.map((jwk) => {
    const normalized = snapshotJwk(jwk);
    return Array.isArray(normalized.key_ops) && (normalized.key_ops = [...normalized.key_ops]), normalized;
  }), cached = /* @__PURE__ */ new WeakMap();
  return Object.defineProperty(async (protectedHeader, token) => {
    const { alg, kid } = { ...protectedHeader, ...token?.header }, entry = typeof alg == "string" ? JWS[alg] : void 0;
    if (!entry || entry.secret)
      throw new JOSENotSupported('Unsupported "alg" value for a JSON Web Key Set');
    const candidates = snapshot.keys.filter((_, index) => isUsableJWK(metadata[index], entry, alg, kid)), { 0: jwk, length } = candidates;
    if (!length)
      throw new JWKSNoMatchingKey();
    if (length !== 1) {
      const error = new JWKSMultipleMatchingKeys();
      throw error[Symbol.asyncIterator] = async function* () {
        for (const jwk2 of candidates)
          try {
            yield await importWithAlgCache(cached, jwk2, entry);
          } catch {
          }
      }, error;
    }
    return importWithAlgCache(cached, jwk, entry);
  }, "jwks", {
    value: /* @__PURE__ */ __name(() => structuredClone(snapshot), "value")
  });
}
__name(createLocalJWKSet, "createLocalJWKSet");

// node_modules/.pnpm/jose@6.2.13/node_modules/jose/dist/webapi/jwks/remote.js
function isCloudflareWorkers() {
  return typeof WebSocketPair < "u" || typeof navigator < "u" && true || typeof EdgeRuntime < "u" && EdgeRuntime === "vercel";
}
__name(isCloudflareWorkers, "isCloudflareWorkers");
var USER_AGENT;
(typeof navigator > "u" || !"Cloudflare-Workers"?.startsWith?.("Mozilla/5.0 ")) && (USER_AGENT = "jose/v6.2.13");
var customFetch = /* @__PURE__ */ Symbol();
async function fetchJwks(url, headers2, signal, fetchImpl = fetch) {
  const response = await fetchImpl(url, {
    method: "GET",
    signal,
    redirect: "manual",
    headers: headers2
  }).catch((err) => {
    throw err.name === "TimeoutError" ? new JWKSTimeout(void 0, { cause: err }) : err;
  });
  if (response.status !== 200)
    throw new JOSEError("Expected 200 OK from the JSON Web Key Set HTTP response");
  try {
    return await response.json();
  } catch (cause) {
    throw new JOSEError("Failed to parse the JSON Web Key Set HTTP response as JSON", { cause });
  }
}
__name(fetchJwks, "fetchJwks");
var jwksCache = /* @__PURE__ */ Symbol();
function isFreshFor(timestamp, duration) {
  return Number.isFinite(timestamp) && Date.now() < timestamp + duration;
}
__name(isFreshFor, "isFreshFor");
function validateDuration(value, fallback, option) {
  if (Number.isNaN(value))
    throw new TypeError(`"${option}" option must not be NaN`);
  return typeof value == "number" ? value : fallback;
}
__name(validateDuration, "validateDuration");
function createRemoteJWKSet(url, options) {
  if (!(url instanceof URL))
    throw new TypeError("url must be an instance of URL");
  const href = new URL(url.href).href, opts = options ?? {}, timeoutOption = opts.timeoutDuration;
  if (typeof timeoutOption == "number" && (!Number.isInteger(timeoutOption) || timeoutOption < 0))
    throw new TypeError('"timeoutDuration" option must be a non-negative integer');
  const timeoutDuration = typeof timeoutOption == "number" ? timeoutOption : 5e3, cooldownDuration = validateDuration(opts.cooldownDuration, 3e4, "cooldownDuration"), cacheMaxAge = validateDuration(opts.cacheMaxAge, 6e5, "cacheMaxAge"), headers2 = new Headers(opts.headers);
  USER_AGENT && !headers2.has("User-Agent") && headers2.set("User-Agent", USER_AGENT), headers2.has("accept") || headers2.set("accept", "application/json, application/jwk-set+json");
  const fetchImpl = opts[customFetch], cache2 = opts[jwksCache];
  let jwksTimestamp, pendingFetch, reloadSequence = 0, appliedSequence = 0, local;
  if (cache2 && typeof cache2 == "object") {
    const { uat, jwks } = cache2;
    isFreshFor(uat, cacheMaxAge) && isJwkSet(jwks) && (jwksTimestamp = uat, local = createLocalJWKSet(jwks));
  }
  const reload = /* @__PURE__ */ __name(async () => {
    if (pendingFetch && isCloudflareWorkers() && (pendingFetch = void 0), !pendingFetch) {
      const sequence = ++reloadSequence, current = pendingFetch = fetchJwks(href, headers2, AbortSignal.timeout(timeoutDuration), fetchImpl).then((json3) => {
        const next = createLocalJWKSet(json3);
        if (sequence <= appliedSequence)
          return;
        local = next;
        const updatedAt = Date.now();
        cache2 && (cache2.uat = updatedAt, cache2.jwks = json3), jwksTimestamp = updatedAt, appliedSequence = sequence;
      }).finally(() => {
        pendingFetch === current && (pendingFetch = void 0);
      });
    }
    await pendingFetch;
  }, "reload");
  return Object.defineProperties(async (protectedHeader, token) => {
    (!local || !isFreshFor(jwksTimestamp, cacheMaxAge)) && await reload();
    try {
      return await local(protectedHeader, token);
    } catch (err) {
      if (err instanceof JWKSNoMatchingKey && !isFreshFor(jwksTimestamp, cooldownDuration))
        return await reload(), local(protectedHeader, token);
      throw err;
    }
  }, {
    coolingDown: {
      get: /* @__PURE__ */ __name(() => isFreshFor(jwksTimestamp, cooldownDuration), "get"),
      enumerable: true
    },
    fresh: {
      get: /* @__PURE__ */ __name(() => isFreshFor(jwksTimestamp, cacheMaxAge), "get"),
      enumerable: true
    },
    reload: {
      value: reload,
      enumerable: true
    },
    reloading: {
      get: /* @__PURE__ */ __name(() => !!pendingFetch, "get"),
      enumerable: true
    },
    jwks: {
      value: /* @__PURE__ */ __name(() => local?.jwks(), "value"),
      enumerable: true
    }
  });
}
__name(createRemoteJWKSet, "createRemoteJWKSet");

// worker/access.ts
var AMR = ["pwd", "otp", "hwk"];
var ACCOUNT_ID = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var UID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function claim(payload, name) {
  const custom = payload.custom;
  if (custom && typeof custom === "object" && name in custom)
    return custom[name];
  return payload[name];
}
__name(claim, "claim");
var AccessError = class extends Error {
  static {
    __name(this, "AccessError");
  }
};
var keySets = /* @__PURE__ */ new Map();
function teamKeys(teamDomain) {
  let keys = keySets.get(teamDomain);
  if (!keys) {
    keys = createRemoteJWKSet(new URL("/cdn-cgi/access/certs", teamDomain));
    keySets.set(teamDomain, keys);
  }
  return keys;
}
__name(teamKeys, "teamKeys");
async function verifyAccess(request, options) {
  const token = request.headers.get("cf-access-jwt-assertion");
  if (!token) throw new AccessError("no Access token");
  if (!options.teamDomain || !options.audience) {
    throw new AccessError("ACCESS_TEAM_DOMAIN or ACCESS_AUD is not set");
  }
  let payload;
  try {
    ;
    ({ payload } = await jwtVerify(
      token,
      options.keys ?? teamKeys(options.teamDomain),
      {
        issuer: options.teamDomain,
        audience: options.audience,
        algorithms: ["RS256"]
      }
    ));
  } catch (_e) {
    throw new AccessError("Access token is not valid");
  }
  const email = typeof payload.email === "string" ? payload.email.trim().toLowerCase() : "";
  if (!email) throw new AccessError("Access token has no email");
  const uid = claim(payload, "uid");
  const orgs = claim(payload, "organization");
  const amr = claim(payload, "amr");
  const rawAuthTime = claim(payload, "keycloak_auth_time");
  const authTime = typeof rawAuthTime === "string" && /^[0-9]{1,15}$/.test(rawAuthTime) ? Number(rawAuthTime) : rawAuthTime;
  return {
    email,
    name: email.split("@")[0],
    uid: typeof uid === "string" && UID.test(uid) ? uid : "",
    orgs: (Array.isArray(orgs) ? orgs : typeof orgs === "string" ? [orgs] : []).filter((o) => typeof o === "string" && ACCOUNT_ID.test(o)).sort(),
    amr: (Array.isArray(amr) ? amr : []).filter(
      (m) => typeof m === "string" && AMR.includes(m)
    ),
    ...typeof authTime === "number" && Number.isSafeInteger(authTime) && authTime > 0 ? { authTime } : {}
  };
}
__name(verifyAccess, "verifyAccess");
async function verifyService(request, options) {
  const token = request.headers.get("cf-access-jwt-assertion");
  if (!token) throw new AccessError("no Access token");
  if (!options.teamDomain || !options.audience || !options.clientId)
    throw new AccessError("the runner API is not configured");
  let payload;
  try {
    ;
    ({ payload } = await jwtVerify(
      token,
      options.keys ?? teamKeys(options.teamDomain),
      {
        issuer: options.teamDomain,
        audience: options.audience,
        algorithms: ["RS256"]
      }
    ));
  } catch (_e) {
    throw new AccessError("Access token is not valid");
  }
  const email = typeof payload.email === "string" ? payload.email.trim() : "";
  if (payload.common_name !== options.clientId || email)
    throw new AccessError("not the runner service token");
}
__name(verifyService, "verifyService");

// vendor/openclaw-lobsterdex/shell-colors.json
var shell_colors_default = {
  crimson: "#ff4f40",
  blue: "#4a7dfc",
  gold: "#f4b840",
  lumen: "#1d2f4e",
  magma: "#241214",
  oilslick: "#15171d",
  aurora: "#dce6f0",
  nebula: "#34255c",
  banana: "#f7e27d",
  mood: "var(--accent, #7f77dd)",
  bee: "#f4c531",
  rubberduck: "#ffd93b",
  watermelon: "#3f9d63",
  clawnstantine: "#7546a0",
  clawiestardust: "#f4ddd1",
  taylorpinch: "#efcc78",
  clawtoodeetoo: "#e8edf1",
  leonardodepinchy: "#ddc595",
  shellvis: "#f0c49f",
  alexandergrahamshell: "#d7c3a5",
  clawtron: "#8d99a6",
  selene: "#c9ced8",
  geode: "#6b6474",
  ghost: "#dce8f2",
  glass: "#cfe4f4",
  split: "#ff4f40",
  sourdough: "#d9a662",
  zombie: "#9db08a",
  plush: "#e8967a",
  balloon: "#ff5c8a",
  cryptid: "#6e6257",
  flatpack: "#d9c9a8",
  tinfoil: "#9aa4ad",
  actual: "#a63c28",
  cottoncandy: "#f6a8c9",
  disco: "#b8c4d8",
  chimera: "#b0685a",
  pixel: "#d84c3e",
  blueprint: "#123a66",
  phosphor: "#0d2415",
  ascii: "var(--lob-ascii-ink, #d8dee6)",
  portal: "#4a9df8",
  notexture: "#ff00dc",
  loading: "#3a4150",
  eclipse: "#14161d",
  heisenbug: "#262a33",
  invisible: "rgba(127,140,160,0.07)",
  retro: "#e8262c",
  goldenretro: "#e8b422"
};

// worker/agent-appearance.ts
var palettes = Object.keys(shell_colors_default);
async function withAppearances(db, claws, records) {
  if (!db || claws.length === 0) return claws;
  const select = /* @__PURE__ */ __name(() => db.prepare(
    "SELECT box_id, style, palette FROM agent_appearance WHERE box_id IN (SELECT value FROM json_each(?))"
  ).bind(JSON.stringify(claws.map((c) => c.name))).all(), "select");
  let saved = await select();
  const known = new Set(saved.results.map((r) => r.box_id));
  const missing = claws.filter((c) => !known.has(c.name));
  if (missing.length) {
    await db.batch(
      missing.map(
        (claw) => db.prepare(
          `INSERT INTO agent_appearance (box_id, account_id, palette)
       SELECT ?1, ?2, value FROM json_each(?3)
       ORDER BY (SELECT COUNT(*) FROM agent_appearance WHERE account_id = ?2 AND palette = value), random()
       LIMIT 1 ON CONFLICT(box_id) DO NOTHING`
        ).bind(
          claw.name,
          records.find((r) => r.name === claw.name)?.account ?? "legacy",
          JSON.stringify(palettes)
        )
      )
    );
    saved = await select();
  }
  const appearances = new Map(
    saved.results.map(({ box_id, ...appearance }) => [box_id, appearance])
  );
  return claws.map((claw) => ({
    ...claw,
    appearance: appearances.get(claw.name)
  }));
}
__name(withAppearances, "withAppearances");

// worker/authz.ts
var MATRIX = {
  "account.read": ["owner", "admin", "member"],
  "account.close": ["owner"],
  "members.read": ["owner", "admin", "member"],
  "members.invite": ["owner", "admin"],
  "members.remove": ["owner", "admin"],
  "admins.manage": ["owner"],
  "owners.manage": ["owner"],
  "boxes.read": ["owner", "admin", "member"],
  "boxes.users.manage": ["owner", "admin"],
  "boxes.support.manage": ["owner", "admin"],
  "boxes.buy": ["owner"],
  "local-gateways.manage": ["owner"],
  // Back up, restore, delete and export a box (routes/backups.ts).
  "boxes.backups.manage": ["owner", "admin"],
  // The account's sign-in rule (keycloak.ts): the Owner's choice.
  "signin.manage": ["owner"],
  // The card, the invoices and a cancel (Stripe customer portal).
  "billing.manage": ["owner"]
};
function allowed(role, permission) {
  return MATRIX[permission].includes(role);
}
__name(allowed, "allowed");
var HttpError = class extends Error {
  constructor(status2, message2) {
    super(message2);
    this.status = status2;
  }
  status;
  static {
    __name(this, "HttpError");
  }
};
async function authorize(dir, identity, accountId, permission) {
  if (!identity.uid) throw new HttpError(404, "not found");
  const role = await dir.roleOf(accountId, identity.uid);
  if (!role) throw new HttpError(404, "not found");
  if (!allowed(role, permission)) throw new HttpError(403, "forbidden");
  return role;
}
__name(authorize, "authorize");
function mayRemove(caller, target) {
  return caller === "owner" || caller === "admin" && target === "member";
}
__name(mayRemove, "mayRemove");
var blockedPath = /* @__PURE__ */ __name((boxId) => `boxes/${boxId}/blocked`, "blockedPath");
async function blockedFrom(dir, accountId, boxId, uid) {
  if (!uid) return true;
  return dir.inGroup(accountId, uid, blockedPath(boxId));
}
__name(blockedFrom, "blockedFrom");
async function authorizeBox(dir, identity, accountId, boxId, permission) {
  const role = await authorize(dir, identity, accountId, permission);
  if (role !== "owner" && await blockedFrom(dir, accountId, boxId, identity.uid))
    throw new HttpError(404, "not found");
  return role;
}
__name(authorizeBox, "authorizeBox");
function mayBlock(caller, target, self) {
  if (target === "owner" || self) return false;
  return caller === "owner" || caller === "admin" && target === "member";
}
__name(mayBlock, "mayBlock");

// worker/routes/context.ts
var headers = {
  "content-type": "application/json; charset=utf-8",
  "cache-control": "no-store",
  "x-content-type-options": "nosniff"
};
function json(body6, status2 = 200) {
  return new Response(JSON.stringify(body6), { status: status2, headers });
}
__name(json, "json");

// worker/cancel-feedback.ts
var CANCEL_REASONS = [
  ["too_expensive", "It costs too much"],
  ["missing_features", "It does not have a feature I need"],
  ["switched_service", "I found an alternative"],
  ["unused", "I do not use it enough"],
  ["too_complex", "It is difficult to use"],
  ["customer_service", "Customer service was less than expected"],
  ["low_quality", "Quality was less than expected"],
  ["other", "Other reason"]
];
var KNOWN = new Set(CANCEL_REASONS.map(([value]) => value));
var COMMENT_MAX = 5e3;
function cancellationDetails(feedback, comment) {
  const details = {};
  if (typeof feedback === "string" && KNOWN.has(feedback))
    details.feedback = feedback;
  if (typeof comment === "string" && comment.trim())
    details.comment = comment.trim().slice(0, COMMENT_MAX);
  return details;
}
__name(cancellationDetails, "cancellationDetails");
function cancelWrite(db, event, orderId) {
  if (event.type !== "customer.subscription.updated" && event.type !== "customer.subscription.deleted")
    return null;
  const sub = event.data.object;
  const ended = event.type === "customer.subscription.deleted";
  if (!ended && !sub.cancel_at && !sub.cancel_at_period_end && !sub.canceled_at)
    return null;
  const asked = cancellationDetails(
    sub.cancellation_details?.feedback,
    sub.cancellation_details?.comment
  );
  const requested = (sub.canceled_at ?? event.created) * 1e3;
  return db.prepare(
    `INSERT INTO cancel_feedback(subscription_id, order_id, account_id, feedback, comment, reason, requested_at, ended_at, event_id)
       VALUES (?, ?, (SELECT account_id FROM checkout_orders WHERE id = ?), ?, ?, ?, ?, ?, ?)
       ON CONFLICT(subscription_id) DO UPDATE SET
         feedback = COALESCE(excluded.feedback, feedback),
         comment = COALESCE(excluded.comment, comment),
         reason = COALESCE(excluded.reason, reason),
         account_id = COALESCE(account_id, excluded.account_id),
         ended_at = COALESCE(ended_at, excluded.ended_at),
         event_id = excluded.event_id`
  ).bind(
    sub.id,
    orderId,
    orderId,
    asked.feedback ?? null,
    asked.comment ?? null,
    sub.cancellation_details?.reason ?? null,
    requested,
    ended ? (sub.ended_at ?? event.created) * 1e3 : null,
    event.id
  );
}
__name(cancelWrite, "cancelWrite");
var handleCancelFeedback = /* @__PURE__ */ __name(async (request, ctx) => {
  if (ctx.url.pathname !== "/api/staff/cancel-feedback") return null;
  if (!ctx.dir || !ctx.staffAccount || !ctx.db)
    return json({ error: "not found" }, 404);
  await authorize(ctx.dir, ctx.identity, ctx.staffAccount, "owners.manage");
  if (request.method !== "GET")
    return json({ error: "method not allowed" }, 405);
  const counts = await ctx.db.prepare(
    "SELECT feedback, count(*) AS count FROM cancel_feedback GROUP BY feedback"
  ).all();
  const by = new Map(counts.results.map((r) => [r.feedback, r.count]));
  const recent = await ctx.db.prepare(
    "SELECT account_id, feedback, comment, reason, requested_at, ended_at FROM cancel_feedback ORDER BY requested_at DESC LIMIT 50"
  ).all();
  return json({
    reasons: [
      ...CANCEL_REASONS.map(([feedback, label]) => ({
        feedback,
        label,
        count: by.get(feedback) ?? 0
      })),
      { feedback: null, label: "No answer", count: by.get(null) ?? 0 }
    ],
    recent: recent.results
  });
}, "handleCancelFeedback");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/Types.js
var DEFAULT_BASE_ADDRESSES = {
  api: "api.stripe.com",
  files: "files.stripe.com",
  connect: "connect.stripe.com",
  meter_events: "meter-events.stripe.com"
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/utils.js
function queryStringifyRequestData(data) {
  return stringifyRequestData(data);
}
__name(queryStringifyRequestData, "queryStringifyRequestData");
function encodeQueryValue(value) {
  return encodeURIComponent(value).replace(/!/g, "%21").replace(/\*/g, "%2A").replace(/\(/g, "%28").replace(/\)/g, "%29").replace(/'/g, "%27").replace(/%5B/g, "[").replace(/%5D/g, "]");
}
__name(encodeQueryValue, "encodeQueryValue");
function valueToString(value) {
  if (value instanceof Date) {
    return Math.floor(value.getTime() / 1e3).toString();
  }
  if (value === null) {
    return "";
  }
  return String(value);
}
__name(valueToString, "valueToString");
function stringifyRequestData(data) {
  const pairs = [];
  function encode2(key, value) {
    if (value === void 0) {
      return;
    }
    if (value === null || typeof value !== "object" || value instanceof Date) {
      pairs.push(encodeQueryValue(key) + "=" + encodeQueryValue(valueToString(value)));
      return;
    }
    if (Array.isArray(value)) {
      for (let i = 0; i < value.length; i++) {
        if (value[i] !== void 0) {
          encode2(key + "[" + i + "]", value[i]);
        }
      }
      return;
    }
    for (const k of Object.keys(value)) {
      encode2(key + "[" + k + "]", value[k]);
    }
  }
  __name(encode2, "encode");
  if (typeof data === "object" && data !== null) {
    for (const key of Object.keys(data)) {
      encode2(key, data[key]);
    }
  }
  return pairs.join("&");
}
__name(stringifyRequestData, "stringifyRequestData");
var makeURLInterpolator = /* @__PURE__ */ (() => {
  const rc = {
    "\n": "\\n",
    '"': '\\"',
    "\u2028": "\\u2028",
    "\u2029": "\\u2029"
  };
  return (str) => {
    const cleanString = str.replace(/["\n\r\u2028\u2029]/g, ($0) => rc[$0]);
    return (outputs) => {
      return cleanString.replace(/\{([\s\S]+?)\}/g, ($0, $1) => {
        const output = outputs[$1];
        if (isValidEncodeUriComponentType(output))
          return encodeURIComponent(output);
        return "";
      });
    };
  };
})();
function isValidEncodeUriComponentType(value) {
  return ["number", "string", "boolean"].includes(typeof value);
}
__name(isValidEncodeUriComponentType, "isValidEncodeUriComponentType");
function processOptions(options) {
  const result = {
    authenticator: null,
    headers: {},
    settings: {},
    streaming: false,
    apiBase: null
  };
  if (!options) {
    return result;
  }
  if (options.apiKey) {
    result.authenticator = createApiKeyAuthenticator(options.apiKey);
  }
  if (options.idempotencyKey) {
    result.headers["Idempotency-Key"] = options.idempotencyKey;
  }
  if (options.stripeAccount) {
    result.headers["Stripe-Account"] = options.stripeAccount;
  }
  if (options.stripeContext) {
    if (result.headers["Stripe-Account"]) {
      throw new Error("Can't specify both stripeAccount and stripeContext.");
    }
    result.headers["Stripe-Context"] = options.stripeContext;
  }
  if (options.apiVersion) {
    result.headers["Stripe-Version"] = options.apiVersion;
  }
  if (Number.isInteger(options.maxNetworkRetries)) {
    result.settings.maxNetworkRetries = options.maxNetworkRetries;
  }
  if (Number.isInteger(options.timeout)) {
    result.settings.timeout = options.timeout;
  }
  if (options.authenticator) {
    if (options.apiKey) {
      throw new Error("Can't specify both apiKey and authenticator.");
    }
    if (typeof options.authenticator !== "function") {
      throw new Error("The authenticator must be a function receiving a request as the first parameter.");
    }
    result.authenticator = options.authenticator;
  }
  if (options.headers) {
    Object.assign(result.headers, options.headers);
  }
  if (options.streaming) {
    result.streaming = true;
  }
  return result;
}
__name(processOptions, "processOptions");
function removeNullish(obj) {
  if (typeof obj !== "object") {
    throw new Error("Argument must be an object");
  }
  return Object.keys(obj).reduce((result, key) => {
    if (obj[key] != null) {
      result[key] = obj[key];
    }
    return result;
  }, {});
}
__name(removeNullish, "removeNullish");
function normalizeHeaders(obj) {
  if (!(obj && typeof obj === "object")) {
    return obj;
  }
  return Object.keys(obj).reduce((result, header) => {
    result[normalizeHeader(header)] = obj[header];
    return result;
  }, {});
}
__name(normalizeHeaders, "normalizeHeaders");
function normalizeHeader(header) {
  return header.split("-").map((text3) => text3.charAt(0).toUpperCase() + text3.substr(1).toLowerCase()).join("-");
}
__name(normalizeHeader, "normalizeHeader");
function pascalToCamelCase(name) {
  if (name === "OAuth") {
    return "oauth";
  } else {
    return name[0].toLowerCase() + name.substring(1);
  }
}
__name(pascalToCamelCase, "pascalToCamelCase");
function isObject2(obj) {
  const type = typeof obj;
  return (type === "function" || type === "object") && !!obj;
}
__name(isObject2, "isObject");
function flattenAndStringify(data) {
  const result = {};
  const step = /* @__PURE__ */ __name((obj, prevKey) => {
    Object.entries(obj).forEach(([key, value]) => {
      const newKey = prevKey ? `${prevKey}[${key}]` : key;
      if (isObject2(value)) {
        if (!(value instanceof Uint8Array) && !Object.prototype.hasOwnProperty.call(value, "data")) {
          return step(value, newKey);
        } else {
          result[newKey] = value;
        }
      } else {
        result[newKey] = String(value);
      }
    });
  }, "step");
  step(data, null);
  return result;
}
__name(flattenAndStringify, "flattenAndStringify");
function validateInteger(name, n, defaultVal) {
  if (!Number.isInteger(n)) {
    if (defaultVal !== void 0) {
      return defaultVal;
    } else {
      throw new Error(`${name} must be an integer`);
    }
  }
  return n;
}
__name(validateInteger, "validateInteger");
var AI_AGENTS = [
  // The beginning of the section generated from our OpenAPI spec
  ["ANTIGRAVITY_CLI_ALIAS", "antigravity"],
  ["CLAUDECODE", "claude_code"],
  ["CLINE_ACTIVE", "cline"],
  ["CODEX_SANDBOX", "codex_cli"],
  ["CODEX_THREAD_ID", "codex_cli"],
  ["CODEX_SANDBOX_NETWORK_DISABLED", "codex_cli"],
  ["CODEX_CI", "codex_cli"],
  ["CURSOR_AGENT", "cursor"],
  ["GEMINI_CLI", "gemini_cli"],
  ["HERMES_AGENT", "hermes"],
  ["OPENCLAW_SHELL", "openclaw"],
  ["OPENCODE", "open_code"]
  // The end of the section generated from our OpenAPI spec
];
function detectAIAgent(env) {
  for (const [envVar, agentName] of AI_AGENTS) {
    if (env[envVar]) {
      return agentName;
    }
  }
  return "";
}
__name(detectAIAgent, "detectAIAgent");
function createApiKeyAuthenticator(apiKey) {
  const authenticator = /* @__PURE__ */ __name((request) => {
    request.headers.Authorization = "Bearer " + apiKey;
    return Promise.resolve();
  }, "authenticator");
  authenticator._apiKey = apiKey;
  return authenticator;
}
__name(createApiKeyAuthenticator, "createApiKeyAuthenticator");
function dateTimeReplacer(key, value) {
  if (this[key] instanceof Date) {
    return Math.floor(this[key].getTime() / 1e3).toString();
  }
  return value;
}
__name(dateTimeReplacer, "dateTimeReplacer");
function jsonStringifyRequestData(data) {
  return JSON.stringify(data, dateTimeReplacer);
}
__name(jsonStringifyRequestData, "jsonStringifyRequestData");
function validatePath(path) {
  if (typeof path !== "string" || !path.startsWith("/") || path.startsWith("//")) {
    throw new Error(`Request path must be a string beginning with a single "/", got: ${JSON.stringify(path)}`);
  }
}
__name(validatePath, "validatePath");
function getAPIMode(path) {
  if (!path) {
    return "v1";
  }
  return path.startsWith("/v2") ? "v2" : "v1";
}
__name(getAPIMode, "getAPIMode");
function parseHttpHeaderAsString(header) {
  if (Array.isArray(header)) {
    return header.join(", ");
  }
  return String(header);
}
__name(parseHttpHeaderAsString, "parseHttpHeaderAsString");
function parseHeadersForFetch(headers2) {
  return Object.entries(headers2).map(([key, value]) => {
    return [key, parseHttpHeaderAsString(value)];
  });
}
__name(parseHeadersForFetch, "parseHeadersForFetch");
function parsePayload(payload) {
  const raw = payload instanceof Uint8Array ? new TextDecoder("utf8").decode(payload) : payload;
  return JSON.parse(raw);
}
__name(parsePayload, "parsePayload");
function isBlankWebhookSecret(secret) {
  return !secret || /^[ \t\r\n\f\v]*$/.test(secret);
}
__name(isBlankWebhookSecret, "isBlankWebhookSecret");
function maybeExtractFromCloudProviderEnvelope(payload) {
  const parsed = parsePayload(payload);
  if ("detail" in parsed) {
    return parsed.detail;
  }
  if ("specversion" in parsed && "data" in parsed) {
    return parsed.data;
  }
  if (parsed.object === "event" || parsed.object === "v2.core.event") {
    return parsed;
  }
  throw new Error("Unrecognized event format. The payload must be an AWS EventBridge/Azure Event Grid event envelope or a Stripe webhook (thin event notification or snapshot).");
}
__name(maybeExtractFromCloudProviderEnvelope, "maybeExtractFromCloudProviderEnvelope");
var CALL_SITE_MARKER = "\nOriginating from:";
function attachCallSiteToError(err, callSiteStack) {
  if (!err || !err.stack || !callSiteStack) {
    return;
  }
  const callerFrames = callSiteStack.substring(callSiteStack.indexOf("\n") + 1);
  const existingMarkerIdx = err.stack.indexOf(CALL_SITE_MARKER);
  const baseStack = existingMarkerIdx >= 0 ? err.stack.substring(0, existingMarkerIdx) : err.stack;
  err.stack = `${baseStack}${CALL_SITE_MARKER}
${callerFrames}`;
}
__name(attachCallSiteToError, "attachCallSiteToError");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/net/HttpClient.js
var HttpClient = class _HttpClient {
  static {
    __name(this, "HttpClient");
  }
  /** The client name used for diagnostics. */
  getClientName() {
    throw new Error("getClientName not implemented.");
  }
  makeRequest(host, port, path, method, headers2, requestData, protocol, timeout) {
    throw new Error("makeRequest not implemented.");
  }
  /** Helper to make a consistent timeout error across implementations. */
  static makeTimeoutError() {
    const timeoutErr = new TypeError(_HttpClient.TIMEOUT_ERROR_CODE);
    timeoutErr.code = _HttpClient.TIMEOUT_ERROR_CODE;
    return timeoutErr;
  }
  /**
   * Helper to wrap a failure that occurred while reading a response body, so
   * that implementations can report one consistently.
   */
  static makeResponseBodyError(exception) {
    const error = new HttpClientResponseBodyError("Failed to read the response body");
    error.exception = exception;
    if (exception && typeof exception.code === "string") {
      error.code = exception.code;
    }
    return error;
  }
};
HttpClient.CONNECTION_CLOSED_ERROR_CODES = ["ECONNRESET", "EPIPE"];
HttpClient.TIMEOUT_ERROR_CODE = "ETIMEDOUT";
var HttpClientResponse = class {
  static {
    __name(this, "HttpClientResponse");
  }
  constructor(statusCode, headers2) {
    this._statusCode = statusCode;
    this._headers = headers2;
  }
  getStatusCode() {
    return this._statusCode;
  }
  getHeaders() {
    return this._headers;
  }
  getRawResponse() {
    throw new Error("getRawResponse not implemented.");
  }
  toStream(streamCompleteCallback) {
    throw new Error("toStream not implemented.");
  }
  toJSON() {
    throw new Error("toJSON not implemented.");
  }
  _parseResponseBody(body6) {
    try {
      return JSON.parse(body6);
    } catch (e) {
      if (e instanceof Error) {
        e.rawBody = body6;
      }
      throw e;
    }
  }
};
var HttpClientRuntimeError = class extends Error {
  static {
    __name(this, "HttpClientRuntimeError");
  }
};
var HttpClientResponseBodyError = class extends Error {
  static {
    __name(this, "HttpClientResponseBodyError");
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/net/FetchHttpClient.js
var NOOP_REQUEST_TIMEOUT = {
  guard: /* @__PURE__ */ __name((promise) => promise, "guard"),
  release: /* @__PURE__ */ __name(() => {
  }, "release")
};
var FetchHttpClient = class _FetchHttpClient extends HttpClient {
  static {
    __name(this, "FetchHttpClient");
  }
  constructor(fetchFn) {
    super();
    if (!fetchFn) {
      if (!globalThis.fetch) {
        throw new Error("fetch() function not provided and is not defined in the global scope. You must provide a fetch implementation.");
      }
      fetchFn = globalThis.fetch;
    }
    if (globalThis.AbortController) {
      this._fetchFn = _FetchHttpClient.makeFetchWithAbortTimeout(fetchFn);
    } else {
      this._fetchFn = _FetchHttpClient.makeFetchWithRaceTimeout(fetchFn);
    }
  }
  static makeFetchWithRaceTimeout(fetchFn) {
    return async (url, init, timeout) => {
      let pendingTimeoutId;
      const timeoutPromise = new Promise((_, reject3) => {
        pendingTimeoutId = setTimeout(() => {
          pendingTimeoutId = null;
          reject3(HttpClient.makeTimeoutError());
        }, timeout);
      });
      timeoutPromise.catch(() => {
      });
      const release = /* @__PURE__ */ __name(() => {
        if (pendingTimeoutId) {
          clearTimeout(pendingTimeoutId);
          pendingTimeoutId = null;
        }
      }, "release");
      const requestTimeout = {
        // Racing cannot cancel the underlying read, but it does stop the
        // request from hanging past the timeout.
        guard: /* @__PURE__ */ __name((promise) => Promise.race([promise, timeoutPromise]), "guard"),
        release
      };
      try {
        const res = await Promise.race([fetchFn(url, init), timeoutPromise]);
        return { res, requestTimeout };
      } catch (err) {
        release();
        throw err;
      }
    };
  }
  static makeFetchWithAbortTimeout(fetchFn) {
    return async (url, init, timeout) => {
      const abort = new AbortController();
      let timeoutId = setTimeout(() => {
        timeoutId = null;
        abort.abort(HttpClient.makeTimeoutError());
      }, timeout);
      const release = /* @__PURE__ */ __name(() => {
        if (timeoutId) {
          clearTimeout(timeoutId);
          timeoutId = null;
        }
      }, "release");
      const normalizeAbortError = /* @__PURE__ */ __name((err) => {
        if (err?.name === "AbortError") {
          throw HttpClient.makeTimeoutError();
        }
        throw err;
      }, "normalizeAbortError");
      const requestTimeout = {
        // The signal stays armed after the headers arrive, so aborting it also
        // interrupts the body read.
        guard: /* @__PURE__ */ __name((promise) => promise.catch(normalizeAbortError), "guard"),
        release,
        abort: /* @__PURE__ */ __name(() => abort.abort(), "abort")
      };
      try {
        const res = await fetchFn(url, {
          ...init,
          signal: abort.signal
        });
        return { res, requestTimeout };
      } catch (err) {
        release();
        return normalizeAbortError(err);
      }
    };
  }
  /** @override. */
  getClientName() {
    return "fetch";
  }
  async makeRequest(host, port, path, method, headers2, requestData, protocol, timeout) {
    const isInsecureConnection = protocol === "http";
    if (!path.startsWith("/")) {
      throw new Error(`Only relative paths are supported, got: "${path}"`);
    }
    const url = new URL(`${isInsecureConnection ? "http" : "https"}://${host}${path}`);
    url.port = port;
    const methodHasPayload = method == "POST" || method == "PUT" || method == "PATCH";
    const body6 = requestData || (methodHasPayload ? "" : void 0);
    const { res, requestTimeout } = await this._fetchFn(url.toString(), {
      method,
      headers: parseHeadersForFetch(headers2),
      body: body6
    }, timeout);
    return new FetchHttpClientResponse(res, requestTimeout);
  }
};
var FetchHttpClientResponse = class _FetchHttpClientResponse extends HttpClientResponse {
  static {
    __name(this, "FetchHttpClientResponse");
  }
  constructor(res, requestTimeout) {
    super(res.status, _FetchHttpClientResponse._transformHeadersToObject(res.headers));
    this._res = res;
    this._requestTimeout = requestTimeout ?? NOOP_REQUEST_TIMEOUT;
  }
  getRawResponse() {
    return this._res;
  }
  dispose() {
    this._requestTimeout.release();
    this._requestTimeout.abort?.();
    const body6 = this._res.body;
    if (body6 && typeof body6.cancel === "function" && !body6.locked) {
      body6.cancel().catch(() => {
      });
    } else if (body6 && typeof body6.destroy === "function") {
      body6.destroy();
    }
  }
  toStream(streamCompleteCallback) {
    this._requestTimeout.release();
    streamCompleteCallback();
    return this._res.body;
  }
  async toJSON() {
    let text3;
    try {
      text3 = await this._requestTimeout.guard(this._res.text());
    } catch (e) {
      throw HttpClient.makeResponseBodyError(e);
    } finally {
      this._requestTimeout.release();
    }
    return this._parseResponseBody(text3);
  }
  static _transformHeadersToObject(headers2) {
    const headersObj = {};
    for (const entry of headers2) {
      if (!Array.isArray(entry) || entry.length != 2) {
        throw new Error("Response objects produced by the fetch function given to FetchHttpClient do not have an iterable headers map. Response#headers should be an iterable object.");
      }
      headersObj[entry[0]] = entry[1];
    }
    return headersObj;
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/crypto/CryptoProvider.js
var CryptoProvider = class {
  static {
    __name(this, "CryptoProvider");
  }
  /**
   * Computes a SHA-256 HMAC given a secret and a payload (encoded in UTF-8).
   * The output HMAC should be encoded in hexadecimal.
   *
   * Sample values for implementations:
   * - computeHMACSignature('', 'test_secret') => 'f7f9bd47fb987337b5796fdc1fdb9ba221d0d5396814bfcaf9521f43fd8927fd'
   * - computeHMACSignature('\ud83d\ude00', 'test_secret') => '837da296d05c4fe31f61d5d7ead035099d9585a5bcde87de952012a78f0b0c43
   */
  computeHMACSignature(payload, secret) {
    throw new Error("computeHMACSignature not implemented.");
  }
  /**
   * Asynchronous version of `computeHMACSignature`. Some implementations may
   * only allow support async signature computation.
   *
   * Computes a SHA-256 HMAC given a secret and a payload (encoded in UTF-8).
   * The output HMAC should be encoded in hexadecimal.
   *
   * Sample values for implementations:
   * - computeHMACSignature('', 'test_secret') => 'f7f9bd47fb987337b5796fdc1fdb9ba221d0d5396814bfcaf9521f43fd8927fd'
   * - computeHMACSignature('\ud83d\ude00', 'test_secret') => '837da296d05c4fe31f61d5d7ead035099d9585a5bcde87de952012a78f0b0c43
   */
  computeHMACSignatureAsync(payload, secret) {
    throw new Error("computeHMACSignatureAsync not implemented.");
  }
  /**
   * Computes a SHA-256 hash of the data.
   */
  computeSHA256Async(data) {
    throw new Error("computeSHA256 not implemented.");
  }
};
var CryptoProviderOnlySupportsAsyncError = class extends Error {
  static {
    __name(this, "CryptoProviderOnlySupportsAsyncError");
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/crypto/SubtleCryptoProvider.js
var SubtleCryptoProvider = class extends CryptoProvider {
  static {
    __name(this, "SubtleCryptoProvider");
  }
  constructor(subtleCrypto) {
    super();
    this.subtleCrypto = subtleCrypto || crypto.subtle;
  }
  /** @override */
  computeHMACSignature(payload, secret) {
    throw new CryptoProviderOnlySupportsAsyncError("SubtleCryptoProvider cannot be used in a synchronous context.");
  }
  /** @override */
  async computeHMACSignatureAsync(payload, secret) {
    const encoder2 = new TextEncoder();
    const key = await this.subtleCrypto.importKey("raw", encoder2.encode(secret), {
      name: "HMAC",
      hash: { name: "SHA-256" }
    }, false, ["sign"]);
    const signatureBuffer = await this.subtleCrypto.sign("hmac", key, encoder2.encode(payload));
    const signatureBytes = new Uint8Array(signatureBuffer);
    const signatureHexCodes = new Array(signatureBytes.length);
    for (let i = 0; i < signatureBytes.length; i++) {
      signatureHexCodes[i] = byteHexMapping[signatureBytes[i]];
    }
    return signatureHexCodes.join("");
  }
  /** @override */
  async computeSHA256Async(data) {
    return new Uint8Array(await this.subtleCrypto.digest("SHA-256", data));
  }
};
var byteHexMapping = new Array(256);
for (let i = 0; i < byteHexMapping.length; i++) {
  byteHexMapping[i] = i.toString(16).padStart(2, "0");
}

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/platform/PlatformFunctions.js
var PlatformFunctions = class {
  static {
    __name(this, "PlatformFunctions");
  }
  constructor() {
    this._fetchFn = null;
    this._agent = null;
  }
  /**
   * Returns platform info string for telemetry, or null if unavailable.
   */
  getPlatformInfo() {
    return null;
  }
  getTelemetryId() {
    return null;
  }
  /**
   * Writes a message to stderr, or does nothing if unavailable.
   */
  writeStderr(_msg) {
  }
  /**
   * Emits a warning. Node.js uses process.emitWarning; other runtimes
   * fall back to console.warn.
   */
  emitWarning(warning) {
    console.warn(`Stripe: ${warning}`);
  }
  /**
   * Returns environment variables, or null if unavailable.
   */
  getEnv() {
    return null;
  }
  /**
   * Returns the runtime version string, or null if unavailable.
   */
  getRuntimeVersion() {
    return null;
  }
  /**
   * Returns the default number of network retries for this platform.
   */
  getDefaultMaxNetworkRetries() {
    return 2;
  }
  /**
   * Returns the default request authenticator for this platform.
   */
  createDefaultAuthenticator() {
    return null;
  }
  /**
   * Generates a v4 UUID. Must be cryptographically secure: this seeds both `Idempotency-Key` values and the multipart/form-data boundary.
   *
   * Deliberately throws rather than degrading to `Math.random()`.
   */
  uuid4() {
    if (typeof crypto === "undefined" || !crypto.randomUUID) {
      throw new Error("Stripe: no cryptographically secure random number generator is available in this runtime; `crypto.randomUUID` is required.");
    }
    return crypto.randomUUID();
  }
  /**
   * Compares strings in constant time.
   */
  secureCompare(a, b) {
    if (a.length !== b.length) {
      return false;
    }
    const len = a.length;
    let result = 0;
    for (let i = 0; i < len; ++i) {
      result |= a.charCodeAt(i) ^ b.charCodeAt(i);
    }
    return result === 0;
  }
  /**
   * Creates an event emitter.
   */
  createEmitter() {
    throw new Error("createEmitter not implemented.");
  }
  /**
   * Checks if the request data is a stream. If so, read the entire stream
   * to a buffer and return the buffer.
   */
  tryBufferData(data) {
    throw new Error("tryBufferData not implemented.");
  }
  /**
   * Creates an HTTP client which uses the Node `http` and `https` packages
   * to issue requests.
   */
  createNodeHttpClient(agent2) {
    throw new Error("createNodeHttpClient not implemented.");
  }
  /**
   * Creates an HTTP client for issuing Stripe API requests which uses the Web
   * Fetch API.
   *
   * A fetch function can optionally be passed in as a parameter. If none is
   * passed, will default to the default `fetch` function in the global scope.
   */
  createFetchHttpClient(fetchFn) {
    return new FetchHttpClient(fetchFn);
  }
  /**
   * Creates an HTTP client using runtime-specific APIs.
   */
  createDefaultHttpClient() {
    throw new Error("createDefaultHttpClient not implemented.");
  }
  /**
   * Creates a CryptoProvider which uses the Node `crypto` package for its computations.
   */
  createNodeCryptoProvider() {
    throw new Error("createNodeCryptoProvider not implemented.");
  }
  /**
   * Creates a CryptoProvider which uses the SubtleCrypto interface of the Web Crypto API.
   */
  createSubtleCryptoProvider(subtleCrypto) {
    return new SubtleCryptoProvider(subtleCrypto);
  }
  createDefaultCryptoProvider() {
    throw new Error("createDefaultCryptoProvider not implemented.");
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/StripeEmitter.js
var _StripeEvent = class extends Event {
  static {
    __name(this, "_StripeEvent");
  }
  constructor(eventName, data) {
    super(eventName);
    this.data = data;
  }
};
var StripeEmitter = class {
  static {
    __name(this, "StripeEmitter");
  }
  constructor() {
    this.eventTarget = new EventTarget();
    this.listenerMapping = /* @__PURE__ */ new Map();
  }
  on(eventName, listener) {
    const listenerWrapper = /* @__PURE__ */ __name((event) => {
      listener(event.data);
    }, "listenerWrapper");
    this.listenerMapping.set(listener, listenerWrapper);
    return this.eventTarget.addEventListener(eventName, listenerWrapper);
  }
  removeListener(eventName, listener) {
    const listenerWrapper = this.listenerMapping.get(listener);
    this.listenerMapping.delete(listener);
    return this.eventTarget.removeEventListener(eventName, listenerWrapper);
  }
  once(eventName, listener) {
    const listenerWrapper = /* @__PURE__ */ __name((event) => {
      listener(event.data);
    }, "listenerWrapper");
    this.listenerMapping.set(listener, listenerWrapper);
    return this.eventTarget.addEventListener(eventName, listenerWrapper, {
      once: true
    });
  }
  emit(eventName, data) {
    return this.eventTarget.dispatchEvent(new _StripeEvent(eventName, data));
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/platform/WebPlatformFunctions.js
var WebPlatformFunctions = class extends PlatformFunctions {
  static {
    __name(this, "WebPlatformFunctions");
  }
  /** @override */
  createEmitter() {
    return new StripeEmitter();
  }
  /** @override */
  tryBufferData(data) {
    if (data.file.data instanceof ReadableStream) {
      throw new Error("Uploading a file as a stream is not supported in non-Node environments. Please open or upvote an issue at github.com/stripe/stripe-node if you use this, detailing your use-case.");
    }
    return Promise.resolve(data);
  }
  /** @override */
  createNodeHttpClient() {
    throw new Error("Stripe: `createNodeHttpClient()` is not available in non-Node environments. Please use `createFetchHttpClient()` instead.");
  }
  /** @override */
  createDefaultHttpClient() {
    return super.createFetchHttpClient();
  }
  /** @override */
  createNodeCryptoProvider() {
    throw new Error("Stripe: `createNodeCryptoProvider()` is not available in non-Node environments. Please use `createSubtleCryptoProvider()` instead.");
  }
  /** @override */
  createDefaultCryptoProvider() {
    return this.createSubtleCryptoProvider();
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/Decimal.js
var ROUNDING_PRESETS = {
  "ubb-usage-count": { mode: "significant-figures", value: 15 },
  "v1-api": { mode: "decimal-places", value: 12 }
};
var PLAIN_NOTATION_DIGIT_LIMIT = 30;
var MAX_EXPONENT = 1e6;
var DecimalImpl = class _DecimalImpl {
  static {
    __name(this, "DecimalImpl");
  }
  /**
   * Construct and normalise a decimal value.
   *
   * @param coefficient - The unscaled integer value.
   * @param exponent - The power-of-ten scale factor.
   *
   * @internal
   */
  constructor(coefficient, exponent) {
    const [normalizedCoef, normalizedExp] = _DecimalImpl.normalize(coefficient, exponent);
    this._coefficient = normalizedCoef;
    this._exponent = normalizedExp;
    Object.freeze(this);
  }
  /**
   * Strip trailing zeros from `coefficient`, incrementing `exponent`
   * for each zero removed. Zero always normalises to `(0n, 0)`.
   *
   * @param coefficient - Raw coefficient before normalisation.
   * @param exponent - Raw exponent before normalisation.
   * @returns A `[coefficient, exponent]` tuple with trailing zeros removed.
   *
   * @internal
   */
  static normalize(coefficient, exponent) {
    if (coefficient === 0n) {
      return [0n, 0];
    }
    let coef = coefficient;
    let exp = exponent;
    while (coef !== 0n && coef % 10n === 0n) {
      coef /= 10n;
      exp += 1;
    }
    return [coef, exp];
  }
  /**
   * Apply rounding to the result of an integer division.
   *
   * @remarks
   * BigInt division truncates toward zero. This helper inspects the
   * `remainder` to decide whether to adjust the truncated `quotient`
   * by ±1 according to the chosen {@link RoundDirection}.
   *
   * The rounding direction is derived from the signs of `remainder`
   * and `divisor`: when they agree the exact fractional part is
   * positive (the truncation point is below the true value, so +1
   * rounds to nearest); when they disagree the fractional part is
   * negative (−1 rounds to nearest).
   *
   * @param quotient - Truncated integer quotient (`dividend / divisor`).
   * @param remainder - Division remainder (`dividend % divisor`).
   * @param divisor - The divisor used in the division.
   * @param direction - The rounding strategy to apply.
   * @returns The rounded quotient.
   *
   * @internal
   */
  static roundDivision(quotient, remainder, divisor, direction) {
    if (remainder === 0n) {
      return quotient;
    }
    if (direction === "round-down") {
      return quotient;
    }
    const roundDir = remainder > 0n === divisor > 0n ? 1n : -1n;
    if (direction === "round-up") {
      return quotient + roundDir;
    }
    if (direction === "ceil") {
      return roundDir === 1n ? quotient + 1n : quotient;
    }
    if (direction === "floor") {
      return roundDir === -1n ? quotient - 1n : quotient;
    }
    const absRemainder = remainder < 0n ? -remainder : remainder;
    const absDivisor = divisor < 0n ? -divisor : divisor;
    const doubled = absRemainder * 2n;
    let cmp;
    if (doubled === absDivisor) {
      cmp = 0;
    } else if (doubled < absDivisor) {
      cmp = -1;
    } else {
      cmp = 1;
    }
    if (cmp < 0) {
      return quotient;
    }
    if (cmp > 0) {
      return quotient + roundDir;
    }
    if (direction === "half-up") {
      return quotient + roundDir;
    }
    if (direction === "half-down") {
      return quotient;
    }
    if (quotient % 2n === 0n) {
      return quotient;
    } else {
      return quotient + roundDir;
    }
  }
  // -------------------------------------------------------------------
  // Arithmetic
  // -------------------------------------------------------------------
  /**
   * Return the sum of this value and `other`.
   *
   * @param other - The addend.
   * @returns A new {@link Decimal} equal to `this + other`.
   *
   * @public
   */
  add(other) {
    const otherImpl = other;
    if (this._exponent === otherImpl._exponent) {
      return new _DecimalImpl(this._coefficient + otherImpl._coefficient, this._exponent);
    }
    if (this._exponent < otherImpl._exponent) {
      const scale = 10n ** BigInt(otherImpl._exponent - this._exponent);
      return new _DecimalImpl(this._coefficient + otherImpl._coefficient * scale, this._exponent);
    } else {
      const scale = 10n ** BigInt(this._exponent - otherImpl._exponent);
      return new _DecimalImpl(this._coefficient * scale + otherImpl._coefficient, otherImpl._exponent);
    }
  }
  /**
   * Return the difference of this value and `other`.
   *
   * @param other - The subtrahend.
   * @returns A new {@link Decimal} equal to `this - other`.
   *
   * @public
   */
  sub(other) {
    const otherImpl = other;
    if (this._exponent === otherImpl._exponent) {
      return new _DecimalImpl(this._coefficient - otherImpl._coefficient, this._exponent);
    }
    if (this._exponent < otherImpl._exponent) {
      const scale = 10n ** BigInt(otherImpl._exponent - this._exponent);
      return new _DecimalImpl(this._coefficient - otherImpl._coefficient * scale, this._exponent);
    } else {
      const scale = 10n ** BigInt(this._exponent - otherImpl._exponent);
      return new _DecimalImpl(this._coefficient * scale - otherImpl._coefficient, otherImpl._exponent);
    }
  }
  /**
   * Return the product of this value and `other`.
   *
   * @param other - The multiplicand.
   * @returns A new {@link Decimal} equal to `this × other`.
   *
   * @public
   */
  mul(other) {
    const otherImpl = other;
    return new _DecimalImpl(this._coefficient * otherImpl._coefficient, this._exponent + otherImpl._exponent);
  }
  /**
   * Return the quotient of this value divided by `other`.
   *
   * @remarks
   * Division scales the dividend to produce `precision` decimal digits
   * in the result, then applies integer division and rounds the
   * remainder according to `direction`.
   *
   * Division requires explicit rounding control — no invisible defaults
   * in financial code. For full precision use {@link DEFAULT_DIV_PRECISION}
   * (34, matching the IEEE 754 decimal128 coefficient size).
   *
   * @example
   * ```ts
   * Decimal.from('1').div(Decimal.from('3'), 5, 'half-up');   // "0.33333"
   * Decimal.from('5').div(Decimal.from('2'), 0, 'half-up');   // "3"
   * Decimal.from('5').div(Decimal.from('2'), 0, 'half-even'); // "2"
   * ```
   *
   * @param other - The divisor. Must not be zero.
   * @param precision - Maximum number of decimal digits in the result.
   * @param direction - How to round when the exact quotient cannot
   *   be represented at the requested precision.
   * @returns A new {@link Decimal} equal to `this ÷ other`, rounded to
   *   `precision` decimal places.
   * @throws {@link Error} if `other` is zero.
   * @throws {@link Error} if `precision` is negative or non-integer.
   *
   * @public
   */
  div(other, precision, direction) {
    if (precision < 0 || !Number.isInteger(precision)) {
      throw new Error("precision must be a non-negative integer");
    }
    const otherImpl = other;
    if (otherImpl._coefficient === 0n) {
      throw new Error("Division by zero");
    }
    const scale = this._exponent - otherImpl._exponent + precision;
    let quotient;
    let remainder;
    let roundingDivisor;
    if (scale >= 0) {
      const scaledDividend = this._coefficient * 10n ** BigInt(scale);
      quotient = scaledDividend / otherImpl._coefficient;
      remainder = scaledDividend % otherImpl._coefficient;
      roundingDivisor = otherImpl._coefficient;
    } else {
      const scaledDivisor = otherImpl._coefficient * 10n ** BigInt(-scale);
      quotient = this._coefficient / scaledDivisor;
      remainder = this._coefficient % scaledDivisor;
      roundingDivisor = scaledDivisor;
    }
    const roundedQuotient = _DecimalImpl.roundDivision(quotient, remainder, roundingDivisor, direction);
    return new _DecimalImpl(roundedQuotient, -precision);
  }
  // -------------------------------------------------------------------
  // Comparison
  // -------------------------------------------------------------------
  /**
   * Three-way comparison of this value with `other`.
   *
   * @example
   * ```ts
   * const a = Decimal.from('1.5');
   * const b = Decimal.from('2');
   * a.cmp(b); // -1
   * b.cmp(a); //  1
   * a.cmp(a); //  0
   * ```
   *
   * @param other - The value to compare against.
   * @returns `-1` if `this \< other`, `0` if equal, `1` if `this \> other`.
   *
   * @public
   */
  cmp(other) {
    const otherImpl = other;
    if (this._exponent === otherImpl._exponent) {
      if (this._coefficient < otherImpl._coefficient)
        return -1;
      if (this._coefficient > otherImpl._coefficient)
        return 1;
      return 0;
    }
    if (this._exponent < otherImpl._exponent) {
      const scale = 10n ** BigInt(otherImpl._exponent - this._exponent);
      const scaledOther = otherImpl._coefficient * scale;
      if (this._coefficient < scaledOther)
        return -1;
      if (this._coefficient > scaledOther)
        return 1;
      return 0;
    } else {
      const scale = 10n ** BigInt(this._exponent - otherImpl._exponent);
      const scaledThis = this._coefficient * scale;
      if (scaledThis < otherImpl._coefficient)
        return -1;
      if (scaledThis > otherImpl._coefficient)
        return 1;
      return 0;
    }
  }
  /**
   * Return `true` if this value is numerically equal to `other`.
   *
   * @param other - The value to compare against.
   * @returns `true` if `this === other` in value, `false` otherwise.
   *
   * @public
   */
  eq(other) {
    return this.cmp(other) === 0;
  }
  /**
   * Return `true` if this value is strictly less than `other`.
   *
   * @param other - The value to compare against.
   * @returns `true` if `this \< other`, `false` otherwise.
   *
   * @public
   */
  lt(other) {
    return this.cmp(other) === -1;
  }
  /**
   * Return `true` if this value is less than or equal to `other`.
   *
   * @param other - The value to compare against.
   * @returns `true` if `this ≤ other`, `false` otherwise.
   *
   * @public
   */
  lte(other) {
    return this.cmp(other) <= 0;
  }
  /**
   * Return `true` if this value is strictly greater than `other`.
   *
   * @param other - The value to compare against.
   * @returns `true` if `this \> other`, `false` otherwise.
   *
   * @public
   */
  gt(other) {
    return this.cmp(other) === 1;
  }
  /**
   * Return `true` if this value is greater than or equal to `other`.
   *
   * @param other - The value to compare against.
   * @returns `true` if `this ≥ other`, `false` otherwise.
   *
   * @public
   */
  gte(other) {
    return this.cmp(other) >= 0;
  }
  // -------------------------------------------------------------------
  // Predicates
  // -------------------------------------------------------------------
  /**
   * Return `true` if this value is exactly zero.
   *
   * @returns `true` if the value is zero, `false` otherwise.
   *
   * @public
   */
  isZero() {
    return this._coefficient === 0n;
  }
  /**
   * Return `true` if this value is strictly less than zero.
   *
   * @returns `true` if negative, `false` if zero or positive.
   *
   * @public
   */
  isNegative() {
    return this._coefficient < 0n;
  }
  /**
   * Return `true` if this value is strictly greater than zero.
   *
   * @returns `true` if positive, `false` if zero or negative.
   *
   * @public
   */
  isPositive() {
    return this._coefficient > 0n;
  }
  // -------------------------------------------------------------------
  // Unary operations
  // -------------------------------------------------------------------
  /**
   * Return the additive inverse of this value.
   *
   * @returns A new {@link Decimal} equal to `-this`.
   *
   * @public
   */
  neg() {
    return new _DecimalImpl(-this._coefficient, this._exponent);
  }
  /**
   * Return the absolute value.
   *
   * @returns A new {@link Decimal} equal to `|this|`. If this value is
   *   already non-negative, returns `this` (no allocation).
   *
   * @public
   */
  abs() {
    if (this._coefficient < 0n) {
      return new _DecimalImpl(-this._coefficient, this._exponent);
    }
    return this;
  }
  // -------------------------------------------------------------------
  // Rounding
  // -------------------------------------------------------------------
  /**
   * Round this value to a specified precision.
   *
   * @remarks
   * **Rounding directions** (IEEE 754-2019 §4.3):
   *
   * | Direction      | Behavior                                       |
   * | -------------- | ---------------------------------------------- |
   * | `'ceil'`       |  1.1→2, -1.1→-1, 1.0→1 (toward +∞)             |
   * | `'floor'`      |  1.9→1, -1.1→-2, 1.0→1 (toward -∞)             |
   * | `'round-down'` |  1.9→1, -1.9→-1 (toward zero / truncate)       |
   * | `'round-up'`   |  1.1→2, -1.1→-2 (away from zero)               |
   * | `'half-up'`    |  0.5→1, 1.5→2, -0.5→-1 (ties away from zero)   |
   * | `'half-down'`  |  0.5→0, 1.5→1, -0.5→0 (ties toward zero)       |
   * | `'half-even'`  |  0.5→0, 1.5→2, 2.5→2, 3.5→4 (ties to even)     |
   *
   * **Precision** is specified as a {@link DecimalRoundingOptions} object
   * or a preset name from {@link DecimalRoundingPresets}:
   *
   * @example
   * ```ts
   * // Using a preset
   * amount.round('half-even', 'v1-api');
   *
   * // Using explicit options
   * amount.round('half-even', { mode: 'decimal-places', value: 2 });
   * amount.round('half-up', { mode: 'significant-figures', value: 4 });
   * ```
   *
   * @param direction - How to round.
   * @param options - A {@link DecimalRoundingOptions} object or key of {@link DecimalRoundingPresets}.
   * @returns A new {@link Decimal} rounded to the specified precision.
   * @throws {@link Error} if `options.value` is negative or non-integer.
   * @throws {@link Error} if the preset name is not recognized.
   *
   * @public
   */
  round(direction, options) {
    const resolved = typeof options === "string" ? (
      // Declaration merging allows consumers to add keys at compile time, but
      // ROUNDING_PRESETS only knows about built-in keys at runtime.  The double
      // cast through `unknown` is intentional: we want an undefined-safe lookup
      // so the runtime guard below can produce a clear error for unrecognised
      // (e.g. declaration-merged) preset names that were not also added to
      // ROUNDING_PRESETS.
      ROUNDING_PRESETS[options]
    ) : options;
    if (resolved === void 0) {
      throw new Error(`Unknown rounding preset: "${options}"`);
    }
    if (resolved.value < 0 || !Number.isInteger(resolved.value)) {
      throw new Error("DecimalRoundingOptions.value must be a non-negative integer");
    }
    if (resolved.mode === "decimal-places") {
      const fixed = this.toFixed(resolved.value, direction);
      return Decimal.from(fixed);
    }
    if (this._coefficient === 0n) {
      return this;
    }
    const coeffStr = this._coefficient < 0n ? (-this._coefficient).toString() : this._coefficient.toString();
    const currentSigFigs = coeffStr.length;
    if (resolved.value === 0) {
      return Decimal.zero;
    }
    if (currentSigFigs <= resolved.value) {
      return this;
    }
    const digitsToTrim = currentSigFigs - resolved.value;
    const divisor = 10n ** BigInt(digitsToTrim);
    const quotient = this._coefficient / divisor;
    const remainder = this._coefficient % divisor;
    const rounded = _DecimalImpl.roundDivision(quotient, remainder, divisor, direction);
    return new _DecimalImpl(rounded, this._exponent + digitsToTrim);
  }
  // -------------------------------------------------------------------
  // Conversion / serialisation
  // -------------------------------------------------------------------
  /**
   * Return a human-readable string representation.
   *
   * @remarks
   * Plain notation for values whose digit count is at most 30, and
   * scientific notation (`1.23E+40`) for larger values. Trailing zeros
   * are never present because the internal representation is normalised.
   *
   * @public
   */
  toString() {
    if (this._coefficient === 0n) {
      return "0";
    }
    const coeffStr = this._coefficient.toString();
    const isNeg = coeffStr.startsWith("-");
    const absCoeffStr = isNeg ? coeffStr.slice(1) : coeffStr;
    if (this._exponent < 0) {
      const decimalPlaces = -this._exponent;
      const leadingZeroCount = decimalPlaces >= absCoeffStr.length ? decimalPlaces - absCoeffStr.length : 0;
      if (leadingZeroCount > PLAIN_NOTATION_DIGIT_LIMIT) {
        if (absCoeffStr.length === 1) {
          return `${coeffStr}E${String(this._exponent)}`;
        }
        const intPart = absCoeffStr[0] ?? "";
        const fracPart = absCoeffStr.slice(1);
        const adjustedExp = this._exponent + absCoeffStr.length - 1;
        return `${isNeg ? "-" : ""}${intPart}.${fracPart}E${String(adjustedExp)}`;
      }
      if (decimalPlaces >= absCoeffStr.length) {
        const leadingZeros = "0".repeat(decimalPlaces - absCoeffStr.length);
        return `${isNeg ? "-" : ""}0.${leadingZeros}${absCoeffStr}`;
      } else {
        const integerPart = absCoeffStr.slice(0, absCoeffStr.length - decimalPlaces);
        const fractionalPart = absCoeffStr.slice(absCoeffStr.length - decimalPlaces);
        return `${isNeg ? "-" : ""}${integerPart}.${fractionalPart}`;
      }
    }
    const plainLength = absCoeffStr.length + this._exponent;
    if (plainLength <= PLAIN_NOTATION_DIGIT_LIMIT) {
      if (this._exponent === 0) {
        return coeffStr;
      }
      const trailingZeros = "0".repeat(this._exponent);
      return `${isNeg ? "-" : ""}${absCoeffStr}${trailingZeros}`;
    } else {
      if (absCoeffStr.length === 1) {
        return `${coeffStr}E+${String(this._exponent)}`;
      }
      const integerPart = absCoeffStr[0] ?? "";
      const fractionalPart = absCoeffStr.slice(1);
      const adjustedExponent = this._exponent + absCoeffStr.length - 1;
      return `${isNeg ? "-" : ""}${integerPart}.${fractionalPart}E+${String(adjustedExponent)}`;
    }
  }
  /**
   * Return the JSON-serialisable representation.
   *
   * @remarks
   * Returns a plain string matching the Stripe API convention where
   * decimal values are serialised as strings in JSON. Called
   * automatically by `JSON.stringify`.
   *
   * @public
   */
  toJSON() {
    return this.toString();
  }
  /**
   * Convert to a JavaScript `number`.
   *
   * @remarks
   * This is an explicit, intentionally lossy conversion. Use it only
   * when you need a numeric value for display or interop with APIs
   * that require `number`. Prefer {@link Decimal.toString | toString}
   * or {@link Decimal.toFixed | toFixed} for lossless output.
   *
   * @public
   */
  toNumber() {
    return Number(this.toString());
  }
  /**
   * Format this value as a fixed-point string with exactly
   * `decimalPlaces` digits after the decimal point.
   *
   * @remarks
   * Values are rounded according to `direction` when the internal
   * precision exceeds the requested number of decimal places.
   * The rounding direction is always required — no invisible defaults
   * in financial code.
   *
   * @example
   * ```ts
   * Decimal.from('1.235').toFixed(2, 'half-up');   // "1.24"
   * Decimal.from('1.225').toFixed(2, 'half-even'); // "1.22"
   * Decimal.from('42').toFixed(3, 'half-up');      // "42.000"
   * ```
   *
   * @param decimalPlaces - Number of digits after the decimal point.
   *   Must be a non-negative integer.
   * @param direction - How to round when truncating excess digits.
   * @returns A string with exactly `decimalPlaces` fractional digits.
   * @throws {@link Error} if `decimalPlaces` is negative or non-integer.
   *
   * @public
   */
  toFixed(decimalPlaces, direction) {
    if (decimalPlaces < 0 || !Number.isInteger(decimalPlaces)) {
      throw new Error("decimalPlaces must be a non-negative integer");
    }
    const formatFixed = /* @__PURE__ */ __name((coef) => {
      const coeffStr = coef.toString();
      const isNeg = coeffStr.startsWith("-");
      const absCoeffStr = isNeg ? coeffStr.slice(1) : coeffStr;
      if (decimalPlaces === 0) {
        return coeffStr;
      }
      if (decimalPlaces >= absCoeffStr.length) {
        const leadingZeros = "0".repeat(decimalPlaces - absCoeffStr.length);
        return `${isNeg ? "-" : ""}0.${leadingZeros}${absCoeffStr}`;
      } else {
        const integerPart = absCoeffStr.slice(0, absCoeffStr.length - decimalPlaces);
        const fractionalPart = absCoeffStr.slice(absCoeffStr.length - decimalPlaces);
        return `${isNeg ? "-" : ""}${integerPart}.${fractionalPart}`;
      }
    }, "formatFixed");
    const targetExponent = -decimalPlaces;
    if (this._exponent === targetExponent) {
      return formatFixed(this._coefficient);
    }
    if (this._exponent < targetExponent) {
      const scaleDiff = targetExponent - this._exponent;
      const divisor = 10n ** BigInt(scaleDiff);
      const quotient = this._coefficient / divisor;
      const remainder = this._coefficient % divisor;
      const rounded = _DecimalImpl.roundDivision(quotient, remainder, divisor, direction);
      return formatFixed(rounded);
    } else {
      const scaleDiff = this._exponent - targetExponent;
      const scaled = this._coefficient * 10n ** BigInt(scaleDiff);
      return formatFixed(scaled);
    }
  }
  /**
   * Return a string primitive when the runtime coerces the value.
   *
   * @remarks
   * Deliberately returns a `string` (not a `number`) to discourage
   * silent precision loss through implicit arithmetic coercion.
   * When used in a numeric context (for example, `+myDecimal`), the
   * JavaScript runtime will first call this method and then coerce
   * the resulting string to a `number`, which may lose precision.
   * Callers should prefer the explicit
   * {@link Decimal.toNumber | toNumber} method when an IEEE 754
   * `number` is required.
   *
   * @public
   */
  valueOf() {
    return this.toString();
  }
};
var Decimal = {
  /**
   * Create a {@link Decimal} from a string, number, or bigint.
   *
   * @remarks
   * - **string**: Parsed as a decimal literal. Accepts an optional sign,
   *   integer digits, an optional fractional part, and an optional `e`/`E`
   *   exponent. Leading/trailing whitespace is trimmed.
   * - **number**: Must be finite. Converted via `Number.prototype.toString()`
   *   then parsed, so `Decimal.from(0.1)` produces `"0.1"` (not the
   *   53-bit binary approximation).
   * - **bigint**: Treated as an integer with exponent 0.
   *
   * @example
   * ```ts
   * Decimal.from('1.23');   // string
   * Decimal.from(42);       // number
   * Decimal.from(100n);     // bigint
   * Decimal.from('1.5e3');  // scientific notation → 1500
   * ```
   *
   * @param value - The value to convert.
   * @returns A new frozen {@link Decimal} instance.
   * @throws {@link Error} if `value` is a non-finite number, an empty
   *   string, or a string that does not match the decimal literal grammar.
   *
   * @public
   */
  from(value) {
    if (typeof value === "bigint") {
      return new DecimalImpl(value, 0);
    }
    if (typeof value === "number") {
      if (!Number.isFinite(value)) {
        throw new Error("Number must be finite");
      }
      return Decimal.from(value.toString());
    }
    const trimmed = value.trim();
    if (trimmed === "") {
      throw new Error("Cannot parse empty string as Decimal");
    }
    const match = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(trimmed);
    if (!match) {
      throw new Error(`Invalid decimal string: ${value}`);
    }
    const sign = match[1] === "-" ? -1n : 1n;
    const integerPart = match[2] ?? "";
    const fractionalPart = match[3] ?? "";
    const exponentPart = match[4] ? Number(match[4]) : 0;
    if (!Number.isSafeInteger(exponentPart) || exponentPart > MAX_EXPONENT || exponentPart < -MAX_EXPONENT) {
      throw new Error(`Exponent out of range: ${String(match[4])} exceeds safe integer bounds`);
    }
    const coefficientStr = integerPart + fractionalPart;
    const coefficient = sign * BigInt(coefficientStr);
    const exponent = exponentPart - fractionalPart.length;
    if (!Number.isSafeInteger(exponent) || exponent > MAX_EXPONENT || exponent < -MAX_EXPONENT) {
      throw new Error(`Computed exponent out of range: ${String(exponent)} exceeds safe integer bounds`);
    }
    return new DecimalImpl(coefficient, exponent);
  },
  /**
   * The {@link Decimal} value representing zero.
   *
   * @remarks
   * Pre-allocated singleton — prefer `Decimal.zero` over
   * `Decimal.from(0)` to avoid an unnecessary allocation.
   *
   * @public
   */
  zero: new DecimalImpl(0n, 0)
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/Error.js
var Error_exports = {};
__export(Error_exports, {
  AlreadyCanceledError: () => AlreadyCanceledError,
  BlockedByStripeError: () => BlockedByStripeError,
  CannotProceedError: () => CannotProceedError,
  CapabilityNotEnabledError: () => CapabilityNotEnabledError,
  ControlledByAlternateResourceError: () => ControlledByAlternateResourceError,
  FeatureNotEnabledError: () => FeatureNotEnabledError,
  FinancialAccountNotOpenError: () => FinancialAccountNotOpenError,
  FxQuoteNeedsRefreshError: () => FxQuoteNeedsRefreshError,
  InsufficientFundsError: () => InsufficientFundsError,
  InvalidPaymentMethodError: () => InvalidPaymentMethodError,
  InvalidPayoutMethodError: () => InvalidPayoutMethodError,
  InvalidVaultedCredentialError: () => InvalidVaultedCredentialError,
  NotCancelableError: () => NotCancelableError,
  QuotaExceededError: () => QuotaExceededError,
  RateLimitError: () => RateLimitError,
  RecipientNotNotifiableError: () => RecipientNotNotifiableError,
  StripeAPIError: () => StripeAPIError,
  StripeAuthenticationError: () => StripeAuthenticationError,
  StripeCardError: () => StripeCardError,
  StripeConnectionError: () => StripeConnectionError,
  StripeError: () => StripeError,
  StripeIdempotencyError: () => StripeIdempotencyError,
  StripeInvalidClientError: () => StripeInvalidClientError,
  StripeInvalidGrantError: () => StripeInvalidGrantError,
  StripeInvalidRequestError: () => StripeInvalidRequestError,
  StripeInvalidScopeError: () => StripeInvalidScopeError,
  StripeOAuthError: () => StripeOAuthError,
  StripeOAuthInvalidRequestError: () => StripeOAuthInvalidRequestError,
  StripePermissionError: () => StripePermissionError,
  StripeRateLimitError: () => StripeRateLimitError,
  StripeSignatureVerificationError: () => StripeSignatureVerificationError,
  StripeUnsupportedGrantTypeError: () => StripeUnsupportedGrantTypeError,
  StripeUnsupportedResponseTypeError: () => StripeUnsupportedResponseTypeError,
  TemporarySessionExpiredError: () => TemporarySessionExpiredError,
  VerificationAttemptFailedError: () => VerificationAttemptFailedError,
  VerificationExpiredError: () => VerificationExpiredError,
  VerificationNotInitiatedError: () => VerificationNotInitiatedError,
  generateOAuthError: () => generateOAuthError,
  generateV1Error: () => generateV1Error,
  generateV2Error: () => generateV2Error
});
var generateV1Error = /* @__PURE__ */ __name((rawStripeError) => {
  const statusCode = rawStripeError.statusCode;
  if (statusCode === 429 || statusCode === 400 && rawStripeError.code === "rate_limit") {
    return new StripeRateLimitError(rawStripeError);
  }
  if (statusCode === 400 || statusCode === 404) {
    if (rawStripeError.type === "idempotency_error") {
      return new StripeIdempotencyError(rawStripeError);
    }
    return new StripeInvalidRequestError(rawStripeError);
  }
  if (statusCode === 401) {
    return new StripeAuthenticationError(rawStripeError);
  }
  if (statusCode === 402) {
    return new StripeCardError(rawStripeError);
  }
  if (statusCode === 403) {
    return new StripePermissionError(rawStripeError);
  }
  return new StripeAPIError(rawStripeError);
}, "generateV1Error");
var generateOAuthError = /* @__PURE__ */ __name((rawStripeError) => {
  const oauthType = rawStripeError.type;
  switch (oauthType) {
    case "invalid_grant":
      return new StripeInvalidGrantError(rawStripeError);
    case "invalid_client":
      return new StripeInvalidClientError(rawStripeError);
    case "invalid_request":
      return new StripeOAuthInvalidRequestError(rawStripeError);
    case "invalid_scope":
      return new StripeInvalidScopeError(rawStripeError);
    case "unsupported_grant_type":
      return new StripeUnsupportedGrantTypeError(rawStripeError);
    case "unsupported_response_type":
      return new StripeUnsupportedResponseTypeError(rawStripeError);
    default:
      return new StripeOAuthError(rawStripeError);
  }
}, "generateOAuthError");
var generateV2Error = /* @__PURE__ */ __name((rawStripeError) => {
  switch (rawStripeError.type) {
    case "idempotency_error":
      return new StripeIdempotencyError(rawStripeError);
    // switchCases: The beginning of the section generated from our OpenAPI spec
    case "already_canceled":
      return new AlreadyCanceledError(rawStripeError);
    case "blocked_by_stripe":
      return new BlockedByStripeError(rawStripeError);
    case "cannot_proceed":
      return new CannotProceedError(rawStripeError);
    case "capability_not_enabled":
      return new CapabilityNotEnabledError(rawStripeError);
    case "controlled_by_alternate_resource":
      return new ControlledByAlternateResourceError(rawStripeError);
    case "feature_not_enabled":
      return new FeatureNotEnabledError(rawStripeError);
    case "financial_account_not_open":
      return new FinancialAccountNotOpenError(rawStripeError);
    case "fx_quote_needs_refresh":
      return new FxQuoteNeedsRefreshError(rawStripeError);
    case "insufficient_funds":
      return new InsufficientFundsError(rawStripeError);
    case "invalid_payment_method":
      return new InvalidPaymentMethodError(rawStripeError);
    case "invalid_payout_method":
      return new InvalidPayoutMethodError(rawStripeError);
    case "invalid_vaulted_credential":
      return new InvalidVaultedCredentialError(rawStripeError);
    case "not_cancelable":
      return new NotCancelableError(rawStripeError);
    case "quota_exceeded":
      return new QuotaExceededError(rawStripeError);
    case "rate_limit":
      return new RateLimitError(rawStripeError);
    case "recipient_not_notifiable":
      return new RecipientNotNotifiableError(rawStripeError);
    case "temporary_session_expired":
      return new TemporarySessionExpiredError(rawStripeError);
    case "verification_attempt_failed":
      return new VerificationAttemptFailedError(rawStripeError);
    case "verification_expired":
      return new VerificationExpiredError(rawStripeError);
    case "verification_not_initiated":
      return new VerificationNotInitiatedError(rawStripeError);
  }
  switch (rawStripeError.code) {
    case "invalid_fields":
      return new StripeInvalidRequestError(rawStripeError);
  }
  return generateV1Error(rawStripeError);
}, "generateV2Error");
var StripeError = class extends Error {
  static {
    __name(this, "StripeError");
  }
  // errorProperties: The end of the section generated from our OpenAPI spec
  constructor(raw = {}, type = null) {
    super(raw.message);
    this.type = type || this.constructor.name;
    this.raw = raw;
    this.rawType = raw.type;
    this.detail = raw.detail;
    this.headers = raw.headers;
    this.requestId = raw.requestId;
    this.statusCode = raw.statusCode;
    this.message = raw.message ?? "";
    this.userMessage = raw.user_message;
    this.advice_code = raw.advice_code;
    this.charge = raw.charge;
    this.code = raw.code;
    this.decline_code = raw.decline_code;
    this.doc_url = raw.doc_url;
    this.network_advice_code = raw.network_advice_code;
    this.network_decline_code = raw.network_decline_code;
    this.param = raw.param;
    this.payment_intent = raw.payment_intent;
    this.payment_method = raw.payment_method;
    this.payment_method_type = raw.payment_method_type;
    this.request_log_url = raw.request_log_url;
    this.setup_intent = raw.setup_intent;
    this.source = raw.source;
    this.user_message = raw.user_message;
  }
};
StripeError.generate = generateV1Error;
var StripeCardError = class extends StripeError {
  static {
    __name(this, "StripeCardError");
  }
  constructor(raw = {}) {
    super(raw, "StripeCardError");
    this.decline_code = raw.decline_code ?? "";
  }
};
var StripeInvalidRequestError = class extends StripeError {
  static {
    __name(this, "StripeInvalidRequestError");
  }
  constructor(raw = {}) {
    super(raw, "StripeInvalidRequestError");
  }
};
var StripeAPIError = class extends StripeError {
  static {
    __name(this, "StripeAPIError");
  }
  constructor(raw = {}) {
    super(raw, "StripeAPIError");
  }
};
var StripeAuthenticationError = class extends StripeError {
  static {
    __name(this, "StripeAuthenticationError");
  }
  constructor(raw = {}) {
    super(raw, "StripeAuthenticationError");
  }
};
var StripePermissionError = class extends StripeError {
  static {
    __name(this, "StripePermissionError");
  }
  constructor(raw = {}) {
    super(raw, "StripePermissionError");
  }
};
var StripeRateLimitError = class extends StripeError {
  static {
    __name(this, "StripeRateLimitError");
  }
  constructor(raw = {}) {
    super(raw, "StripeRateLimitError");
  }
};
var StripeConnectionError = class extends StripeError {
  static {
    __name(this, "StripeConnectionError");
  }
  constructor(raw = {}) {
    super(raw, "StripeConnectionError");
  }
};
var StripeSignatureVerificationError = class extends StripeError {
  static {
    __name(this, "StripeSignatureVerificationError");
  }
  constructor(header, payload, raw = {}) {
    super(raw, "StripeSignatureVerificationError");
    this.header = header;
    this.payload = payload;
  }
};
var StripeIdempotencyError = class extends StripeError {
  static {
    __name(this, "StripeIdempotencyError");
  }
  constructor(raw = {}) {
    super(raw, "StripeIdempotencyError");
  }
};
var StripeOAuthError = class extends StripeError {
  static {
    __name(this, "StripeOAuthError");
  }
  constructor(raw = {}, type = "StripeOAuthError") {
    super(raw, type);
  }
};
var StripeInvalidGrantError = class extends StripeOAuthError {
  static {
    __name(this, "StripeInvalidGrantError");
  }
  constructor(raw = {}) {
    super(raw, "StripeInvalidGrantError");
  }
};
var StripeInvalidClientError = class extends StripeOAuthError {
  static {
    __name(this, "StripeInvalidClientError");
  }
  constructor(raw = {}) {
    super(raw, "StripeInvalidClientError");
  }
};
var StripeOAuthInvalidRequestError = class extends StripeOAuthError {
  static {
    __name(this, "StripeOAuthInvalidRequestError");
  }
  constructor(raw = {}) {
    super(raw, "StripeOAuthInvalidRequestError");
  }
};
var StripeInvalidScopeError = class extends StripeOAuthError {
  static {
    __name(this, "StripeInvalidScopeError");
  }
  constructor(raw = {}) {
    super(raw, "StripeInvalidScopeError");
  }
};
var StripeUnsupportedGrantTypeError = class extends StripeOAuthError {
  static {
    __name(this, "StripeUnsupportedGrantTypeError");
  }
  constructor(raw = {}) {
    super(raw, "StripeUnsupportedGrantTypeError");
  }
};
var StripeUnsupportedResponseTypeError = class extends StripeOAuthError {
  static {
    __name(this, "StripeUnsupportedResponseTypeError");
  }
  constructor(raw = {}) {
    super(raw, "StripeUnsupportedResponseTypeError");
  }
};
var AlreadyCanceledError = class extends StripeError {
  static {
    __name(this, "AlreadyCanceledError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "AlreadyCanceledError");
  }
};
var BlockedByStripeError = class extends StripeError {
  static {
    __name(this, "BlockedByStripeError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "BlockedByStripeError");
  }
};
var CannotProceedError = class extends StripeError {
  static {
    __name(this, "CannotProceedError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "CannotProceedError");
    this.reason = this.raw.reason;
  }
};
var CapabilityNotEnabledError = class extends StripeError {
  static {
    __name(this, "CapabilityNotEnabledError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "CapabilityNotEnabledError");
  }
};
var ControlledByAlternateResourceError = class extends StripeError {
  static {
    __name(this, "ControlledByAlternateResourceError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "ControlledByAlternateResourceError");
  }
};
var FeatureNotEnabledError = class extends StripeError {
  static {
    __name(this, "FeatureNotEnabledError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "FeatureNotEnabledError");
  }
};
var FinancialAccountNotOpenError = class extends StripeError {
  static {
    __name(this, "FinancialAccountNotOpenError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "FinancialAccountNotOpenError");
  }
};
var FxQuoteNeedsRefreshError = class extends StripeError {
  static {
    __name(this, "FxQuoteNeedsRefreshError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "FxQuoteNeedsRefreshError");
  }
};
var InsufficientFundsError = class extends StripeError {
  static {
    __name(this, "InsufficientFundsError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "InsufficientFundsError");
  }
};
var InvalidPaymentMethodError = class extends StripeError {
  static {
    __name(this, "InvalidPaymentMethodError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "InvalidPaymentMethodError");
    this.invalid_param = this.raw.invalid_param;
  }
};
var InvalidPayoutMethodError = class extends StripeError {
  static {
    __name(this, "InvalidPayoutMethodError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "InvalidPayoutMethodError");
  }
};
var InvalidVaultedCredentialError = class extends StripeError {
  static {
    __name(this, "InvalidVaultedCredentialError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "InvalidVaultedCredentialError");
    this.invalid_param = this.raw.invalid_param;
  }
};
var NotCancelableError = class extends StripeError {
  static {
    __name(this, "NotCancelableError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "NotCancelableError");
  }
};
var QuotaExceededError = class extends StripeError {
  static {
    __name(this, "QuotaExceededError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "QuotaExceededError");
  }
};
var RateLimitError = class extends StripeError {
  static {
    __name(this, "RateLimitError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "RateLimitError");
  }
};
var RecipientNotNotifiableError = class extends StripeError {
  static {
    __name(this, "RecipientNotNotifiableError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "RecipientNotNotifiableError");
  }
};
var TemporarySessionExpiredError = class extends StripeError {
  static {
    __name(this, "TemporarySessionExpiredError");
  }
  constructor(rawStripeError = {}) {
    super(rawStripeError, "TemporarySessionExpiredError");
  }
};
var VerificationAttemptFailedError = class extends StripeError {
  static {
    __name(this, "VerificationAttemptFailedError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "VerificationAttemptFailedError");
    this.verification_status = this.raw.verification_status;
  }
};
var VerificationExpiredError = class extends StripeError {
  static {
    __name(this, "VerificationExpiredError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "VerificationExpiredError");
    this.verification_status = this.raw.verification_status;
  }
};
var VerificationNotInitiatedError = class extends StripeError {
  static {
    __name(this, "VerificationNotInitiatedError");
  }
  constructor(rawStripeError) {
    super(rawStripeError, "VerificationNotInitiatedError");
    this.verification_status = this.raw.verification_status;
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/RequestSender.js
var STRIPE_NOTICE_SUPPRESSION_MESSAGE = "To suppress Stripe notices in test and sandbox environments, set the STRIPE_SUPPRESS_NOTICES environment variable to true.";
var RequestSender = class _RequestSender {
  static {
    __name(this, "RequestSender");
  }
  constructor(stripe, maxBufferedRequestMetric) {
    this._stripe = stripe;
    this._maxBufferedRequestMetric = maxBufferedRequestMetric;
  }
  _normalizeStripeContext(optsContext, clientContext) {
    if (optsContext) {
      return optsContext.toString() || null;
    }
    return clientContext?.toString() || null;
  }
  _addHeadersDirectlyToObject(obj, headers2) {
    obj.requestId = headers2["request-id"];
    obj.stripeAccount = obj.stripeAccount || headers2["stripe-account"];
    obj.apiVersion = obj.apiVersion || headers2["stripe-version"];
    obj.idempotencyKey = obj.idempotencyKey || headers2["idempotency-key"];
  }
  _makeResponseEvent(requestEvent, statusCode, headers2) {
    const requestEndTime = Date.now();
    const requestDurationMs = requestEndTime - requestEvent.request_start_time;
    return removeNullish({
      api_version: headers2["stripe-version"],
      account: headers2["stripe-account"],
      idempotency_key: headers2["idempotency-key"],
      method: requestEvent.method,
      path: requestEvent.path,
      status: statusCode,
      request_id: this._getRequestId(headers2),
      elapsed: requestDurationMs,
      request_start_time: requestEvent.request_start_time,
      request_end_time: requestEndTime
    });
  }
  _getRequestId(headers2) {
    return headers2["request-id"];
  }
  _emitStripeNotice(headers2) {
    const notice = headers2["stripe-notice"];
    if (!notice) {
      return;
    }
    const aiAgent = this._stripe.getConstant("AI_AGENT");
    const suppressionValue = this._stripe._platformFunctions.getEnv()?.STRIPE_SUPPRESS_NOTICES?.toLowerCase();
    const shouldSuppress = !aiAgent && suppressionValue === "true";
    if (shouldSuppress) {
      return;
    }
    const noticeMessage = typeof notice === "string" ? notice : notice[0];
    this._stripe._platformFunctions.emitWarning(aiAgent ? noticeMessage : `${noticeMessage}
${STRIPE_NOTICE_SUPPRESSION_MESSAGE}`);
  }
  /**
   * Used by methods with spec.streaming === true. For these methods, we do not
   * buffer successful responses into memory or do parse them into stripe
   * objects, we delegate that all of that to the user and pass back the raw
   * http.Response object to the callback.
   *
   * (Unsuccessful responses shouldn't make it here, they should
   * still be buffered/parsed and handled by _jsonResponseHandler -- see
   * makeRequest)
   */
  _streamingResponseHandler(requestEvent, usage, callback) {
    return (res) => {
      const headers2 = res.getHeaders();
      this._emitStripeNotice(headers2);
      const streamCompleteCallback = /* @__PURE__ */ __name(() => {
        const responseEvent = this._makeResponseEvent(requestEvent, res.getStatusCode(), headers2);
        this._stripe._emitter.emit("response", responseEvent);
        this._recordRequestMetrics(this._getRequestId(headers2), responseEvent.elapsed, usage);
      }, "streamCompleteCallback");
      const stream = res.toStream(streamCompleteCallback);
      this._addHeadersDirectlyToObject(stream, headers2);
      return callback(null, stream);
    };
  }
  /**
   * Default handler for Stripe responses. Buffers the response into memory,
   * parses the JSON and returns it (i.e. passes it to the callback) if there
   * is no "error" field. Otherwise constructs/passes an appropriate Error.
   */
  _jsonResponseHandler(requestEvent, apiMode, usage, timeout, requestRetries, callback) {
    return (res) => {
      const headers2 = res.getHeaders();
      this._emitStripeNotice(headers2);
      const requestId = this._getRequestId(headers2);
      const statusCode = res.getStatusCode();
      const responseEvent = this._makeResponseEvent(requestEvent, statusCode, headers2);
      res.toJSON().then((jsonResponse) => {
        if (this._stripe.getEmitEventBodiesEnabled()) {
          responseEvent.body = jsonResponse;
        }
        if (jsonResponse.error) {
          const isOAuth = typeof jsonResponse.error === "string";
          if (isOAuth) {
            jsonResponse.error = {
              type: jsonResponse.error,
              message: jsonResponse.error_description
            };
          }
          jsonResponse.error.headers = headers2;
          jsonResponse.error.statusCode = statusCode;
          jsonResponse.error.requestId = requestId;
          let err;
          if (isOAuth) {
            err = generateOAuthError(jsonResponse.error);
          } else if (apiMode === "v2") {
            err = generateV2Error(jsonResponse.error);
          } else {
            err = generateV1Error(jsonResponse.error);
          }
          throw err;
        }
        return jsonResponse;
      }, (e) => {
        if (this._stripe.getEmitEventBodiesEnabled() && e.rawBody) {
          responseEvent.body = e.rawBody;
        }
        if (e instanceof HttpClientResponseBodyError) {
          throw _RequestSender._generateConnectionError(e, timeout, requestRetries, requestId);
        }
        throw new StripeAPIError({
          message: "Invalid JSON received from the Stripe API",
          exception: e,
          requestId: headers2["request-id"]
        });
      }).then((jsonResponse) => {
        this._stripe._emitter.emit("response", responseEvent);
        this._recordRequestMetrics(requestId, responseEvent.elapsed, usage);
        const rawResponse = res.getRawResponse();
        if (rawResponse !== null && typeof rawResponse === "object" && !("statusCode" in rawResponse)) {
          Object.defineProperty(rawResponse, "statusCode", {
            value: statusCode,
            enumerable: true,
            writable: true,
            configurable: true
          });
        }
        this._addHeadersDirectlyToObject(rawResponse, headers2);
        Object.defineProperty(jsonResponse, "lastResponse", {
          enumerable: false,
          writable: false,
          value: rawResponse
        });
        callback(null, jsonResponse);
      }, (e) => {
        this._stripe._emitter.emit("response", responseEvent);
        callback(e, null);
      });
    };
  }
  static _generateConnectionErrorMessage(requestRetries) {
    return `An error occurred with our connection to Stripe.${requestRetries > 0 ? ` Request was retried ${requestRetries} times.` : ""}`;
  }
  static _generateConnectionError(error, timeout, requestRetries, requestId) {
    const isTimeoutError = !!error.code && error.code === HttpClient.TIMEOUT_ERROR_CODE;
    return new StripeConnectionError({
      message: isTimeoutError ? `Request aborted due to timeout being reached (${timeout}ms)` : _RequestSender._generateConnectionErrorMessage(requestRetries),
      detail: error,
      requestId
    });
  }
  // For more on when and how to retry API requests, see https://stripe.com/docs/error-handling#safely-retrying-requests-with-idempotency
  static _shouldRetry(res, numRetries, maxRetries, error) {
    if (error && numRetries === 0 && HttpClient.CONNECTION_CLOSED_ERROR_CODES.includes(error.code)) {
      return true;
    }
    if (numRetries >= maxRetries) {
      return false;
    }
    if (!res) {
      return true;
    }
    if (res.getHeaders()["stripe-should-retry"] === "false") {
      return false;
    }
    if (res.getHeaders()["stripe-should-retry"] === "true") {
      return true;
    }
    if (res.getStatusCode() === 409) {
      return true;
    }
    if (res.getStatusCode() >= 500) {
      return true;
    }
    return false;
  }
  _getSleepTimeInMS(numRetries) {
    const initialNetworkRetryDelay = this._stripe.getInitialNetworkRetryDelay();
    const maxNetworkRetryDelay = this._stripe.getMaxNetworkRetryDelay();
    let sleepSeconds = Math.min(initialNetworkRetryDelay * Math.pow(2, numRetries - 1), maxNetworkRetryDelay);
    sleepSeconds *= 0.5 * (1 + Math.random());
    sleepSeconds = Math.max(initialNetworkRetryDelay, sleepSeconds);
    return sleepSeconds * 1e3;
  }
  // Max retries can be set on a per request basis. Favor those over the global setting
  _getMaxNetworkRetries(settings = {}) {
    return settings.maxNetworkRetries !== void 0 && Number.isInteger(settings.maxNetworkRetries) ? settings.maxNetworkRetries : this._stripe.getMaxNetworkRetries();
  }
  _defaultIdempotencyKey(method, apiMode) {
    const genKey = /* @__PURE__ */ __name(() => {
      let uuid;
      try {
        uuid = this._stripe._platformFunctions.uuid4();
      } catch {
        uuid = "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
          const r = Math.random() * 16 | 0;
          const v = c === "x" ? r : r & 3 | 8;
          return v.toString(16);
        });
      }
      return `stripe-node-retry-${uuid}`;
    }, "genKey");
    if (apiMode === "v2") {
      if (method === "POST" || method === "DELETE") {
        return genKey();
      }
    } else if (apiMode === "v1") {
      if (method === "POST") {
        return genKey();
      }
    }
    return null;
  }
  _makeHeaders({ contentType, contentLength, apiVersion, clientUserAgent, method, userSuppliedHeaders, userSuppliedSettings, stripeAccount, stripeContext, apiMode }) {
    const defaultHeaders = {
      Accept: "application/json",
      "Content-Type": contentType,
      "User-Agent": this._getUserAgentString(apiMode),
      "X-Stripe-Client-User-Agent": clientUserAgent,
      "X-Stripe-Client-Telemetry": this._getTelemetryHeader(),
      "Stripe-Version": apiVersion,
      "Stripe-Account": stripeAccount,
      "Stripe-Context": stripeContext,
      "Idempotency-Key": this._defaultIdempotencyKey(method, apiMode)
    };
    const methodHasPayload = method == "POST" || method == "PUT" || method == "PATCH";
    if (methodHasPayload || contentLength) {
      if (!methodHasPayload) {
        this._stripe._platformFunctions.emitWarning(`${method} method had non-zero contentLength but no payload is expected for this verb`);
      }
      defaultHeaders["Content-Length"] = contentLength;
    }
    return Object.assign(
      removeNullish(defaultHeaders),
      // If the user supplied, say 'idempotency-key', override instead of appending by ensuring caps are the same.
      normalizeHeaders(userSuppliedHeaders)
    );
  }
  _getUserAgentString(apiMode) {
    const packageVersion = this._stripe.getConstant("PACKAGE_VERSION");
    const appInfo = this._stripe._appInfo ? this._stripe.getAppInfoAsString() : "";
    const aiAgent = this._stripe.getConstant("AI_AGENT");
    let uaString = `Stripe/${apiMode} NodeBindings/${packageVersion}`;
    if (appInfo) {
      uaString += ` ${appInfo}`;
    }
    if (aiAgent) {
      uaString += ` AIAgent/${aiAgent}`;
    }
    return uaString;
  }
  _getTelemetryHeader() {
    if (this._stripe.getTelemetryEnabled() && this._stripe._prevRequestMetrics.length > 0) {
      const metrics = this._stripe._prevRequestMetrics.shift();
      return JSON.stringify({
        last_request_metrics: metrics
      });
    }
  }
  _recordRequestMetrics(requestId, requestDurationMs, usage) {
    if (this._stripe.getTelemetryEnabled() && requestId) {
      if (this._stripe._prevRequestMetrics.length > this._maxBufferedRequestMetric) {
        this._stripe._platformFunctions.emitWarning("Request metrics buffer is full, dropping telemetry message.");
      } else {
        const m = {
          request_id: requestId,
          request_duration_ms: requestDurationMs
        };
        if (usage && usage.length > 0) {
          m.usage = usage;
        }
        this._stripe._prevRequestMetrics.push(m);
      }
    }
  }
  _rawRequest(method, path, params, options, usage) {
    return new Promise((resolve, reject3) => {
      try {
        const requestMethod = method.toUpperCase();
        if (requestMethod !== "POST" && params && Object.keys(params).length !== 0) {
          throw new Error("rawRequest only supports params on POST requests. Please pass null and add your parameters to path.");
        }
        const data = requestMethod === "POST" ? Object.assign({}, params) : null;
        const processed = processOptions(options);
        if (options?.additionalHeaders) {
          Object.assign(processed.headers, options.additionalHeaders);
        }
        const apiBase = processed.apiBase || (options?.apiBase ?? null);
        const host = apiBase ? this._stripe.resolveBaseAddress(apiBase) : null;
        this._request(requestMethod, host, path, data, processed.authenticator, {
          headers: processed.headers,
          settings: processed.settings,
          streaming: processed.streaming
        }, usage || ["raw_request"], (err, response) => {
          if (err) {
            reject3(err);
          } else {
            resolve(response);
          }
        });
      } catch (err) {
        reject3(err);
      }
    });
  }
  _getContentLength(data) {
    return typeof data === "string" ? new TextEncoder().encode(data).length : data.length;
  }
  /**
   * This is the main HTTP method that all resources eventually call
   */
  _request(method, host, path, data, authenticator, options, usage = [], callback, requestDataProcessor = null) {
    let requestData;
    authenticator = authenticator ?? this._stripe._authenticator;
    validatePath(path);
    const apiMode = getAPIMode(path);
    const retryRequest = /* @__PURE__ */ __name((requestFn, apiVersion, headers2, requestRetries) => {
      return setTimeout(requestFn, this._getSleepTimeInMS(requestRetries), apiVersion, headers2, requestRetries + 1);
    }, "retryRequest");
    const makeRequest = /* @__PURE__ */ __name((apiVersion, headers2, numRetries) => {
      const timeout = options.settings && options.settings.timeout && Number.isInteger(options.settings.timeout) && options.settings.timeout >= 0 ? options.settings.timeout : this._stripe.getApiField("timeout");
      const request = {
        host: host || this._stripe.getApiField("host"),
        port: this._stripe.getApiField("port"),
        path,
        method,
        headers: Object.assign({}, headers2),
        body: requestData,
        protocol: this._stripe.getApiField("protocol")
      };
      if (!authenticator) {
        throw Error("Authenticator was't initialized. Please pass an API Key or an Authenticator when initializing StripeClient.");
      }
      authenticator(request).then(() => {
        const req = this._stripe.getApiField("httpClient").makeRequest(request.host, request.port, request.path, request.method, request.headers, request.body, request.protocol, timeout);
        const requestStartTime = Date.now();
        const requestEvent = removeNullish({
          api_version: apiVersion,
          account: parseHttpHeaderAsString(headers2["Stripe-Account"]),
          idempotency_key: parseHttpHeaderAsString(headers2["Idempotency-Key"]),
          method,
          path,
          body: this._stripe.getEmitEventBodiesEnabled() ? data ?? void 0 : void 0,
          request_start_time: requestStartTime
        });
        const requestRetries = numRetries || 0;
        const maxRetries = this._getMaxNetworkRetries(options.settings || {});
        this._stripe._emitter.emit("request", requestEvent);
        req.then((res) => {
          if (_RequestSender._shouldRetry(res, requestRetries, maxRetries)) {
            res.dispose?.();
            return retryRequest(makeRequest, apiVersion, headers2, requestRetries);
          } else if (options.streaming && res.getStatusCode() < 400) {
            return this._streamingResponseHandler(requestEvent, usage, callback)(res);
          } else {
            return this._jsonResponseHandler(requestEvent, apiMode, usage, timeout, requestRetries, callback)(res);
          }
        }).catch((error) => {
          if (error instanceof HttpClientRuntimeError) {
            return callback(error);
          }
          if (_RequestSender._shouldRetry(null, requestRetries, maxRetries, error)) {
            return retryRequest(makeRequest, apiVersion, headers2, requestRetries);
          } else {
            return callback(_RequestSender._generateConnectionError(error, timeout, requestRetries));
          }
        });
      }).catch((e) => {
        throw new StripeError({
          message: "Unable to authenticate the request",
          exception: e
        });
      });
    }, "makeRequest");
    const prepareAndMakeRequest = /* @__PURE__ */ __name((error, data2) => {
      if (error) {
        return callback(error);
      }
      requestData = data2;
      this._stripe.getClientUserAgent((clientUserAgent) => {
        const apiVersion = this._stripe.getApiField("version");
        const headers2 = this._makeHeaders({
          contentType: apiMode == "v2" ? "application/json" : "application/x-www-form-urlencoded",
          contentLength: this._getContentLength(data2),
          apiVersion,
          clientUserAgent,
          method,
          // other callers expect null, but .headers being optional means it's undefined if not supplied. So we normalize to null.
          userSuppliedHeaders: options.headers ?? null,
          userSuppliedSettings: options.settings ?? {},
          stripeAccount: options.stripeAccount ?? this._stripe.getApiField("stripeAccount"),
          stripeContext: this._normalizeStripeContext(options.stripeContext, this._stripe.getApiField("stripeContext")),
          apiMode
        });
        makeRequest(apiVersion, headers2, 0);
      });
    }, "prepareAndMakeRequest");
    if (requestDataProcessor) {
      requestDataProcessor(method, data, options.headers, prepareAndMakeRequest);
    } else {
      let stringifiedData;
      if (apiMode == "v2") {
        stringifiedData = data ? jsonStringifyRequestData(data) : "";
      } else {
        stringifiedData = queryStringifyRequestData(data || {});
      }
      prepareAndMakeRequest(null, stringifiedData);
    }
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/V2Coercion.js
var coerceV2RequestDiscriminatedUnion = /* @__PURE__ */ __name((data, schema) => {
  if (typeof data !== "object" || Array.isArray(data)) {
    return data;
  }
  const obj = data;
  const discriminatorValue = obj[schema.discriminator];
  if (typeof discriminatorValue !== "string") {
    throw new Error(`Missing or invalid discriminator \`${schema.discriminator}\` for a polymorphic parameter. Stripe uses this field to determine the shape of the value, so we cannot encode the request without it. Provide \`${schema.discriminator}\` with one of: ${Object.keys(schema.variants).join(", ")}.`);
  }
  const variant = schema.variants[discriminatorValue];
  return variant ? coerceV2RequestData(data, variant) : data;
}, "coerceV2RequestDiscriminatedUnion");
var coerceV2RequestObject = /* @__PURE__ */ __name((data, schema) => {
  if (typeof data !== "object" || Array.isArray(data)) {
    return data;
  }
  const obj = data;
  const result = {};
  for (const key of Object.keys(obj)) {
    const fieldSchema = schema.fields[key];
    result[key] = fieldSchema ? coerceV2RequestData(obj[key], fieldSchema) : obj[key];
  }
  return result;
}, "coerceV2RequestObject");
var coerceV2RequestData = /* @__PURE__ */ __name((data, schema) => {
  if (data == null) {
    return data;
  }
  switch (schema.kind) {
    case "int64_string":
      return typeof data === "bigint" || typeof data === "number" ? String(data) : data;
    case "decimal_string":
      return typeof data.toFixed === "function" && typeof data.isZero === "function" ? data.toString() : data;
    case "object": {
      return coerceV2RequestObject(data, schema);
    }
    case "array": {
      if (!Array.isArray(data)) {
        return data;
      }
      return data.map((element) => coerceV2RequestData(element, schema.element));
    }
    case "nullable":
      return coerceV2RequestData(data, schema.inner);
    case "discriminatedUnion": {
      return coerceV2RequestDiscriminatedUnion(data, schema);
    }
  }
}, "coerceV2RequestData");
var coerceV2ResponseDiscriminatedUnion = /* @__PURE__ */ __name((data, schema) => {
  if (typeof data !== "object" || Array.isArray(data)) {
    return data;
  }
  const obj = data;
  const discriminatorValue = obj[schema.discriminator];
  if (typeof discriminatorValue === "string" && discriminatorValue in schema.variants) {
    return coerceV2ResponseData(data, schema.variants[discriminatorValue]);
  }
  return data;
}, "coerceV2ResponseDiscriminatedUnion");
var coerceV2ResponseObject = /* @__PURE__ */ __name((data, schema) => {
  if (typeof data !== "object" || Array.isArray(data)) {
    return data;
  }
  const obj = data;
  for (const key of Object.keys(schema.fields)) {
    if (key in obj) {
      obj[key] = coerceV2ResponseData(obj[key], schema.fields[key]);
    }
  }
  return obj;
}, "coerceV2ResponseObject");
var coerceV2ResponseData = /* @__PURE__ */ __name((data, schema) => {
  if (data == null) {
    return data;
  }
  switch (schema.kind) {
    case "int64_string":
      if (typeof data === "string") {
        try {
          return BigInt(data);
        } catch {
          throw new Error(`Failed to coerce int64_string value: expected an integer string, got '${data}'`);
        }
      }
      return data;
    case "decimal_string":
      if (typeof data === "string") {
        try {
          return Decimal.from(data);
        } catch {
          throw new Error(`Failed to coerce decimal_string value: expected a decimal string, got '${data}'`);
        }
      }
      return data;
    case "object": {
      return coerceV2ResponseObject(data, schema);
    }
    case "array": {
      if (!Array.isArray(data)) {
        return data;
      }
      for (let i = 0; i < data.length; i++) {
        data[i] = coerceV2ResponseData(data[i], schema.element);
      }
      return data;
    }
    case "nullable":
      return coerceV2ResponseData(data, schema.inner);
    case "discriminatedUnion": {
      return coerceV2ResponseDiscriminatedUnion(data, schema);
    }
  }
}, "coerceV2ResponseData");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/autoPagination.js
var V1Iterator = class {
  static {
    __name(this, "V1Iterator");
  }
  constructor(firstPagePromise, params, options, method, path, spec, stripeResource) {
    this.index = 0;
    this.pagePromise = firstPagePromise;
    this.promiseCache = { currentPromise: null };
    this.params = params;
    this.options = options;
    this.method = method;
    this.path = path;
    this.spec = spec;
    this.stripeResource = stripeResource;
  }
  async iterate(pageResult) {
    if (!(pageResult && pageResult.data && typeof pageResult.data.length === "number")) {
      throw Error("Unexpected: Stripe API response does not have a well-formed `data` array.");
    }
    const reverseIteration = !!this.params.ending_before;
    if (this.index < pageResult.data.length) {
      const idx = reverseIteration ? pageResult.data.length - 1 - this.index : this.index;
      const value = pageResult.data[idx];
      this.index += 1;
      return { value, done: false };
    } else if (pageResult.has_more) {
      this.index = 0;
      this.pagePromise = this.getNextPage(pageResult);
      const nextPageResult = await this.pagePromise;
      return this.iterate(nextPageResult);
    }
    return { done: true, value: void 0 };
  }
  /** @abstract */
  getNextPage(_pageResult) {
    throw new Error("Unimplemented");
  }
  async _next() {
    return this.iterate(await this.pagePromise);
  }
  next() {
    if (this.promiseCache.currentPromise) {
      return this.promiseCache.currentPromise;
    }
    const nextPromise = (async () => {
      const ret = await this._next();
      this.promiseCache.currentPromise = null;
      return ret;
    })();
    this.promiseCache.currentPromise = nextPromise;
    return nextPromise;
  }
};
var V1ListIterator = class extends V1Iterator {
  static {
    __name(this, "V1ListIterator");
  }
  getNextPage(pageResult) {
    const reverseIteration = !!this.params.ending_before;
    const lastId = getLastId(pageResult, reverseIteration);
    const nextParams = {
      ...this.params,
      [reverseIteration ? "ending_before" : "starting_after"]: lastId
    };
    return this.stripeResource._makeRequest(this.method, this.path, nextParams, this.options, this.spec);
  }
};
var V1SearchIterator = class extends V1Iterator {
  static {
    __name(this, "V1SearchIterator");
  }
  getNextPage(pageResult) {
    if (!pageResult.next_page) {
      throw Error("Unexpected: Stripe API response does not have a well-formed `next_page` field, but `has_more` was true.");
    }
    const nextParams = {
      ...this.params,
      page: pageResult.next_page
    };
    return this.stripeResource._makeRequest(this.method, this.path, nextParams, this.options, this.spec);
  }
};
var V2ListIterator = class {
  static {
    __name(this, "V2ListIterator");
  }
  constructor(firstPagePromise, options, spec, stripeResource, method = "GET", params) {
    this.firstPagePromise = firstPagePromise;
    this.currentPageIterator = null;
    this.nextPageUrl = null;
    this.promiseCache = { currentPromise: null };
    this.options = options;
    this.spec = spec;
    this.stripeResource = stripeResource;
    this.method = method;
    this.params = params ? JSON.parse(jsonStringifyRequestData(spec?.requestSchema ? coerceV2RequestData(params, spec.requestSchema) : params)) : void 0;
  }
  async initFirstPage() {
    if (this.firstPagePromise) {
      const page = await this.firstPagePromise;
      this.firstPagePromise = null;
      this.currentPageIterator = page.data[Symbol.iterator]();
      this.nextPageUrl = page.next_page_url || null;
    }
  }
  async turnPage() {
    if (!this.nextPageUrl)
      return null;
    const page = await this.stripeResource._makeRequest(this.method, this.nextPageUrl, this.params, this.options, this.spec);
    this.nextPageUrl = page.next_page_url || null;
    this.currentPageIterator = page.data[Symbol.iterator]();
    return this.currentPageIterator;
  }
  async _next() {
    await this.initFirstPage();
    if (this.currentPageIterator) {
      const result = this.currentPageIterator.next();
      if (!result.done)
        return { done: false, value: result.value };
    }
    return this.nextFromNewPage();
  }
  async nextFromNewPage() {
    const nextPageIterator = await this.turnPage();
    if (!nextPageIterator) {
      return { done: true, value: void 0 };
    }
    const result = nextPageIterator.next();
    if (!result.done)
      return { done: false, value: result.value };
    return this.nextFromNewPage();
  }
  next() {
    if (this.promiseCache.currentPromise) {
      return this.promiseCache.currentPromise;
    }
    const nextPromise = (async () => {
      try {
        return await this._next();
      } finally {
        this.promiseCache.currentPromise = null;
      }
    })();
    this.promiseCache.currentPromise = nextPromise;
    return nextPromise;
  }
};
var makeAutoPaginationMethods = /* @__PURE__ */ __name((stripeResource, params, options, method, path, spec, firstPagePromise) => {
  const apiMode = getAPIMode(path);
  const methodType = spec?.methodType;
  if (apiMode !== "v2" && methodType === "search") {
    return makeAutoPaginationMethodsFromIterator(new V1SearchIterator(firstPagePromise, params, options, method, path, spec, stripeResource));
  }
  if (apiMode !== "v2" && methodType === "list") {
    return makeAutoPaginationMethodsFromIterator(new V1ListIterator(firstPagePromise, params, options, method, path, spec, stripeResource));
  }
  if (apiMode === "v2" && methodType === "list") {
    return makeAutoPaginationMethodsFromIterator(new V2ListIterator(firstPagePromise, options, spec, stripeResource));
  }
  if (apiMode === "v2" && methodType === "search") {
    return makeAutoPaginationMethodsFromIterator(new V2ListIterator(firstPagePromise, options, spec, stripeResource, "POST", params));
  }
  return null;
}, "makeAutoPaginationMethods");
var makeAutoPaginationMethodsFromIterator = /* @__PURE__ */ __name((iterator) => {
  const autoPagingEach = makeAutoPagingEach((...args) => iterator.next(...args));
  const autoPagingToArray = makeAutoPagingToArray(autoPagingEach);
  const autoPaginationMethods = {
    autoPagingEach,
    autoPagingToArray,
    // Async iterator functions:
    next: /* @__PURE__ */ __name(() => iterator.next(), "next"),
    return: /* @__PURE__ */ __name(() => {
      return {};
    }, "return"),
    [getAsyncIteratorSymbol()]: () => {
      return autoPaginationMethods;
    }
  };
  return autoPaginationMethods;
}, "makeAutoPaginationMethodsFromIterator");
function getAsyncIteratorSymbol() {
  if (typeof Symbol !== "undefined" && Symbol.asyncIterator) {
    return Symbol.asyncIterator;
  }
  return "@@asyncIterator";
}
__name(getAsyncIteratorSymbol, "getAsyncIteratorSymbol");
function getDoneCallback(args) {
  if (args.length < 2) {
    return null;
  }
  const onDone = args[1];
  if (typeof onDone !== "function") {
    throw Error(`The second argument to autoPagingEach, if present, must be a callback function; received ${typeof onDone}`);
  }
  return onDone;
}
__name(getDoneCallback, "getDoneCallback");
function getItemCallback(args) {
  if (args.length === 0) {
    return void 0;
  }
  const onItem = args[0];
  if (typeof onItem !== "function") {
    throw Error(`The first argument to autoPagingEach, if present, must be a callback function; received ${typeof onItem}`);
  }
  if (onItem.length === 2) {
    return onItem;
  }
  if (onItem.length > 2) {
    throw Error(`The \`onItem\` callback function passed to autoPagingEach must accept at most two arguments; got ${onItem}`);
  }
  return /* @__PURE__ */ __name(function _onItem(item, next) {
    const shouldContinue = onItem(item);
    next(shouldContinue);
  }, "_onItem");
}
__name(getItemCallback, "getItemCallback");
function getLastId(listResult, reverseIteration) {
  const lastIdx = reverseIteration ? 0 : listResult.data.length - 1;
  const lastItem = listResult.data[lastIdx];
  const lastId = lastItem && lastItem.id;
  if (!lastId) {
    throw Error("Unexpected: No `id` found on the last item while auto-paging a list.");
  }
  return lastId;
}
__name(getLastId, "getLastId");
function makeAutoPagingEach(asyncIteratorNext) {
  return /* @__PURE__ */ __name(function autoPagingEach() {
    const callSiteStack = new Error().stack;
    const args = [].slice.call(arguments);
    const onItem = getItemCallback(args);
    const onDone = getDoneCallback(args);
    if (args.length > 2) {
      throw Error(`autoPagingEach takes up to two arguments; received ${args}`);
    }
    const autoPagePromise = wrapAsyncIteratorWithCallback(
      asyncIteratorNext,
      // @ts-ignore we might need a null check
      onItem
    ).catch((err) => {
      attachCallSiteToError(err, callSiteStack);
      throw err;
    });
    if (onDone) {
      autoPagePromise.then(() => onDone(), (err) => onDone(err));
    }
    return autoPagePromise;
  }, "autoPagingEach");
}
__name(makeAutoPagingEach, "makeAutoPagingEach");
function makeAutoPagingToArray(autoPagingEach) {
  return /* @__PURE__ */ __name(function autoPagingToArray(opts, onDone) {
    const callSiteStack = new Error().stack;
    const limit = opts && opts.limit;
    if (!limit) {
      throw Error("You must pass a `limit` option to autoPagingToArray, e.g., `autoPagingToArray({limit: 1000});`.");
    }
    if (limit > 1e4) {
      throw Error("You cannot specify a limit of more than 10,000 items to fetch in `autoPagingToArray`; use `autoPagingEach` to iterate through longer lists.");
    }
    const promise = new Promise((resolve, reject3) => {
      const items = [];
      autoPagingEach((item) => {
        items.push(item);
        if (items.length >= limit) {
          return false;
        }
      }).then(() => {
        resolve(items);
      }).catch((err) => {
        attachCallSiteToError(err, callSiteStack);
        reject3(err);
      });
    });
    if (onDone) {
      promise.then((items) => onDone(null, items), (err) => onDone(err));
    }
    return promise;
  }, "autoPagingToArray");
}
__name(makeAutoPagingToArray, "makeAutoPagingToArray");
function wrapAsyncIteratorWithCallback(asyncIteratorNext, onItem) {
  return new Promise((resolve, reject3) => {
    function handleIteration(iterResult) {
      if (iterResult.done) {
        resolve();
        return;
      }
      const item = iterResult.value;
      return new Promise((next) => {
        onItem(item, next);
      }).then((shouldContinue) => {
        if (shouldContinue === false) {
          return handleIteration({ done: true, value: void 0 });
        } else {
          return asyncIteratorNext().then(handleIteration);
        }
      });
    }
    __name(handleIteration, "handleIteration");
    asyncIteratorNext().then(handleIteration).catch(reject3);
  });
}
__name(wrapAsyncIteratorWithCallback, "wrapAsyncIteratorWithCallback");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/StripeResource.js
var StripeResource = class {
  static {
    __name(this, "StripeResource");
  }
  constructor(stripe, deprecatedUrlData) {
    this.resourcePath = "";
    this.requestDataProcessor = null;
    this._stripe = stripe;
    if (deprecatedUrlData) {
      throw new Error("Support for curried url params was dropped in stripe-node v7.0.0. Instead, pass two ids.");
    }
    this.basePath = makeURLInterpolator(
      // @ts-expect-error changing type of basePath
      this.basePath || stripe.getApiField("basePath")
    );
    const rawPath = this.path || "";
    this.resourcePath = rawPath;
    this.path = makeURLInterpolator(rawPath);
    this.initialize(stripe, deprecatedUrlData);
  }
  initialize(_stripe, _deprecatedUrlData) {
  }
  _makeRequest(method, path, params, options, spec) {
    const requestMethod = method.toUpperCase();
    const encode2 = spec?.encode || ((data2) => data2);
    let data = encode2(params ? { ...params } : {});
    if (spec?.methodType === "search" && getAPIMode(path) === "v2" && data.limit !== void 0) {
      if (!path.includes("?")) {
        path = `${path}?limit=${encodeURIComponent(String(data.limit))}`;
      }
      delete data.limit;
    }
    const processed = processOptions(options);
    const apiBase = processed.apiBase || spec?.apiBase || null;
    const host = apiBase ? this._stripe.resolveBaseAddress(apiBase) : null;
    const streaming = processed.streaming || !!spec?.streaming;
    const headers2 = Object.assign(processed.headers, spec?.headers);
    const usage = spec?.usage || [];
    try {
      if (spec?.validator) {
        spec.validator(data, { headers: headers2 });
      }
      if (spec?.requestSchema) {
        data = coerceV2RequestData(data, spec.requestSchema);
      }
    } catch (err) {
      return Promise.reject(err);
    }
    const dataInQuery = requestMethod === "GET" || requestMethod === "DELETE";
    const bodyData = dataInQuery ? null : data;
    const queryData = dataInQuery ? data : {};
    const callSiteStack = new Error().stack;
    const innerPromise = new Promise((resolve, reject3) => {
      function requestCallback(err, response) {
        if (err) {
          attachCallSiteToError(err, callSiteStack);
          reject3(err);
        } else {
          try {
            if (spec?.responseSchema) {
              coerceV2ResponseData(response, spec.responseSchema);
            }
            resolve(spec?.transformResponseData ? spec.transformResponseData(response) : response);
          } catch (e) {
            reject3(e);
          }
        }
      }
      __name(requestCallback, "requestCallback");
      const emptyQuery = Object.keys(queryData).length === 0;
      const fullPath = [
        path,
        emptyQuery ? "" : "?",
        queryStringifyRequestData(queryData)
      ].join("");
      this._stripe._requestSender._request(requestMethod, host, fullPath, bodyData, processed.authenticator, {
        headers: headers2,
        settings: processed.settings,
        streaming
      }, usage, requestCallback, this.requestDataProcessor?.bind(this));
    });
    if (spec?.methodType) {
      Object.assign(innerPromise, makeAutoPaginationMethods(this, params ? { ...params } : {}, options, requestMethod, path, spec, innerPromise));
    }
    return innerPromise;
  }
};
StripeResource.MAX_BUFFERED_REQUEST_METRICS = 100;

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/StripeContext.js
var StripeContext = class _StripeContext {
  static {
    __name(this, "StripeContext");
  }
  /**
   * Creates a new StripeContext with the given segments.
   */
  constructor(segments = []) {
    this._segments = [...segments];
  }
  /**
   * Gets a copy of the segments of this Context.
   */
  get segments() {
    return [...this._segments];
  }
  /**
   * Creates a new StripeContext with an additional segment appended.
   */
  push(segment) {
    if (!segment) {
      throw new Error("Segment cannot be null or undefined");
    }
    return new _StripeContext([...this._segments, segment]);
  }
  /**
   * Creates a new StripeContext with the last segment removed.
   * If there are no segments, throws an error.
   */
  pop() {
    if (this._segments.length === 0) {
      throw new Error("Cannot pop from an empty context");
    }
    return new _StripeContext(this._segments.slice(0, -1));
  }
  /**
   * Converts this context to its string representation.
   */
  toString() {
    return this._segments.join("/");
  }
  /**
   * Parses a context string into a StripeContext instance.
   */
  static parse(contextStr) {
    if (!contextStr) {
      return new _StripeContext([]);
    }
    return new _StripeContext(contextStr.split("/"));
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/Webhooks.js
function createWebhooks(platformFunctions) {
  function buildEvent(jsonPayload) {
    if (jsonPayload && jsonPayload.object === "v2.core.event") {
      throw new Error("You passed a thin event notification to a function that expects a webhook. Use the corresponding EventNotification method instead.");
    }
    return jsonPayload;
  }
  __name(buildEvent, "buildEvent");
  const Webhook = {
    DEFAULT_TOLERANCE: 300,
    signature: null,
    constructEvent(payload, header, secret, tolerance, cryptoProvider, receivedAt) {
      try {
        if (!this.signature) {
          throw new Error("ERR: missing signature helper, unable to verify");
        }
        cryptoProvider = cryptoProvider || getCryptoProvider();
        this.signature.verifyHeader(payload, header, secret, tolerance ?? Webhook.DEFAULT_TOLERANCE, cryptoProvider, receivedAt);
      } catch (e) {
        if (e instanceof CryptoProviderOnlySupportsAsyncError) {
          e.message += "\nUse `await constructEventAsync(...)` instead of `constructEvent(...)`";
        }
        throw e;
      }
      return buildEvent(parsePayload(payload));
    },
    async constructEventAsync(payload, header, secret, tolerance, cryptoProvider, receivedAt) {
      if (!this.signature) {
        throw new Error("ERR: missing signature helper, unable to verify");
      }
      cryptoProvider = cryptoProvider || getCryptoProvider();
      await this.signature.verifyHeaderAsync(payload, header, secret, tolerance ?? Webhook.DEFAULT_TOLERANCE, cryptoProvider, receivedAt);
      return buildEvent(parsePayload(payload));
    },
    constructEventWithoutVerification(payload) {
      return buildEvent(maybeExtractFromCloudProviderEnvelope(payload));
    },
    generateTestHeaderString: /* @__PURE__ */ __name(function(opts) {
      try {
        const preparedOpts = prepareOptions(opts);
        const signature2 = preparedOpts.signature || preparedOpts.cryptoProvider.computeHMACSignature(preparedOpts.payloadString, preparedOpts.secret);
        return preparedOpts.generateHeaderString(signature2);
      } catch (e) {
        if (e instanceof CryptoProviderOnlySupportsAsyncError) {
          e.message += "\nUse `await generateTestHeaderStringAsync(...)` instead of `generateTestHeaderString(...)`";
        }
        throw e;
      }
    }, "generateTestHeaderString"),
    generateTestHeaderStringAsync: /* @__PURE__ */ __name(async function(opts) {
      const preparedOpts = prepareOptions(opts);
      const signature2 = preparedOpts.signature || await preparedOpts.cryptoProvider.computeHMACSignatureAsync(preparedOpts.payloadString, preparedOpts.secret);
      return preparedOpts.generateHeaderString(signature2);
    }, "generateTestHeaderStringAsync")
  };
  const signature = {
    EXPECTED_SCHEME: "v1",
    verifyHeader(encodedPayload, encodedHeader, secret, tolerance, cryptoProvider, receivedAt) {
      const { decodedHeader: header, decodedPayload: payload, details, suspectPayloadType } = parseEventDetails(encodedPayload, encodedHeader, this.EXPECTED_SCHEME);
      if (isBlankWebhookSecret(secret)) {
        throw new StripeSignatureVerificationError(header, payload, {
          message: "No webhook secret value was provided. It should start with `whsec_`"
        });
      }
      const secretContainsWhitespace = /\s/.test(secret);
      cryptoProvider = cryptoProvider || getCryptoProvider();
      const expectedSignature = cryptoProvider.computeHMACSignature(makeHMACContent(payload, details), secret);
      validateComputedSignature(payload, header, details, expectedSignature, tolerance ?? Webhook.DEFAULT_TOLERANCE, suspectPayloadType, secretContainsWhitespace, receivedAt);
      return true;
    },
    async verifyHeaderAsync(encodedPayload, encodedHeader, secret, tolerance, cryptoProvider, receivedAt) {
      const { decodedHeader: header, decodedPayload: payload, details, suspectPayloadType } = parseEventDetails(encodedPayload, encodedHeader, this.EXPECTED_SCHEME);
      if (isBlankWebhookSecret(secret)) {
        throw new StripeSignatureVerificationError(header, payload, {
          message: "No webhook secret value was provided. It should start with `whsec_`"
        });
      }
      const secretContainsWhitespace = /\s/.test(secret);
      cryptoProvider = cryptoProvider || getCryptoProvider();
      const expectedSignature = await cryptoProvider.computeHMACSignatureAsync(makeHMACContent(payload, details), secret);
      return validateComputedSignature(payload, header, details, expectedSignature, tolerance ?? Webhook.DEFAULT_TOLERANCE, suspectPayloadType, secretContainsWhitespace, receivedAt);
    }
  };
  function makeHMACContent(payload, details) {
    return `${details.timestamp}.${payload}`;
  }
  __name(makeHMACContent, "makeHMACContent");
  function parseEventDetails(encodedPayload, encodedHeader, expectedScheme) {
    if (Array.isArray(encodedHeader)) {
      throw new Error("Unexpected: An array was passed as a header, which should not be possible for the stripe-signature header.");
    }
    if (!encodedPayload) {
      throw new StripeSignatureVerificationError(encodedHeader, encodedPayload, {
        message: "No webhook payload was provided."
      });
    }
    const suspectPayloadType = typeof encodedPayload != "string" && !(encodedPayload instanceof Uint8Array);
    const textDecoder = new TextDecoder("utf8");
    const decodedPayload = encodedPayload instanceof Uint8Array ? textDecoder.decode(encodedPayload) : encodedPayload;
    if (encodedHeader == null || encodedHeader == "") {
      throw new StripeSignatureVerificationError(encodedHeader, encodedPayload, {
        message: "No stripe-signature header value was provided."
      });
    }
    const decodedHeader = encodedHeader instanceof Uint8Array ? textDecoder.decode(encodedHeader) : encodedHeader;
    const details = parseHeader(decodedHeader, expectedScheme);
    if (!details || details.timestamp === -1) {
      throw new StripeSignatureVerificationError(decodedHeader, decodedPayload, {
        message: "Unable to extract timestamp and signatures from header"
      });
    }
    if (!details.signatures.length) {
      throw new StripeSignatureVerificationError(decodedHeader, decodedPayload, {
        message: "No signatures found with expected scheme"
      });
    }
    return {
      decodedPayload,
      decodedHeader,
      details,
      suspectPayloadType
    };
  }
  __name(parseEventDetails, "parseEventDetails");
  function validateComputedSignature(payload, header, details, expectedSignature, tolerance, suspectPayloadType, secretContainsWhitespace, receivedAt) {
    const signatureFound = !!details.signatures.filter(platformFunctions.secureCompare.bind(platformFunctions, expectedSignature)).length;
    const docsLocation = "\nLearn more about webhook signing and explore webhook integration examples for various frameworks at https://docs.stripe.com/webhooks/signature";
    const whitespaceMessage = secretContainsWhitespace ? "\n\nNote: The provided signing secret contains whitespace. This often indicates an extra newline or space is in the value" : "";
    if (!signatureFound) {
      if (suspectPayloadType) {
        throw new StripeSignatureVerificationError(header, payload, {
          message: "Webhook payload must be provided as a string or a Buffer (https://nodejs.org/api/buffer.html) instance representing the _raw_ request body.Payload was provided as a parsed JavaScript object instead. \nSignature verification is impossible without access to the original signed material. \n" + docsLocation + "\n" + whitespaceMessage
        });
      }
      throw new StripeSignatureVerificationError(header, payload, {
        message: "No signatures found matching the expected signature for payload. Are you passing the raw request body you received from Stripe? \n If a webhook request is being forwarded by a third-party tool, ensure that the exact request body, including JSON formatting and new line style, is preserved.\n" + docsLocation + "\n" + whitespaceMessage
      });
    }
    const timestampAge = Math.floor((typeof receivedAt === "number" ? receivedAt : Date.now()) / 1e3) - details.timestamp;
    if (tolerance > 0 && timestampAge > tolerance) {
      throw new StripeSignatureVerificationError(header, payload, {
        message: "Timestamp outside the tolerance zone"
      });
    }
    return true;
  }
  __name(validateComputedSignature, "validateComputedSignature");
  function parseHeader(header, scheme) {
    if (typeof header !== "string") {
      return null;
    }
    scheme = scheme || signature.EXPECTED_SCHEME;
    return header.split(",").reduce((accum, item) => {
      const kv = item.split("=");
      if (kv[0] === "t") {
        accum.timestamp = parseInt(kv[1], 10);
      }
      if (kv[0] === scheme) {
        accum.signatures.push(kv[1]);
      }
      return accum;
    }, {
      timestamp: -1,
      signatures: []
    });
  }
  __name(parseHeader, "parseHeader");
  let webhooksCryptoProviderInstance = null;
  function getCryptoProvider() {
    if (!webhooksCryptoProviderInstance) {
      webhooksCryptoProviderInstance = platformFunctions.createDefaultCryptoProvider();
    }
    return webhooksCryptoProviderInstance;
  }
  __name(getCryptoProvider, "getCryptoProvider");
  function prepareOptions(opts) {
    if (!opts) {
      throw new StripeError({
        message: "Options are required"
      });
    }
    const timestamp = opts.timestamp && Math.floor(opts.timestamp) || Math.floor(Date.now() / 1e3);
    const scheme = opts.scheme || signature.EXPECTED_SCHEME;
    const cryptoProvider = opts.cryptoProvider || getCryptoProvider();
    const payloadString = `${timestamp}.${opts.payload}`;
    const generateHeaderString = /* @__PURE__ */ __name((signature2) => {
      return `t=${timestamp},${scheme}=${signature2}`;
    }, "generateHeaderString");
    return {
      ...opts,
      timestamp,
      scheme,
      cryptoProvider,
      payloadString,
      generateHeaderString
    };
  }
  __name(prepareOptions, "prepareOptions");
  Webhook.signature = signature;
  return Webhook;
}
__name(createWebhooks, "createWebhooks");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/apiVersion.js
var ApiVersion = "2026-10-28.endive";
var ApiMajorVersion = "endive";

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources.js
var resources_exports = {};
__export(resources_exports, {
  Account: () => AccountResource3,
  AccountLinks: () => AccountLinkResource2,
  AccountSessions: () => AccountSessionResource,
  Accounts: () => AccountResource3,
  ApplePayDomains: () => ApplePayDomainResource,
  ApplicationFees: () => ApplicationFeeResource,
  Apps: () => Apps,
  Balance: () => BalanceResource,
  BalanceSettings: () => BalanceSettingResource,
  BalanceTransactions: () => BalanceTransactionResource,
  Balances: () => BalanceResource,
  Billing: () => Billing,
  BillingPortal: () => BillingPortal,
  Charges: () => ChargeResource,
  Checkout: () => Checkout,
  Climate: () => Climate,
  ConfirmationTokens: () => ConfirmationTokenResource2,
  CountrySpecs: () => CountrySpecResource,
  Coupons: () => CouponResource,
  CreditNotes: () => CreditNoteResource,
  CustomerSessions: () => CustomerSessionResource,
  Customers: () => CustomerResource2,
  Disputes: () => DisputeResource2,
  Entitlements: () => Entitlements,
  EphemeralKeys: () => EphemeralKeyResource,
  Events: () => EventResource2,
  ExchangeRates: () => ExchangeRateResource,
  FileLinks: () => FileLinkResource,
  Files: () => FileResource,
  FinancialConnections: () => FinancialConnections,
  Forwarding: () => Forwarding,
  Identity: () => Identity,
  InvoiceItems: () => InvoiceItemResource,
  InvoicePayments: () => InvoicePaymentResource,
  InvoiceRenderingTemplates: () => InvoiceRenderingTemplateResource,
  Invoices: () => InvoiceResource,
  Issuing: () => Issuing,
  Mandates: () => MandateResource,
  OAuthResource: () => OAuthResource,
  PaymentAttemptRecords: () => PaymentAttemptRecordResource,
  PaymentIntents: () => PaymentIntentResource,
  PaymentLinks: () => PaymentLinkResource,
  PaymentMethodConfigurations: () => PaymentMethodConfigurationResource,
  PaymentMethodDomains: () => PaymentMethodDomainResource,
  PaymentMethods: () => PaymentMethodResource,
  PaymentRecords: () => PaymentRecordResource,
  Payouts: () => PayoutResource,
  Plans: () => PlanResource,
  Prices: () => PriceResource,
  ProductCatalog: () => ProductCatalog,
  Products: () => ProductResource2,
  PromotionCodes: () => PromotionCodeResource,
  Quotes: () => QuoteResource,
  Radar: () => Radar,
  Refunds: () => RefundResource2,
  Reporting: () => Reporting,
  Reviews: () => ReviewResource,
  SetupAttempts: () => SetupAttemptResource,
  SetupIntents: () => SetupIntentResource,
  ShippingRates: () => ShippingRateResource,
  Sigma: () => Sigma,
  Sources: () => SourceResource,
  SubscriptionItems: () => SubscriptionItemResource,
  SubscriptionSchedules: () => SubscriptionScheduleResource,
  Subscriptions: () => SubscriptionResource,
  Tax: () => Tax,
  TaxCodes: () => TaxCodeResource,
  TaxIds: () => TaxIdResource,
  TaxRates: () => TaxRateResource,
  Terminal: () => Terminal,
  TestHelpers: () => TestHelpers,
  ThreeDSecure: () => ThreeDSecure,
  Tokens: () => TokenResource2,
  Topups: () => TopupResource,
  Transfers: () => TransferResource,
  Treasury: () => Treasury,
  V2: () => V2,
  WebhookEndpoints: () => WebhookEndpointResource
});

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/ResourceNamespace.js
function ResourceNamespace(stripe, resources) {
  for (const name in resources) {
    if (!Object.prototype.hasOwnProperty.call(resources, name)) {
      continue;
    }
    const camelCaseName = name[0].toLowerCase() + name.substring(1);
    const resource = new resources[name](stripe);
    this[camelCaseName] = resource;
  }
}
__name(ResourceNamespace, "ResourceNamespace");
function resourceNamespace(namespace, resources) {
  return function(stripe) {
    return new ResourceNamespace(stripe, resources);
  };
}
__name(resourceNamespace, "resourceNamespace");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/AccountLinks.js
var AccountLinkResource = class extends StripeResource {
  static {
    __name(this, "AccountLinkResource");
  }
  /**
   * Creates an AccountLink object that includes a single-use URL that an account can use to access a Stripe-hosted flow for collecting or updating required information.
   * @throws Stripe.RateLimitError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/account_links", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/AccountTokens.js
var AccountTokenResource = class extends StripeResource {
  static {
    __name(this, "AccountTokenResource");
  }
  /**
   * Create an account token with a publishable key and pass it to the Accounts v2 API to
   * create or update an account without its data touching your server.
   * Learn more about [account tokens](https://docs.stripe.com/connect/account-tokens).
   * In live mode, you can only create account tokens with your application's publishable key.
   * In test mode, you can create account tokens with your secret key or publishable key.
   * @throws Stripe.RateLimitError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/account_tokens", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves an Account Token.
   * @throws Stripe.RateLimitError
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/core/account_tokens/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/FinancialConnections/Accounts.js
var AccountResource = class extends StripeResource {
  static {
    __name(this, "AccountResource");
  }
  /**
   * Returns a list of Financial Connections Account objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/financial_connections/accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a Financial Connections Account.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/financial_connections/accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Disables your access to a Financial Connections Account. You will no longer be able to access data associated with the account (e.g. balances, transactions).
   */
  disconnect(id, params, options) {
    return this._makeRequest("POST", `/v1/financial_connections/accounts/${encodeURIComponent(id)}/disconnect`, params, options);
  }
  /**
   * Refreshes the data associated with a Financial Connections Account.
   */
  refresh(id, params, options) {
    return this._makeRequest("POST", `/v1/financial_connections/accounts/${encodeURIComponent(id)}/refresh`, params, options);
  }
  /**
   * Subscribes to periodic refreshes of data associated with a Financial Connections Account. When the account status is active, data is typically refreshed once a day.
   */
  subscribe(id, params, options) {
    return this._makeRequest("POST", `/v1/financial_connections/accounts/${encodeURIComponent(id)}/subscribe`, params, options);
  }
  /**
   * Unsubscribes from periodic refreshes of data associated with a Financial Connections Account.
   */
  unsubscribe(id, params, options) {
    return this._makeRequest("POST", `/v1/financial_connections/accounts/${encodeURIComponent(id)}/unsubscribe`, params, options);
  }
  /**
   * Lists all owners for a given Account
   */
  listOwners(id, params, options) {
    return this._makeRequest("GET", `/v1/financial_connections/accounts/${encodeURIComponent(id)}/owners`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Accounts/Persons.js
var PersonResource = class extends StripeResource {
  static {
    __name(this, "PersonResource");
  }
  /**
   * Returns a paginated list of Persons associated with an Account.
   * @throws Stripe.RateLimitError
   */
  list(accountId, params, options) {
    return this._makeRequest("GET", `/v2/core/accounts/${encodeURIComponent(accountId)}/persons`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                relationship: {
                  kind: "object",
                  fields: { percent_ownership: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Create a Person. Adds an individual to an Account's identity. You can set relationship attributes and identity information at creation.
   * @throws Stripe.RateLimitError
   */
  create(accountId, params, options) {
    return this._makeRequest("POST", `/v2/core/accounts/${encodeURIComponent(accountId)}/persons`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      }
    });
  }
  /**
   * Delete a Person associated with an Account.
   * @throws Stripe.RateLimitError
   */
  del(accountId, id, params, options) {
    return this._makeRequest("DELETE", `/v2/core/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a Person associated with an Account.
   * @throws Stripe.RateLimitError
   */
  retrieve(accountId, id, params, options) {
    return this._makeRequest("GET", `/v2/core/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      }
    });
  }
  /**
   * Updates a Person associated with an Account.
   * @throws Stripe.RateLimitError
   */
  update(accountId, id, params, options) {
    return this._makeRequest("POST", `/v2/core/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Accounts/PersonTokens.js
var PersonTokenResource = class extends StripeResource {
  static {
    __name(this, "PersonTokenResource");
  }
  /**
   * Creates a single-use token that represents the details for a person. Use this when you create or update persons associated with an Account v2. Learn more about [account tokens](https://docs.stripe.com/connect/account-tokens).
   * You can only create person tokens with your application's publishable key and in live mode. You can use your application's secret key to create person tokens only in test mode.
   * @throws Stripe.RateLimitError
   */
  create(accountId, params, options) {
    return this._makeRequest("POST", `/v2/core/accounts/${encodeURIComponent(accountId)}/person_tokens`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          relationship: {
            kind: "object",
            fields: { percent_ownership: { kind: "decimal_string" } }
          }
        }
      }
    });
  }
  /**
   * Retrieves a Person Token associated with an Account.
   * @throws Stripe.RateLimitError
   */
  retrieve(accountId, id, params, options) {
    return this._makeRequest("GET", `/v2/core/accounts/${encodeURIComponent(accountId)}/person_tokens/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Accounts.js
var AccountResource2 = class extends StripeResource {
  static {
    __name(this, "AccountResource");
  }
  constructor(stripe) {
    super(stripe);
    this.stripe = stripe;
    this.persons = new PersonResource(stripe);
    this.personTokens = new PersonTokenResource(stripe);
  }
  /**
   * Returns a list of Accounts.
   * @throws Stripe.RateLimitError
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/core/accounts", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                identity: {
                  kind: "object",
                  fields: {
                    individual: {
                      kind: "object",
                      fields: {
                        relationship: {
                          kind: "object",
                          fields: { percent_ownership: { kind: "decimal_string" } }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Create an Account that represents a company, individual, or other entity that your business interacts with. Accounts contain identifying information about the entity, and configurations that store the features an account has access to. An account can be configured as any or all of the following configurations: Customer, Merchant and/or Recipient.
   * @throws Stripe.RateLimitError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/accounts", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the details of an Account.
   * @throws Stripe.RateLimitError
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/core/accounts/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates the details of an Account.
   * @throws Stripe.RateLimitError
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/core/accounts/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Removes access to the Account and its associated resources. Closed Accounts can no longer be operated on, but limited information can still be retrieved through the API in order to be able to track their history.
   * @throws Stripe.RateLimitError
   */
  close(id, params, options) {
    return this._makeRequest("POST", `/v2/core/accounts/${encodeURIComponent(id)}/close`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          identity: {
            kind: "object",
            fields: {
              individual: {
                kind: "object",
                fields: {
                  relationship: {
                    kind: "object",
                    fields: { percent_ownership: { kind: "decimal_string" } }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Entitlements/ActiveEntitlements.js
var ActiveEntitlementResource = class extends StripeResource {
  static {
    __name(this, "ActiveEntitlementResource");
  }
  /**
   * Retrieve a list of active entitlements for a customer
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/entitlements/active_entitlements", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieve an active entitlement
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/entitlements/active_entitlements/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/Adjustments.js
var AdjustmentResource = class extends StripeResource {
  static {
    __name(this, "AdjustmentResource");
  }
  /**
   * Returns a list of Adjustments that match the provided filters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/adjustments", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an Adjustment by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/adjustments/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/Alerts.js
var AlertResource = class extends StripeResource {
  static {
    __name(this, "AlertResource");
  }
  /**
   * Lists billing active and inactive alerts
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing/alerts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a billing alert
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/alerts", params, options);
  }
  /**
   * Retrieves a billing alert given an ID
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/alerts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Reactivates this alert, allowing it to trigger again.
   */
  activate(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/alerts/${encodeURIComponent(id)}/activate`, params, options);
  }
  /**
   * Archives this alert, removing it from the list view and APIs. This is non-reversible.
   */
  archive(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/alerts/${encodeURIComponent(id)}/archive`, params, options);
  }
  /**
   * Deactivates this alert, preventing it from triggering.
   */
  deactivate(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/alerts/${encodeURIComponent(id)}/deactivate`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Associations.js
var AssociationResource = class extends StripeResource {
  static {
    __name(this, "AssociationResource");
  }
  /**
   * Finds a tax association object by PaymentIntent id.
   */
  find(params, options) {
    return this._makeRequest("GET", "/v1/tax/associations/find", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ThreeDSecure/Authentications.js
var AuthenticationResource = class extends StripeResource {
  static {
    __name(this, "AuthenticationResource");
  }
  /**
   * Returns a list of 3D Secure Authentications.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/three_d_secure/authentications", params, options, {
      methodType: "list"
    });
  }
  /**
   * This endpoint creates a 3DS Authentication. Refer to the [Create a 3DS Authentication object section of the Standalone 3DS guide](https://docs.stripe.com/payments/3d-secure/standalone-3d-secure#create-a-3ds-authentication-object) for more information.
   *
   * You can pass the submit parameter to automatically submit the 3DS Authentication object when you create it. Refer to the [Submit at creation section of the Standalone 3DS guide](https://docs.stripe.com/payments/3d-secure/standalone-3d-secure#submit-at-creation) for more information.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/three_d_secure/authentications", params, options);
  }
  /**
   * This endpoint retrieves a 3DS Authentication.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/three_d_secure/authentications/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * This endpoint cancels a 3DS Authentication. You can cancel a 3DS Authentication object when it's in a non-final status:
   * requires_submission or requires_challenge.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/three_d_secure/authentications/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * This endpoint submits a 3DS Authentication. You can submit a 3DS Authentication object when it has status requires_submission. Refer to the [Submit the 3DS Authentication object section of the Standalone 3DS guide](https://docs.stripe.com/payments/3d-secure/standalone-3d-secure#submit-the-3ds-authentication-object) for more information.
   */
  submit(id, params, options) {
    return this._makeRequest("POST", `/v1/three_d_secure/authentications/${encodeURIComponent(id)}/submit`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Authorizations.js
var AuthorizationResource = class extends StripeResource {
  static {
    __name(this, "AuthorizationResource");
  }
  /**
   * Returns a list of Issuing Authorization objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/authorizations", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                transactions: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      purchase_details: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fleet: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  reported_breakdown: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        fuel: {
                                          kind: "nullable",
                                          inner: {
                                            kind: "object",
                                            fields: {
                                              gross_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        non_fuel: {
                                          kind: "nullable",
                                          inner: {
                                            kind: "object",
                                            fields: {
                                              gross_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        tax: {
                                          kind: "nullable",
                                          inner: {
                                            kind: "object",
                                            fields: {
                                              local_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              national_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            },
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  quantity_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  unit_cost_decimal: { kind: "decimal_string" }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves an Issuing Authorization object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/authorizations/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates the specified Issuing Authorization object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/authorizations/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * [Deprecated] Approves a pending Issuing Authorization object. This request should be made within the timeout window of the [real-time authorization](https://docs.stripe.com/docs/issuing/controls/real-time-authorizations) flow.
   * This method is deprecated. Instead, [respond directly to the webhook request to approve an authorization](https://docs.stripe.com/docs/issuing/controls/real-time-authorizations#authorization-handling).
   * @deprecated
   */
  approve(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/authorizations/${encodeURIComponent(id)}/approve`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * [Deprecated] Declines a pending Issuing Authorization object. This request should be made within the timeout window of the [real time authorization](https://docs.stripe.com/docs/issuing/controls/real-time-authorizations) flow.
   * This method is deprecated. Instead, [respond directly to the webhook request to decline an authorization](https://docs.stripe.com/docs/issuing/controls/real-time-authorizations#authorization-handling).
   * @deprecated
   */
  decline(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/authorizations/${encodeURIComponent(id)}/decline`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Issuing/Authorizations.js
var AuthorizationResource2 = class extends StripeResource {
  static {
    __name(this, "AuthorizationResource");
  }
  /**
   * Create a test-mode authorization.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/issuing/authorizations", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "object",
            fields: {
              reported_breakdown: {
                kind: "object",
                fields: {
                  fuel: {
                    kind: "object",
                    fields: { gross_amount_decimal: { kind: "decimal_string" } }
                  },
                  non_fuel: {
                    kind: "object",
                    fields: { gross_amount_decimal: { kind: "decimal_string" } }
                  },
                  tax: {
                    kind: "object",
                    fields: {
                      local_amount_decimal: { kind: "decimal_string" },
                      national_amount_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "object",
            fields: {
              quantity_decimal: { kind: "decimal_string" },
              unit_cost_decimal: { kind: "decimal_string" }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Capture a test-mode authorization.
   */
  capture(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/capture`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "object",
            fields: {
              fleet: {
                kind: "object",
                fields: {
                  reported_breakdown: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      non_fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      tax: {
                        kind: "object",
                        fields: {
                          local_amount_decimal: { kind: "decimal_string" },
                          national_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              },
              fuel: {
                kind: "object",
                fields: {
                  quantity_decimal: { kind: "decimal_string" },
                  unit_cost_decimal: { kind: "decimal_string" }
                }
              },
              receipt: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: { quantity: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Expire a test-mode Authorization.
   */
  expire(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/expire`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Finalize the amount on an Authorization prior to capture, when the initial authorization was for an estimated amount.
   */
  finalizeAmount(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/finalize_amount`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "object",
            fields: {
              reported_breakdown: {
                kind: "object",
                fields: {
                  fuel: {
                    kind: "object",
                    fields: { gross_amount_decimal: { kind: "decimal_string" } }
                  },
                  non_fuel: {
                    kind: "object",
                    fields: { gross_amount_decimal: { kind: "decimal_string" } }
                  },
                  tax: {
                    kind: "object",
                    fields: {
                      local_amount_decimal: { kind: "decimal_string" },
                      national_amount_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "object",
            fields: {
              quantity_decimal: { kind: "decimal_string" },
              unit_cost_decimal: { kind: "decimal_string" }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Respond to a fraud challenge on a testmode Issuing authorization, simulating either a confirmation of fraud or a correction of legitimacy.
   */
  respond(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/fraud_challenges/respond`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Increment a test-mode Authorization.
   */
  increment(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/increment`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Reverse a test-mode Authorization.
   */
  reverse(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/authorizations/${encodeURIComponent(id)}/reverse`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          fleet: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                reported_breakdown: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      non_fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            gross_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tax: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            local_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            national_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          fuel: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_cost_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          transactions: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Calculations.js
var CalculationResource = class extends StripeResource {
  static {
    __name(this, "CalculationResource");
  }
  /**
   * Retrieves a Tax Calculation object, if the calculation hasn't expired.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/calculations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Calculates tax based on the input and returns a Tax Calculation object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tax/calculations", params, options);
  }
  /**
   * Retrieves the line items of a tax calculation as a collection, if the calculation hasn't expired.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/calculations/${encodeURIComponent(id)}/line_items`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Cardholders.js
var CardholderResource = class extends StripeResource {
  static {
    __name(this, "CardholderResource");
  }
  /**
   * Returns a list of Issuing Cardholder objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/cardholders", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new Issuing Cardholder object that can be issued cards.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/issuing/cardholders", params, options);
  }
  /**
   * Retrieves an Issuing Cardholder object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/cardholders/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified Issuing Cardholder object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/cardholders/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Cards.js
var CardResource = class extends StripeResource {
  static {
    __name(this, "CardResource");
  }
  /**
   * Returns a list of Issuing Card objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/cards", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an Issuing Card object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/issuing/cards", params, options);
  }
  /**
   * Retrieves an Issuing Card object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/cards/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified Issuing Card object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/cards/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Issuing/Cards.js
var CardResource2 = class extends StripeResource {
  static {
    __name(this, "CardResource");
  }
  /**
   * Updates the shipping status of the specified Issuing Card object to delivered.
   */
  deliverCard(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/cards/${encodeURIComponent(id)}/shipping/deliver`, params, options);
  }
  /**
   * Updates the shipping status of the specified Issuing Card object to failure.
   */
  failCard(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/cards/${encodeURIComponent(id)}/shipping/fail`, params, options);
  }
  /**
   * Updates the shipping status of the specified Issuing Card object to returned.
   */
  returnCard(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/cards/${encodeURIComponent(id)}/shipping/return`, params, options);
  }
  /**
   * Updates the shipping status of the specified Issuing Card object to shipped.
   */
  shipCard(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/cards/${encodeURIComponent(id)}/shipping/ship`, params, options);
  }
  /**
   * Updates the shipping status of the specified Issuing Card object to submitted. This method requires Stripe Version ‘2024-09-30.acacia' or later.
   */
  submitCard(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/cards/${encodeURIComponent(id)}/shipping/submit`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/BillingPortal/Configurations.js
var ConfigurationResource = class extends StripeResource {
  static {
    __name(this, "ConfigurationResource");
  }
  /**
   * Returns a list of configurations that describe the functionality of the customer portal.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing_portal/configurations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a configuration that describes the functionality and behavior of a PortalSession
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing_portal/configurations", params, options);
  }
  /**
   * Retrieves a configuration that describes the functionality of the customer portal.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing_portal/configurations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a configuration that describes the functionality of the customer portal.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/billing_portal/configurations/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/Configurations.js
var ConfigurationResource2 = class extends StripeResource {
  static {
    __name(this, "ConfigurationResource");
  }
  /**
   * Deletes a Configuration object.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/terminal/configurations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a Configuration object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/terminal/configurations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a new Configuration object.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/configurations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of Configuration objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/terminal/configurations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new Configuration object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/terminal/configurations", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/ConfirmationTokens.js
var ConfirmationTokenResource = class extends StripeResource {
  static {
    __name(this, "ConfirmationTokenResource");
  }
  /**
   * Creates a test mode Confirmation Token server side for your integration tests.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/confirmation_tokens", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/ConnectionTokens.js
var ConnectionTokenResource = class extends StripeResource {
  static {
    __name(this, "ConnectionTokenResource");
  }
  /**
   * To connect to a reader the Stripe Terminal SDK needs to retrieve a short-lived connection token from Stripe, proxied through your server. On your backend, add an endpoint that creates and returns a connection token.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/terminal/connection_tokens", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/CreditBalanceSummary.js
var CreditBalanceSummaryResource = class extends StripeResource {
  static {
    __name(this, "CreditBalanceSummaryResource");
  }
  /**
   * Retrieves the credit balance summary for a customer.
   */
  retrieve(params, options) {
    return this._makeRequest("GET", "/v1/billing/credit_balance_summary", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/CreditBalanceTransactions.js
var CreditBalanceTransactionResource = class extends StripeResource {
  static {
    __name(this, "CreditBalanceTransactionResource");
  }
  /**
   * Retrieve a list of credit balance transactions.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing/credit_balance_transactions", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a credit balance transaction.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/credit_balance_transactions/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/CreditGrants.js
var CreditGrantResource = class extends StripeResource {
  static {
    __name(this, "CreditGrantResource");
  }
  /**
   * Retrieve a list of credit grants.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing/credit_grants", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a credit grant.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/credit_grants", params, options);
  }
  /**
   * Retrieves a credit grant.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/credit_grants/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a credit grant.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/credit_grants/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Expires a credit grant.
   */
  expire(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/credit_grants/${encodeURIComponent(id)}/expire`, params, options);
  }
  /**
   * Voids a credit grant.
   */
  voidGrant(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/credit_grants/${encodeURIComponent(id)}/void`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/CreditReversals.js
var CreditReversalResource = class extends StripeResource {
  static {
    __name(this, "CreditReversalResource");
  }
  /**
   * Returns a list of CreditReversals.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/credit_reversals", params, options, {
      methodType: "list"
    });
  }
  /**
   * Reverses a ReceivedCredit and creates a CreditReversal object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/credit_reversals", params, options);
  }
  /**
   * Retrieves the details of an existing CreditReversal by passing the unique CreditReversal ID from either the CreditReversal creation request or CreditReversal list
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/credit_reversals/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Customers.js
var CustomerResource = class extends StripeResource {
  static {
    __name(this, "CustomerResource");
  }
  /**
   * Create a test incoming bank transfer
   */
  fundCashBalance(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/customers/${encodeURIComponent(id)}/fund_cash_balance`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/DebitReversals.js
var DebitReversalResource = class extends StripeResource {
  static {
    __name(this, "DebitReversalResource");
  }
  /**
   * Returns a list of DebitReversals.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/debit_reversals", params, options, {
      methodType: "list"
    });
  }
  /**
   * Reverses a ReceivedDebit and creates a DebitReversal object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/debit_reversals", params, options);
  }
  /**
   * Retrieves a DebitReversal object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/debit_reversals/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Disputes.js
var DisputeResource = class extends StripeResource {
  static {
    __name(this, "DisputeResource");
  }
  /**
   * Returns a list of Issuing Dispute objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/disputes", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an Issuing Dispute object. Individual pieces of evidence within the evidence object are optional at this point. Stripe only validates that required evidence is present during submission. Refer to [Dispute reasons and evidence](https://docs.stripe.com/docs/issuing/purchases/disputes#dispute-reasons-and-evidence) for more details about evidence requirements.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/issuing/disputes", params, options);
  }
  /**
   * Retrieves an Issuing Dispute object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/disputes/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified Issuing Dispute object by setting the values of the parameters passed. Any parameters not provided will be left unchanged. Properties on the evidence object can be unset by passing in an empty string.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/disputes/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Submits an Issuing Dispute to the card network. Stripe validates that all evidence fields required for the dispute's reason are present. For more details, see [Dispute reasons and evidence](https://docs.stripe.com/docs/issuing/purchases/disputes#dispute-reasons-and-evidence).
   */
  submit(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/disputes/${encodeURIComponent(id)}/submit`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Radar/EarlyFraudWarnings.js
var EarlyFraudWarningResource = class extends StripeResource {
  static {
    __name(this, "EarlyFraudWarningResource");
  }
  /**
   * Returns a list of early fraud warnings.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/radar/early_fraud_warnings", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an early fraud warning that has previously been created.
   *
   * Please refer to the [early fraud warning](https://docs.stripe.com/api#early_fraud_warning_object) object reference for more details.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/radar/early_fraud_warnings/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/EventDestinations.js
var EventDestinationResource = class extends StripeResource {
  static {
    __name(this, "EventDestinationResource");
  }
  /**
   * Lists all event destinations.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/core/event_destinations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create a new event destination.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/event_destinations", params, options);
  }
  /**
   * Delete an event destination.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v2/core/event_destinations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the details of an event destination.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/core/event_destinations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update the details of an event destination.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/core/event_destinations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Disable an event destination.
   */
  disable(id, params, options) {
    return this._makeRequest("POST", `/v2/core/event_destinations/${encodeURIComponent(id)}/disable`, params, options);
  }
  /**
   * Enable an event destination.
   */
  enable(id, params, options) {
    return this._makeRequest("POST", `/v2/core/event_destinations/${encodeURIComponent(id)}/enable`, params, options);
  }
  /**
   * Send a `ping` event to an event destination.
   */
  ping(id, params, options) {
    return this._makeRequest("POST", `/v2/core/event_destinations/${encodeURIComponent(id)}/ping`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Events.js
var EventResource = class extends StripeResource {
  static {
    __name(this, "EventResource");
  }
  /**
   * List events, going back up to 30 days.
   */
  list(params, options) {
    const transformResponseData = /* @__PURE__ */ __name((response) => {
      return {
        ...response,
        data: response.data.map(this.addFetchRelatedObjectIfNeeded.bind(this))
      };
    }, "transformResponseData");
    return this._makeRequest("GET", "/v2/core/events", params, options, {
      methodType: "list",
      transformResponseData
    });
  }
  /**
   * Retrieves the details of an event if it was created in the last 30 days. Supply the unique
   * identifier of the event, which might have been delivered to your event destination.
   */
  retrieve(id, params, options) {
    const transformResponseData = /* @__PURE__ */ __name((response) => {
      return this.addFetchRelatedObjectIfNeeded(response);
    }, "transformResponseData");
    return this._makeRequest("GET", `/v2/core/events/${encodeURIComponent(id)}`, params, options, {
      transformResponseData
    });
  }
  /**
   * @private
   *
   * For internal use in stripe-node.
   *
   * @param pulledEvent The retrieved event object
   * @returns The retrieved event object with a fetchRelatedObject method,
   * if pulledEvent.related_object is valid (non-null and has a url)
   */
  addFetchRelatedObjectIfNeeded(pulledEvent) {
    if (!pulledEvent.related_object || !pulledEvent.related_object.url) {
      return pulledEvent;
    }
    return {
      ...pulledEvent,
      fetchRelatedObject: /* @__PURE__ */ __name(() => this._makeRequest("GET", pulledEvent.related_object.url, void 0, {
        stripeContext: pulledEvent.context,
        headers: {
          "Stripe-Request-Trigger": `event=${pulledEvent.id}`
        }
      }), "fetchRelatedObject")
    };
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Entitlements/Features.js
var FeatureResource = class extends StripeResource {
  static {
    __name(this, "FeatureResource");
  }
  /**
   * Retrieve a list of features
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/entitlements/features", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a feature
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/entitlements/features", params, options);
  }
  /**
   * Retrieves a feature
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/entitlements/features/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update a feature's metadata or permanently deactivate it.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/entitlements/features/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/FeedbackOptions.js
var FeedbackOptionResource = class extends StripeResource {
  static {
    __name(this, "FeedbackOptionResource");
  }
  /**
   * Returns a list of your feedback options.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing/feedback_options", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new feedback option.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/feedback_options", params, options);
  }
  /**
   * Retrieves a feedback option object given an ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/feedback_options/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the description of an existing feedback option.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/feedback_options/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Deactivates a feedback option. Deactivated feedback options cannot be used in portal configurations.
   */
  deactivate(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/feedback_options/${encodeURIComponent(id)}/deactivate`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/FinancialAccounts.js
var FinancialAccountResource = class extends StripeResource {
  static {
    __name(this, "FinancialAccountResource");
  }
  /**
   * Returns a list of FinancialAccounts.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/financial_accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new FinancialAccount. Each connected account can have up to three FinancialAccounts by default.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/financial_accounts", params, options);
  }
  /**
   * Retrieves the details of a FinancialAccount.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/financial_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the details of a FinancialAccount.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/financial_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Closes a FinancialAccount. A FinancialAccount can only be closed if it has a zero balance, has no pending InboundTransfers, and has canceled all attached Issuing cards.
   */
  close(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/financial_accounts/${encodeURIComponent(id)}/close`, params, options);
  }
  /**
   * Updates the Features associated with a FinancialAccount.
   */
  updateFeatures(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/financial_accounts/${encodeURIComponent(id)}/features`, params, options);
  }
  /**
   * Retrieves Features information associated with the FinancialAccount.
   */
  retrieveFeatures(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/financial_accounts/${encodeURIComponent(id)}/features`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/FinancialAccounts.js
var FinancialAccountResource2 = class extends StripeResource {
  static {
    __name(this, "FinancialAccountResource");
  }
  /**
   * Returns a list of FinancialAccounts in your account that match the provided filters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/financial_accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an existing FinancialAccount.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/financial_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing FinancialAccount using the provided parameters.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/financial_accounts/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/FinancialAddresses.js
var FinancialAddressResource = class extends StripeResource {
  static {
    __name(this, "FinancialAddressResource");
  }
  /**
   * List all FinancialAddresses for a FinancialAccount (V2 shape).
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/financial_addresses", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create a new FinancialAddress for a FinancialAccount (V2 shape).
   * @throws Stripe.FinancialAccountNotOpenError
   * @throws Stripe.FeatureNotEnabledError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/financial_addresses", params, options);
  }
  /**
   * Retrieve a FinancialAddress (V2 shape).
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/financial_addresses/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/TestHelpers/FinancialAddresses.js
var FinancialAddressResource2 = class extends StripeResource {
  static {
    __name(this, "FinancialAddressResource");
  }
  /**
   * Simulate crediting a FinancialAddress in a Sandbox environment. This can be used to add virtual funds and increase your balance for testing.
   * @throws Stripe.FeatureNotEnabledError
   */
  credit(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/test_helpers/financial_addresses/${encodeURIComponent(id)}/credit`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Vault/GbBankAccounts.js
var GbBankAccountResource = class extends StripeResource {
  static {
    __name(this, "GbBankAccountResource");
  }
  /**
   * List objects that can be used as destinations for outbound money movement via OutboundPayment.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/core/vault/gb_bank_accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create a GB bank account.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.CannotProceedError
   * @throws Stripe.InvalidVaultedCredentialError
   * @throws Stripe.QuotaExceededError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/vault/gb_bank_accounts", params, options);
  }
  /**
   * Retrieve a GB bank account.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/core/vault/gb_bank_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Archive a GBBankAccount object. Archived GBBankAccount objects cannot be used as outbound destinations
   * and will not appear in the outbound destination list.
   * @throws Stripe.CannotProceedError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  archive(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/gb_bank_accounts/${encodeURIComponent(id)}/archive`, params, options);
  }
  /**
   * Unarchive a GBBankAccount object.
   * @throws Stripe.ControlledByAlternateResourceError
   */
  unarchive(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/gb_bank_accounts/${encodeURIComponent(id)}/unarchive`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Commerce/ProductCatalog/Imports.js
var ImportResource = class extends StripeResource {
  static {
    __name(this, "ImportResource");
  }
  /**
   * Returns a list of ProductCatalogImport objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/commerce/product_catalog/imports", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                status_details: {
                  kind: "object",
                  fields: {
                    processing: {
                      kind: "object",
                      fields: {
                        error_count: { kind: "int64_string" },
                        success_count: { kind: "int64_string" }
                      }
                    },
                    succeeded: {
                      kind: "object",
                      fields: { success_count: { kind: "int64_string" } }
                    },
                    succeeded_with_errors: {
                      kind: "object",
                      fields: {
                        error_count: { kind: "int64_string" },
                        error_file: {
                          kind: "object",
                          fields: { size: { kind: "int64_string" } }
                        },
                        samples: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: { row: { kind: "int64_string" } }
                          }
                        },
                        success_count: { kind: "int64_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a ProductCatalogImport.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/commerce/product_catalog/imports", params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          status_details: {
            kind: "object",
            fields: {
              processing: {
                kind: "object",
                fields: {
                  error_count: { kind: "int64_string" },
                  success_count: { kind: "int64_string" }
                }
              },
              succeeded: {
                kind: "object",
                fields: { success_count: { kind: "int64_string" } }
              },
              succeeded_with_errors: {
                kind: "object",
                fields: {
                  error_count: { kind: "int64_string" },
                  error_file: {
                    kind: "object",
                    fields: { size: { kind: "int64_string" } }
                  },
                  samples: {
                    kind: "array",
                    element: {
                      kind: "object",
                      fields: { row: { kind: "int64_string" } }
                    }
                  },
                  success_count: { kind: "int64_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves a ProductCatalogImport by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/commerce/product_catalog/imports/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          status_details: {
            kind: "object",
            fields: {
              processing: {
                kind: "object",
                fields: {
                  error_count: { kind: "int64_string" },
                  success_count: { kind: "int64_string" }
                }
              },
              succeeded: {
                kind: "object",
                fields: { success_count: { kind: "int64_string" } }
              },
              succeeded_with_errors: {
                kind: "object",
                fields: {
                  error_count: { kind: "int64_string" },
                  error_file: {
                    kind: "object",
                    fields: { size: { kind: "int64_string" } }
                  },
                  samples: {
                    kind: "array",
                    element: {
                      kind: "object",
                      fields: { row: { kind: "int64_string" } }
                    }
                  },
                  success_count: { kind: "int64_string" }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/InboundTransfers.js
var InboundTransferResource = class extends StripeResource {
  static {
    __name(this, "InboundTransferResource");
  }
  /**
   * Transitions a test mode created InboundTransfer to the failed status. The InboundTransfer must already be in the processing state.
   */
  fail(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/inbound_transfers/${encodeURIComponent(id)}/fail`, params, options);
  }
  /**
   * Marks the test mode InboundTransfer object as returned and links the InboundTransfer to a ReceivedDebit. The InboundTransfer must already be in the succeeded state.
   */
  returnInboundTransfer(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/inbound_transfers/${encodeURIComponent(id)}/return`, params, options);
  }
  /**
   * Transitions a test mode created InboundTransfer to the succeeded status. The InboundTransfer must already be in the processing state.
   */
  succeed(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/inbound_transfers/${encodeURIComponent(id)}/succeed`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/InboundTransfers.js
var InboundTransferResource2 = class extends StripeResource {
  static {
    __name(this, "InboundTransferResource");
  }
  /**
   * Returns a list of InboundTransfers sent from the specified FinancialAccount.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/inbound_transfers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an InboundTransfer.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/inbound_transfers", params, options);
  }
  /**
   * Retrieves the details of an existing InboundTransfer.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/inbound_transfers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancels an InboundTransfer.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/inbound_transfers/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/InboundTransfers.js
var InboundTransferResource3 = class extends StripeResource {
  static {
    __name(this, "InboundTransferResource");
  }
  /**
   * Retrieves a list of InboundTransfers.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/inbound_transfers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an InboundTransfer to pull funds from a bank account into a financial account. Per-transfer and rolling weekly limits vary by account and payment rail. See [transfer limits](https://docs.stripe.com/treasury/add-funds#transfer-limits).
   * @throws Stripe.BlockedByStripeError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/inbound_transfers", params, options);
  }
  /**
   * Retrieve an InboundTransfer by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/inbound_transfers/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Apps/Installs.js
var InstallResource = class extends StripeResource {
  static {
    __name(this, "InstallResource");
  }
  /**
   * Returns a list of app installs. An app developer filtering by its own app with its own key sees that app's installs across the accounts that installed it. An app developer acting on a connected account through Stripe-Account and filtering by its app sees that account's installs of the app, and an embedding platform acting on a connected account sees only the installs it created there. Other callers see the installs on their own account. A live key lists live installs and a test key lists test installs; the key of an app's managed sandbox filtering by app lists that app's installs across every sandbox.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/apps/installs", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an app install. An account installs its own private app with its own key; public and testing installs are made from the Dashboard. An app developer acting on a connected account through Stripe-Account installs or reinstalls its app there, and an embedding platform can do the same once the app's developer approves its request to embed the app. For a private app, creating an install installs the newest completed upload; when that version is already installed with nothing pending, the existing install is returned.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/apps/installs", params, options);
  }
  /**
   * Retrieves an app install. The installing account, the app's developer (with the keys of the account that owns the app or of the app's managed sandbox), and the embedding platform that created the install can retrieve it.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/apps/installs/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Reauthorizes an app install. The installer grants the permissions, content security policy entries, and endpoints that the version being installed requests. An account reauthorizes its own installs on any channel with its own key, which grants all of that access, so only give app_install_write to keys that may approve an app's access. App developers and embedding platforms reauthorize installs on connected accounts through Stripe-Account. An app developer can't grant new access. An embedding platform can grant new access only once the app's developer approves its request to embed the app. For private apps, the version being installed is the newest completed upload.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/apps/installs/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Uninstalls an app from the account that installed it.
   */
  uninstall(id, params, options) {
    return this._makeRequest("POST", `/v1/apps/installs/${encodeURIComponent(id)}/uninstall`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Locations.js
var LocationResource = class extends StripeResource {
  static {
    __name(this, "LocationResource");
  }
  /**
   * Retrieve a list of all tax locations. Tax locations can represent the venues for services, tickets, or other product types.
   *
   * The response includes detailed information for each tax location, such as its address, type, and description.
   *
   * You can paginate through the list by using the limit parameter to control the number of results returned in each request.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/tax/locations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create a tax location to use in calculating taxes for a service, ticket, or other type of product. The resulting object contains the ID, address, type, and description of the tax location.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tax/locations", params, options);
  }
  /**
   * Fetch the details of a specific tax location using its unique identifier. Use a tax location to calculate taxes based on the location of the end product, such as a performance, instead of the customer address. For more details, check the [integration guide](https://docs.stripe.com/tax/tax-for-tickets/integration-guide).
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/locations/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/Locations.js
var LocationResource2 = class extends StripeResource {
  static {
    __name(this, "LocationResource");
  }
  /**
   * Deletes a Location object.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/terminal/locations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a Location object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/terminal/locations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a Location object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/locations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of Location objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/terminal/locations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new Location object.
   * For further details, including which address fields are required in each country, see the [Manage locations](https://docs.stripe.com/docs/terminal/fleet/locations) guide.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/terminal/locations", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/MeterEventAdjustments.js
var MeterEventAdjustmentResource = class extends StripeResource {
  static {
    __name(this, "MeterEventAdjustmentResource");
  }
  /**
   * Creates a billing meter event adjustment.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/meter_event_adjustments", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Billing/MeterEventAdjustments.js
var MeterEventAdjustmentResource2 = class extends StripeResource {
  static {
    __name(this, "MeterEventAdjustmentResource");
  }
  /**
   * Creates a meter event adjustment to cancel a previously sent meter event.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/billing/meter_event_adjustments", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Billing/MeterEventSession.js
var MeterEventSessionResource = class extends StripeResource {
  static {
    __name(this, "MeterEventSessionResource");
  }
  /**
   * Creates a meter event session to send usage on the high-throughput meter event stream. Authentication tokens are only valid for 15 minutes, so you need to create a new meter event session when your token expires.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/billing/meter_event_session", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Billing/MeterEventStream.js
var MeterEventStreamResource = class extends StripeResource {
  static {
    __name(this, "MeterEventStreamResource");
  }
  /**
   * Creates meter events. Events are processed asynchronously, including validation. Requires a meter event session for authentication. Supports up to 10,000 requests per second in livemode. For even higher rate-limits, contact sales.
   * @throws Stripe.TemporarySessionExpiredError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/billing/meter_event_stream", params, options, {
      apiBase: "meter_events"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/MeterEvents.js
var MeterEventResource = class extends StripeResource {
  static {
    __name(this, "MeterEventResource");
  }
  /**
   * Creates a billing meter event.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/meter_events", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Billing/MeterEvents.js
var MeterEventResource2 = class extends StripeResource {
  static {
    __name(this, "MeterEventResource");
  }
  /**
   * Creates a meter event. Events are validated synchronously, but are processed asynchronously. Supports up to 1,000 events per second in livemode. For higher rate-limits, please use meter event streams instead.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/billing/meter_events", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/Meters.js
var MeterResource = class extends StripeResource {
  static {
    __name(this, "MeterResource");
  }
  /**
   * Retrieve a list of billing meters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/billing/meters", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a billing meter.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing/meters", params, options);
  }
  /**
   * Retrieves a billing meter given an ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/meters/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a billing meter.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/meters/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * When a meter is deactivated, no more meter events will be accepted for this meter. You can't attach a deactivated meter to a price.
   */
  deactivate(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/meters/${encodeURIComponent(id)}/deactivate`, params, options);
  }
  /**
   * When a meter is reactivated, events for this meter can be accepted and you can attach the meter to a price.
   */
  reactivate(id, params, options) {
    return this._makeRequest("POST", `/v1/billing/meters/${encodeURIComponent(id)}/reactivate`, params, options);
  }
  /**
   * Retrieve a list of billing meter event summaries.
   */
  listEventSummaries(id, params, options) {
    return this._makeRequest("GET", `/v1/billing/meters/${encodeURIComponent(id)}/event_summaries`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/TestHelpers/MoneyManagement.js
var MoneyManagementResource = class extends StripeResource {
  static {
    __name(this, "MoneyManagementResource");
  }
  /**
   * Creates a RecipientVerification with a specified match result for testing purposes in a Sandbox environment.
   */
  recipientVerifications(params, options) {
    return this._makeRequest("POST", "/v2/test_helpers/money_management/recipient_verifications", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/OnboardingLinks.js
var OnboardingLinkResource = class extends StripeResource {
  static {
    __name(this, "OnboardingLinkResource");
  }
  /**
   * Creates a new OnboardingLink object that contains a redirect_url used for onboarding onto Tap to Pay on iPhone.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/terminal/onboarding_links", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Climate/Orders.js
var OrderResource = class extends StripeResource {
  static {
    __name(this, "OrderResource");
  }
  /**
   * Lists all Climate order objects. The orders are returned sorted by creation date, with the
   * most recently created orders appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/climate/orders", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: { metric_tons: { kind: "decimal_string" } }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a Climate order object for a given Climate product. The order will be processed immediately
   * after creation and payment will be deducted your Stripe balance.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/climate/orders", params, options, {
      requestSchema: {
        kind: "object",
        fields: { metric_tons: { kind: "decimal_string" } }
      },
      responseSchema: {
        kind: "object",
        fields: { metric_tons: { kind: "decimal_string" } }
      }
    });
  }
  /**
   * Retrieves the details of a Climate order object with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/climate/orders/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: { metric_tons: { kind: "decimal_string" } }
      }
    });
  }
  /**
   * Updates the specified order by setting the values of the parameters passed.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/climate/orders/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: { metric_tons: { kind: "decimal_string" } }
      }
    });
  }
  /**
   * Cancels a Climate order. You can cancel an order within 24 hours of creation. Stripe refunds the
   * reservation amount_subtotal, but not the amount_fees for user-triggered cancellations. Frontier
   * might cancel reservations if suppliers fail to deliver. If Frontier cancels the reservation, Stripe
   * provides 90 days advance notice and refunds the amount_total.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/climate/orders/${encodeURIComponent(id)}/cancel`, params, options, {
      responseSchema: {
        kind: "object",
        fields: { metric_tons: { kind: "decimal_string" } }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/OutboundPayments.js
var OutboundPaymentResource = class extends StripeResource {
  static {
    __name(this, "OutboundPaymentResource");
  }
  /**
   * Updates a test mode created OutboundPayment with tracking details. The OutboundPayment must not be cancelable, and cannot be in the canceled or failed states.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_payments/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Transitions a test mode created OutboundPayment to the failed status. The OutboundPayment must already be in the processing state.
   */
  fail(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_payments/${encodeURIComponent(id)}/fail`, params, options);
  }
  /**
   * Transitions a test mode created OutboundPayment to the posted status. The OutboundPayment must already be in the processing state.
   */
  post(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_payments/${encodeURIComponent(id)}/post`, params, options);
  }
  /**
   * Transitions a test mode created OutboundPayment to the returned status. The OutboundPayment must already be in the processing state.
   */
  returnOutboundPayment(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_payments/${encodeURIComponent(id)}/return`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/OutboundPayments.js
var OutboundPaymentResource2 = class extends StripeResource {
  static {
    __name(this, "OutboundPaymentResource");
  }
  /**
   * Returns a list of OutboundPayments sent from the specified FinancialAccount.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/outbound_payments", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an OutboundPayment.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/outbound_payments", params, options);
  }
  /**
   * Retrieves the details of an existing OutboundPayment by passing the unique OutboundPayment ID from either the OutboundPayment creation request or OutboundPayment list.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/outbound_payments/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancel an OutboundPayment.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/outbound_payments/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/OutboundPayments.js
var OutboundPaymentResource3 = class extends StripeResource {
  static {
    __name(this, "OutboundPaymentResource");
  }
  /**
   * Returns a list of OutboundPayments that match the provided filters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/outbound_payments", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an OutboundPayment.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.InsufficientFundsError
   * @throws Stripe.CapabilityNotEnabledError
   * @throws Stripe.QuotaExceededError
   * @throws Stripe.RecipientNotNotifiableError
   * @throws Stripe.FeatureNotEnabledError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/outbound_payments", params, options);
  }
  /**
   * Retrieves the details of an existing OutboundPayment by passing the unique OutboundPayment ID from either the OutboundPayment create or list response.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/outbound_payments/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancels an OutboundPayment. Only processing OutboundPayments can be canceled.
   * @throws Stripe.AlreadyCanceledError
   * @throws Stripe.NotCancelableError
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/outbound_payments/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/OutboundSetupIntents.js
var OutboundSetupIntentResource = class extends StripeResource {
  static {
    __name(this, "OutboundSetupIntentResource");
  }
  /**
   * List the OutboundSetupIntent objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/outbound_setup_intents", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create an OutboundSetupIntent object.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.CannotProceedError
   * @throws Stripe.InvalidPayoutMethodError
   * @throws Stripe.QuotaExceededError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/outbound_setup_intents", params, options);
  }
  /**
   * Retrieve an OutboundSetupIntent object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/outbound_setup_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update an OutboundSetupIntent object.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.InvalidPayoutMethodError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/outbound_setup_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancel an OutboundSetupIntent object.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/outbound_setup_intents/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/OutboundTransfers.js
var OutboundTransferResource = class extends StripeResource {
  static {
    __name(this, "OutboundTransferResource");
  }
  /**
   * Updates a test mode created OutboundTransfer with tracking details. The OutboundTransfer must not be cancelable, and cannot be in the canceled or failed states.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_transfers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Transitions a test mode created OutboundTransfer to the failed status. The OutboundTransfer must already be in the processing state.
   */
  fail(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_transfers/${encodeURIComponent(id)}/fail`, params, options);
  }
  /**
   * Transitions a test mode created OutboundTransfer to the posted status. The OutboundTransfer must already be in the processing state.
   */
  post(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_transfers/${encodeURIComponent(id)}/post`, params, options);
  }
  /**
   * Transitions a test mode created OutboundTransfer to the returned status. The OutboundTransfer must already be in the processing state.
   */
  returnOutboundTransfer(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/treasury/outbound_transfers/${encodeURIComponent(id)}/return`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/OutboundTransfers.js
var OutboundTransferResource2 = class extends StripeResource {
  static {
    __name(this, "OutboundTransferResource");
  }
  /**
   * Returns a list of OutboundTransfers sent from the specified FinancialAccount.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/outbound_transfers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an OutboundTransfer.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/treasury/outbound_transfers", params, options);
  }
  /**
   * Retrieves the details of an existing OutboundTransfer by passing the unique OutboundTransfer ID from either the OutboundTransfer creation request or OutboundTransfer list.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/outbound_transfers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * An OutboundTransfer can be canceled if the funds have not yet been paid out.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/treasury/outbound_transfers/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Radar/PaymentEvaluations.js
var PaymentEvaluationResource = class extends StripeResource {
  static {
    __name(this, "PaymentEvaluationResource");
  }
  /**
   * Request a Radar API fraud risk score from Stripe for a payment before sending it for external processor authorization.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/radar/payment_evaluations", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/PayoutIntents.js
var PayoutIntentResource = class extends StripeResource {
  static {
    __name(this, "PayoutIntentResource");
  }
  /**
   * Returns a list of PayoutIntents.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/payout_intents", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a PayoutIntent.
   * @throws Stripe.CapabilityNotEnabledError
   * @throws Stripe.RecipientNotNotifiableError
   * @throws Stripe.FeatureNotEnabledError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/payout_intents", params, options);
  }
  /**
   * Retrieves the details of an existing PayoutIntent by passing the unique PayoutIntent ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/payout_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an editable PayoutIntent in the `pending` or `requires_action` state.
   * @throws Stripe.CapabilityNotEnabledError
   * @throws Stripe.RecipientNotNotifiableError
   * @throws Stripe.FeatureNotEnabledError
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancels a PayoutIntent in the `pending` or `requires_action` state, or a `processing` PayoutIntent with a cancelable OutboundPayment.
   * @throws Stripe.NotCancelableError
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_intents/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Confirms a PayoutIntent in the `requires_action` state, transitioning it to `pending`.
   * @throws Stripe.FxQuoteNeedsRefreshError
   */
  confirm(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_intents/${encodeURIComponent(id)}/confirm`, params, options);
  }
  /**
   * Refreshes the FX quote for a PayoutIntent.
   */
  refreshFxQuote(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_intents/${encodeURIComponent(id)}/refresh_fx_quote`, params, options);
  }
  /**
   * Refreshes the recipient verification for a PayoutIntent.
   */
  refreshRecipientVerification(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_intents/${encodeURIComponent(id)}/refresh_recipient_verification`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/PayoutMethods.js
var PayoutMethodResource = class extends StripeResource {
  static {
    __name(this, "PayoutMethodResource");
  }
  /**
   * List objects that adhere to the PayoutMethod interface.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/payout_methods", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieve a PayoutMethod object.
   * @throws Stripe.InvalidPayoutMethodError
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/payout_methods/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Archive a `PayoutMethod`. Archiving prevents the Payout Method from being used for outbound payments
   * or transfers and omits it from normal list results. To restore list visibility, use the
   * [unarchive endpoint](https://docs.stripe.com/api/v2/money-management/payout-methods/unarchive).
   * @throws Stripe.CannotProceedError
   * @throws Stripe.InvalidPayoutMethodError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  archive(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_methods/${encodeURIComponent(id)}/archive`, params, options);
  }
  /**
   * Unarchive a `PayoutMethod`. Unarchiving restores the Payout Method to normal list results and clears
   * only its archived state. It doesn't guarantee that the Payout Method can be used.
   * @throws Stripe.InvalidPayoutMethodError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  unarchive(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/payout_methods/${encodeURIComponent(id)}/unarchive`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/PayoutMethodsBankAccountSpec.js
var PayoutMethodsBankAccountSpecResource = class extends StripeResource {
  static {
    __name(this, "PayoutMethodsBankAccountSpecResource");
  }
  /**
   * Fetch the specifications for a set of countries to know which
   * credential fields are required, the validations for each fields, and how to translate these
   * country-specific fields to the generic fields in the PayoutMethodBankAccount type.
   */
  retrieve(params, options) {
    return this._makeRequest("GET", "/v2/money_management/payout_methods_bank_account_spec", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/PersonalizationDesigns.js
var PersonalizationDesignResource = class extends StripeResource {
  static {
    __name(this, "PersonalizationDesignResource");
  }
  /**
   * Returns a list of personalization design objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/personalization_designs", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a personalization design object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/issuing/personalization_designs", params, options);
  }
  /**
   * Retrieves a personalization design object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/personalization_designs/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a card personalization object.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/personalization_designs/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Issuing/PersonalizationDesigns.js
var PersonalizationDesignResource2 = class extends StripeResource {
  static {
    __name(this, "PersonalizationDesignResource");
  }
  /**
   * Updates the status of the specified testmode personalization design object to active.
   */
  activate(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/personalization_designs/${encodeURIComponent(id)}/activate`, params, options);
  }
  /**
   * Updates the status of the specified testmode personalization design object to inactive.
   */
  deactivate(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/personalization_designs/${encodeURIComponent(id)}/deactivate`, params, options);
  }
  /**
   * Updates the status of the specified testmode personalization design object to rejected.
   */
  reject(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/personalization_designs/${encodeURIComponent(id)}/reject`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/PhysicalBundles.js
var PhysicalBundleResource = class extends StripeResource {
  static {
    __name(this, "PhysicalBundleResource");
  }
  /**
   * Returns a list of physical bundle objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/physical_bundles", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a physical bundle object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/physical_bundles/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Climate/Products.js
var ProductResource = class extends StripeResource {
  static {
    __name(this, "ProductResource");
  }
  /**
   * Lists all available Climate product objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/climate/products", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: { metric_tons_available: { kind: "decimal_string" } }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the details of a Climate product with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/climate/products/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: { metric_tons_available: { kind: "decimal_string" } }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/Readers.js
var ReaderResource = class extends StripeResource {
  static {
    __name(this, "ReaderResource");
  }
  /**
   * Deletes a Reader object.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/terminal/readers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a Reader object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/terminal/readers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a Reader object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of Reader objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/terminal/readers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new Reader object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/terminal/readers", params, options);
  }
  /**
   * Cancels the current reader action. See [Programmatic Cancellation](https://docs.stripe.com/docs/terminal/payments/collect-card-payment?terminal-sdk-platform=server-driven#programmatic-cancellation) for more details.
   */
  cancelAction(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/cancel_action`, params, options);
  }
  /**
   * Initiates an [input collection flow](https://docs.stripe.com/docs/terminal/features/collect-inputs) on a Reader to display input forms and collect information from your customers.
   */
  collectInputs(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/collect_inputs`, params, options);
  }
  /**
   * Initiates a payment flow on a Reader and updates the PaymentIntent with card details before manual confirmation. See [Collecting a Payment method](https://docs.stripe.com/docs/terminal/payments/collect-card-payment?terminal-sdk-platform=server-driven&process=inspect#collect-a-paymentmethod) for more details.
   */
  collectPaymentMethod(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/collect_payment_method`, params, options);
  }
  /**
   * Finalizes a payment on a Reader. See [Confirming a Payment](https://docs.stripe.com/docs/terminal/payments/collect-card-payment?terminal-sdk-platform=server-driven&process=inspect#confirm-the-paymentintent) for more details.
   */
  confirmPaymentIntent(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/confirm_payment_intent`, params, options);
  }
  /**
   * Initiates a payment flow on a Reader. See [process the payment](https://docs.stripe.com/docs/terminal/payments/collect-card-payment?terminal-sdk-platform=server-driven&process=immediately#process-payment) for more details.
   */
  processPaymentIntent(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/process_payment_intent`, params, options);
  }
  /**
   * Initiates a SetupIntent flow on a Reader. See [Save directly without charging](https://docs.stripe.com/docs/terminal/features/saving-payment-details/save-directly) for more details.
   */
  processSetupIntent(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/process_setup_intent`, params, options);
  }
  /**
   * Initiates an in-person refund on a Reader. See [Refund an Interac Payment](https://docs.stripe.com/docs/terminal/payments/regional?integration-country=CA#refund-an-interac-payment) for more details.
   */
  refundPayment(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/refund_payment`, params, options);
  }
  /**
   * Sets the reader display to show [cart details](https://docs.stripe.com/docs/terminal/features/display).
   */
  setReaderDisplay(id, params, options) {
    return this._makeRequest("POST", `/v1/terminal/readers/${encodeURIComponent(id)}/set_reader_display`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Terminal/Readers.js
var ReaderResource2 = class extends StripeResource {
  static {
    __name(this, "ReaderResource");
  }
  /**
   * Presents a payment method on a simulated reader. Can be used to simulate accepting a payment, saving a card or refunding a transaction.
   */
  presentPaymentMethod(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/terminal/readers/${encodeURIComponent(id)}/present_payment_method`, params, options);
  }
  /**
   * Use this endpoint to trigger a successful input collection on a simulated reader.
   */
  succeedInputCollection(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/terminal/readers/${encodeURIComponent(id)}/succeed_input_collection`, params, options);
  }
  /**
   * Use this endpoint to complete an input collection with a timeout error on a simulated reader.
   */
  timeoutInputCollection(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/terminal/readers/${encodeURIComponent(id)}/timeout_input_collection`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/ReceivedCredits.js
var ReceivedCreditResource = class extends StripeResource {
  static {
    __name(this, "ReceivedCreditResource");
  }
  /**
   * Use this endpoint to simulate a test mode ReceivedCredit initiated by a third party. In live mode, you can't directly create ReceivedCredits initiated by third parties.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/treasury/received_credits", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/ReceivedCredits.js
var ReceivedCreditResource2 = class extends StripeResource {
  static {
    __name(this, "ReceivedCreditResource");
  }
  /**
   * Returns a list of ReceivedCredits.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/received_credits", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an existing ReceivedCredit by passing the unique ReceivedCredit ID from the ReceivedCredit list.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/received_credits/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/ReceivedCredits.js
var ReceivedCreditResource3 = class extends StripeResource {
  static {
    __name(this, "ReceivedCreditResource");
  }
  /**
   * Retrieves a list of ReceivedCredits.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/received_credits", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieve a ReceivedCredit by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/received_credits/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/ReceivedDebits.js
var ReceivedDebitResource = class extends StripeResource {
  static {
    __name(this, "ReceivedDebitResource");
  }
  /**
   * Use this endpoint to simulate a test mode ReceivedDebit initiated by a third party. In live mode, you can't directly create ReceivedDebits initiated by third parties.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/treasury/received_debits", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/ReceivedDebits.js
var ReceivedDebitResource2 = class extends StripeResource {
  static {
    __name(this, "ReceivedDebitResource");
  }
  /**
   * Returns a list of ReceivedDebits.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/received_debits", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an existing ReceivedDebit by passing the unique ReceivedDebit ID from the ReceivedDebit list
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/received_debits/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/RecipientVerifications.js
var RecipientVerificationResource = class extends StripeResource {
  static {
    __name(this, "RecipientVerificationResource");
  }
  /**
   * Creates a RecipientVerification to verify the recipient you intend to send funds to.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/money_management/recipient_verifications", params, options);
  }
  /**
   * Retrieves the details of an existing RecipientVerification by passing the unique RecipientVerification ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/recipient_verifications/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Acknowledges an existing RecipientVerification in the `awaiting_acknowledgement` state.
   */
  acknowledge(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/recipient_verifications/${encodeURIComponent(id)}/acknowledge`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Refunds.js
var RefundResource = class extends StripeResource {
  static {
    __name(this, "RefundResource");
  }
  /**
   * Expire a refund with a status of requires_action.
   */
  expire(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/refunds/${encodeURIComponent(id)}/expire`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Registrations.js
var RegistrationResource = class extends StripeResource {
  static {
    __name(this, "RegistrationResource");
  }
  /**
   * Returns a list of Tax Registration objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/tax/registrations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new Tax Registration object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tax/registrations", params, options);
  }
  /**
   * Returns a Tax Registration object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/registrations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing Tax Registration object.
   *
   * A registration cannot be deleted after it has been created. If you wish to end a registration you may do so by setting expires_at.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/tax/registrations/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Reporting/ReportRuns.js
var ReportRunResource = class extends StripeResource {
  static {
    __name(this, "ReportRunResource");
  }
  /**
   * Returns a list of Report Runs, with the most recent appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/reporting/report_runs", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new object and begin running the report. (Certain report types require a [live-mode API key](https://stripe.com/docs/keys#test-live-modes).)
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/reporting/report_runs", params, options);
  }
  /**
   * Retrieves the details of an existing Report Run.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/reporting/report_runs/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Reporting/ReportTypes.js
var ReportTypeResource = class extends StripeResource {
  static {
    __name(this, "ReportTypeResource");
  }
  /**
   * Returns a full list of Report Types.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/reporting/report_types", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a Report Type. (Certain report types require a [live-mode API key](https://stripe.com/docs/keys#test-live-modes).)
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/reporting/report_types/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Forwarding/Requests.js
var RequestResource = class extends StripeResource {
  static {
    __name(this, "RequestResource");
  }
  /**
   * Lists all ForwardingRequest objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/forwarding/requests", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a ForwardingRequest object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/forwarding/requests", params, options);
  }
  /**
   * Retrieves a ForwardingRequest object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/forwarding/requests/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Sigma/ScheduledQueryRuns.js
var ScheduledQueryRunResource = class extends StripeResource {
  static {
    __name(this, "ScheduledQueryRunResource");
  }
  /**
   * Returns a list of scheduled query runs.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/sigma/scheduled_query_runs", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a scheduled query run.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/sigma/scheduled_query_runs/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Apps/Secrets.js
var SecretResource = class extends StripeResource {
  static {
    __name(this, "SecretResource");
  }
  /**
   * List all secrets stored on the given scope.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/apps/secrets", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create or replace a secret in the secret store.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/apps/secrets", params, options);
  }
  /**
   * Finds a secret in the secret store by name and scope.
   */
  find(params, options) {
    return this._makeRequest("GET", "/v1/apps/secrets/find", params, options);
  }
  /**
   * Deletes a secret from the secret store by name and scope.
   */
  deleteWhere(params, options) {
    return this._makeRequest("POST", "/v1/apps/secrets/delete", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/BillingPortal/Sessions.js
var SessionResource = class extends StripeResource {
  static {
    __name(this, "SessionResource");
  }
  /**
   * Creates a session of the customer portal.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/billing_portal/sessions", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Checkout/Sessions.js
var SessionResource2 = class extends StripeResource {
  static {
    __name(this, "SessionResource");
  }
  /**
   * Returns a list of Checkout Sessions.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/checkout/sessions", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                currency_conversion: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: { fx_rate: { kind: "decimal_string" } }
                  }
                },
                line_items: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          price: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                currency_options: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      tiers: {
                                        kind: "array",
                                        element: {
                                          kind: "object",
                                          fields: {
                                            flat_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            },
                                            unit_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a Checkout Session object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/checkout/sessions", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          currency_conversion: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: { fx_rate: { kind: "decimal_string" } }
            }
          },
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves a Checkout Session object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/checkout/sessions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          currency_conversion: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: { fx_rate: { kind: "decimal_string" } }
            }
          },
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates a Checkout Session object.
   *
   * Related guide: [Dynamically update a Checkout Session](https://docs.stripe.com/payments/advanced/dynamic-updates)
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/checkout/sessions/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          currency_conversion: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: { fx_rate: { kind: "decimal_string" } }
            }
          },
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * A Checkout Session can be expired when it is in one of these statuses: open
   *
   * After it expires, a customer can't complete a Checkout Session and customers loading the Checkout Session see a message saying the Checkout Session is expired.
   */
  expire(id, params, options) {
    return this._makeRequest("POST", `/v1/checkout/sessions/${encodeURIComponent(id)}/expire`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          currency_conversion: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: { fx_rate: { kind: "decimal_string" } }
            }
          },
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving a Checkout Session, there is an includable line_items property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of line items.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/checkout/sessions/${encodeURIComponent(id)}/line_items`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      currency_options: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            tiers: {
                              kind: "array",
                              element: {
                                kind: "object",
                                fields: {
                                  flat_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/FinancialConnections/Sessions.js
var SessionResource3 = class extends StripeResource {
  static {
    __name(this, "SessionResource");
  }
  /**
   * Retrieves the details of a Financial Connections Session
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/financial_connections/sessions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * To launch the Financial Connections authorization flow, create a Session. The session's client_secret can be used to launch the flow using Stripe.js.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/financial_connections/sessions", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Settings.js
var SettingResource = class extends StripeResource {
  static {
    __name(this, "SettingResource");
  }
  /**
   * Retrieves Tax Settings for a merchant.
   */
  retrieve(params, options) {
    return this._makeRequest("GET", "/v1/tax/settings", params, options);
  }
  /**
   * Updates Tax Settings parameters used in tax calculations. All parameters are editable but none can be removed once set. Check the returned Tax Settings object and validate that its status is active.
   */
  update(params, options) {
    return this._makeRequest("POST", "/v1/tax/settings", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Climate/Suppliers.js
var SupplierResource = class extends StripeResource {
  static {
    __name(this, "SupplierResource");
  }
  /**
   * Lists all available Climate supplier objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/climate/suppliers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a Climate supplier object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/climate/suppliers/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/TestClocks.js
var TestClockResource = class extends StripeResource {
  static {
    __name(this, "TestClockResource");
  }
  /**
   * Deletes a test clock.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/test_helpers/test_clocks/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a test clock.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/test_helpers/test_clocks/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of your test clocks.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/test_helpers/test_clocks", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new test clock that can be attached to new customers and quotes.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/test_clocks", params, options);
  }
  /**
   * Starts advancing a test clock to a specified time in the future. Advancement is done when status changes to Ready.
   */
  advance(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/test_clocks/${encodeURIComponent(id)}/advance`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Tokens.js
var TokenResource = class extends StripeResource {
  static {
    __name(this, "TokenResource");
  }
  /**
   * Lists all Issuing Token objects for a given card.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/tokens", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves an Issuing Token object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/tokens/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Attempts to update the specified Issuing Token object to the status specified.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/tokens/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/TransactionEntries.js
var TransactionEntryResource = class extends StripeResource {
  static {
    __name(this, "TransactionEntryResource");
  }
  /**
   * Retrieves a list of TransactionEntry objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/transaction_entries", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flow_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      issuing_authorization: {
                        kind: "object",
                        fields: {
                          fleet: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                reported_breakdown: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      fuel: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            gross_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      },
                                      non_fuel: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            gross_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      },
                                      tax: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            local_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            },
                                            national_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          },
                          fuel: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                quantity_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_cost_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          transactions: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                purchase_details: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      fleet: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            reported_breakdown: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  fuel: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        gross_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  },
                                                  non_fuel: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        gross_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  },
                                                  tax: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        local_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        },
                                                        national_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      },
                                      fuel: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            quantity_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            },
                                            unit_cost_decimal: {
                                              kind: "decimal_string"
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves a TransactionEntry object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/transaction_entries/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          flow_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                issuing_authorization: {
                  kind: "object",
                  fields: {
                    fleet: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          reported_breakdown: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                fuel: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      gross_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                non_fuel: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      gross_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                tax: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      local_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      national_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    },
                    fuel: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          quantity_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_cost_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    transactions: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          purchase_details: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                fleet: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      reported_breakdown: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            fuel: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  gross_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            },
                                            non_fuel: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  gross_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            },
                                            tax: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  local_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  },
                                                  national_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                },
                                fuel: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      quantity_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_cost_decimal: {
                                        kind: "decimal_string"
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/TransactionEntries.js
var TransactionEntryResource2 = class extends StripeResource {
  static {
    __name(this, "TransactionEntryResource");
  }
  /**
   * Returns a list of TransactionEntries that match the provided filters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/transaction_entries", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a TransactionEntry by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/transaction_entries/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/FinancialConnections/Transactions.js
var TransactionResource = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Returns a list of Financial Connections Transaction objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/financial_connections/transactions", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a Financial Connections Transaction
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/financial_connections/transactions/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/Transactions.js
var TransactionResource2 = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Returns a list of Issuing Transaction objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/issuing/transactions", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                purchase_details: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      fleet: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            reported_breakdown: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  non_fuel: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        gross_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tax: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        local_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        national_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      },
                      fuel: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            quantity_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_cost_decimal: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves an Issuing Transaction object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/issuing/transactions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates the specified Issuing Transaction object by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/issuing/transactions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/Transactions.js
var TransactionResource3 = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Retrieves a Tax Transaction object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Creates a Tax Transaction from a calculation, if that calculation hasn't expired. Calculations expire after 90 days.
   */
  createFromCalculation(params, options) {
    return this._makeRequest("POST", "/v1/tax/transactions/create_from_calculation", params, options);
  }
  /**
   * Partially or fully reverses a previously created Transaction.
   */
  createReversal(params, options) {
    return this._makeRequest("POST", "/v1/tax/transactions/create_reversal", params, options);
  }
  /**
   * Retrieves the line items of a committed standalone transaction as a collection.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/tax/transactions/${encodeURIComponent(id)}/line_items`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Issuing/Transactions.js
var TransactionResource4 = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Refund a test-mode Transaction.
   */
  refund(id, params, options) {
    return this._makeRequest("POST", `/v1/test_helpers/issuing/transactions/${encodeURIComponent(id)}/refund`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Allows the user to capture an arbitrary amount, also known as a forced capture.
   */
  createForceCapture(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/issuing/transactions/create_force_capture", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "object",
            fields: {
              fleet: {
                kind: "object",
                fields: {
                  reported_breakdown: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      non_fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      tax: {
                        kind: "object",
                        fields: {
                          local_amount_decimal: { kind: "decimal_string" },
                          national_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              },
              fuel: {
                kind: "object",
                fields: {
                  quantity_decimal: { kind: "decimal_string" },
                  unit_cost_decimal: { kind: "decimal_string" }
                }
              },
              receipt: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: { quantity: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Allows the user to refund an arbitrary amount, also known as a unlinked refund.
   */
  createUnlinkedRefund(params, options) {
    return this._makeRequest("POST", "/v1/test_helpers/issuing/transactions/create_unlinked_refund", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "object",
            fields: {
              fleet: {
                kind: "object",
                fields: {
                  reported_breakdown: {
                    kind: "object",
                    fields: {
                      fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      non_fuel: {
                        kind: "object",
                        fields: {
                          gross_amount_decimal: { kind: "decimal_string" }
                        }
                      },
                      tax: {
                        kind: "object",
                        fields: {
                          local_amount_decimal: { kind: "decimal_string" },
                          national_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              },
              fuel: {
                kind: "object",
                fields: {
                  quantity_decimal: { kind: "decimal_string" },
                  unit_cost_decimal: { kind: "decimal_string" }
                }
              },
              receipt: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: { quantity: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          purchase_details: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                fleet: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      reported_breakdown: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            non_fuel: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  gross_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            tax: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  local_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  national_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                fuel: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      quantity_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_cost_decimal: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/Transactions.js
var TransactionResource5 = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Retrieves a list of Transaction objects.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/treasury/transactions", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                entries: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flow_details: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  issuing_authorization: {
                                    kind: "object",
                                    fields: {
                                      fleet: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            reported_breakdown: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  fuel: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        gross_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  },
                                                  non_fuel: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        gross_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  },
                                                  tax: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        local_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        },
                                                        national_amount_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        }
                                                      }
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      },
                                      fuel: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            quantity_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            },
                                            unit_cost_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      },
                                      transactions: {
                                        kind: "array",
                                        element: {
                                          kind: "object",
                                          fields: {
                                            purchase_details: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  fleet: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        reported_breakdown: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "object",
                                                            fields: {
                                                              fuel: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "object",
                                                                  fields: {
                                                                    gross_amount_decimal: {
                                                                      kind: "nullable",
                                                                      inner: {
                                                                        kind: "decimal_string"
                                                                      }
                                                                    }
                                                                  }
                                                                }
                                                              },
                                                              non_fuel: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "object",
                                                                  fields: {
                                                                    gross_amount_decimal: {
                                                                      kind: "nullable",
                                                                      inner: {
                                                                        kind: "decimal_string"
                                                                      }
                                                                    }
                                                                  }
                                                                }
                                                              },
                                                              tax: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "object",
                                                                  fields: {
                                                                    local_amount_decimal: {
                                                                      kind: "nullable",
                                                                      inner: {
                                                                        kind: "decimal_string"
                                                                      }
                                                                    },
                                                                    national_amount_decimal: {
                                                                      kind: "nullable",
                                                                      inner: {
                                                                        kind: "decimal_string"
                                                                      }
                                                                    }
                                                                  }
                                                                }
                                                              }
                                                            }
                                                          }
                                                        }
                                                      }
                                                    }
                                                  },
                                                  fuel: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        quantity_decimal: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "decimal_string"
                                                          }
                                                        },
                                                        unit_cost_decimal: {
                                                          kind: "decimal_string"
                                                        }
                                                      }
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the details of an existing Transaction.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/treasury/transactions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          entries: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                data: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flow_details: {
                        kind: "nullable",
                        inner: {
                          kind: "object",
                          fields: {
                            issuing_authorization: {
                              kind: "object",
                              fields: {
                                fleet: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      reported_breakdown: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            fuel: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  gross_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            },
                                            non_fuel: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  gross_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            },
                                            tax: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  local_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  },
                                                  national_amount_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                },
                                fuel: {
                                  kind: "nullable",
                                  inner: {
                                    kind: "object",
                                    fields: {
                                      quantity_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_cost_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                transactions: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      purchase_details: {
                                        kind: "nullable",
                                        inner: {
                                          kind: "object",
                                          fields: {
                                            fleet: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  reported_breakdown: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "object",
                                                      fields: {
                                                        fuel: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "object",
                                                            fields: {
                                                              gross_amount_decimal: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "decimal_string"
                                                                }
                                                              }
                                                            }
                                                          }
                                                        },
                                                        non_fuel: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "object",
                                                            fields: {
                                                              gross_amount_decimal: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "decimal_string"
                                                                }
                                                              }
                                                            }
                                                          }
                                                        },
                                                        tax: {
                                                          kind: "nullable",
                                                          inner: {
                                                            kind: "object",
                                                            fields: {
                                                              local_amount_decimal: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "decimal_string"
                                                                }
                                                              },
                                                              national_amount_decimal: {
                                                                kind: "nullable",
                                                                inner: {
                                                                  kind: "decimal_string"
                                                                }
                                                              }
                                                            }
                                                          }
                                                        }
                                                      }
                                                    }
                                                  }
                                                }
                                              }
                                            },
                                            fuel: {
                                              kind: "nullable",
                                              inner: {
                                                kind: "object",
                                                fields: {
                                                  quantity_decimal: {
                                                    kind: "nullable",
                                                    inner: {
                                                      kind: "decimal_string"
                                                    }
                                                  },
                                                  unit_cost_decimal: {
                                                    kind: "decimal_string"
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/Transactions.js
var TransactionResource6 = class extends StripeResource {
  static {
    __name(this, "TransactionResource");
  }
  /**
   * Returns a list of Transactions that match the provided filters.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/money_management/transactions", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of a Transaction by ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/money_management/transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing Transaction. You can update its description and metadata.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Creates a fresh hosted URL for a Transaction's regulatory receipt.
   */
  refreshRegulatoryReceipt(id, params, options) {
    return this._makeRequest("POST", `/v2/money_management/transactions/${encodeURIComponent(id)}/refresh_regulatory_receipt`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ProductCatalog/TrialOffers.js
var TrialOfferResource = class extends StripeResource {
  static {
    __name(this, "TrialOfferResource");
  }
  /**
   * Returns a list of trial offers.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/product_catalog/trial_offers", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a trial offer.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/product_catalog/trial_offers", params, options);
  }
  /**
   * Retrieves the trial offer with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/product_catalog/trial_offers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified trial offer by setting the values of the parameters passed. Any parameters not provided are left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/product_catalog/trial_offers/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Vault/UsBankAccounts.js
var UsBankAccountResource = class extends StripeResource {
  static {
    __name(this, "UsBankAccountResource");
  }
  /**
   * List USBankAccount objects. Optionally filter by verification status.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v2/core/vault/us_bank_accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create a USBankAccount object.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.InvalidPaymentMethodError
   * @throws Stripe.QuotaExceededError
   * @throws Stripe.CannotProceedError
   */
  create(params, options) {
    return this._makeRequest("POST", "/v2/core/vault/us_bank_accounts", params, options);
  }
  /**
   * Retrieve a USBankAccount object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update a USBankAccount object. This is limited to supplying a previously empty routing_number field.
   * @throws Stripe.BlockedByStripeError
   * @throws Stripe.InvalidPaymentMethodError
   * @throws Stripe.QuotaExceededError
   * @throws Stripe.CannotProceedError
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Archive a USBankAccount object. USBankAccount objects will not be automatically archived by Stripe.
   * Archived USBankAccount objects cannot be used as outbound destinations
   * and will not appear in the outbound destination list.
   * @throws Stripe.CannotProceedError
   * @throws Stripe.ControlledByAlternateResourceError
   */
  archive(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}/archive`, params, options);
  }
  /**
   * Confirm microdeposits amounts or descriptor code that you have received from the Send Microdeposits request. Once you correctly confirm this, this US Bank Account will be verified and eligible to transfer funds with.
   * @throws Stripe.VerificationAttemptFailedError
   * @throws Stripe.ControlledByAlternateResourceError
   * @throws Stripe.VerificationNotInitiatedError
   * @throws Stripe.VerificationExpiredError
   */
  confirmMicrodeposits(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}/confirm_microdeposits`, params, options);
  }
  /**
   * Send microdeposits in order to verify your US Bank Account so it is eligible to transfer funds. This will start the verification process and you must Confirm Microdeposits to successfully verify your US Bank Account.
   * @throws Stripe.ControlledByAlternateResourceError
   * @throws Stripe.CannotProceedError
   */
  sendMicrodeposits(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}/send_microdeposits`, params, options);
  }
  /**
   * Unarchive a USBankAccount object.
   * @throws Stripe.ControlledByAlternateResourceError
   */
  unarchive(id, params, options) {
    return this._makeRequest("POST", `/v2/core/vault/us_bank_accounts/${encodeURIComponent(id)}/unarchive`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Radar/ValueListItems.js
var ValueListItemResource = class extends StripeResource {
  static {
    __name(this, "ValueListItemResource");
  }
  /**
   * Deletes a ValueListItem object, removing it from its parent value list.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/radar/value_list_items/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a ValueListItem object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/radar/value_list_items/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of ValueListItem objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/radar/value_list_items", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new ValueListItem object, which is added to the specified parent value list.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/radar/value_list_items", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Radar/ValueLists.js
var ValueListResource = class extends StripeResource {
  static {
    __name(this, "ValueListResource");
  }
  /**
   * Deletes a ValueList object, also deleting any items contained within the value list. To be deleted, a value list must not be referenced in any rules.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/radar/value_lists/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a ValueList object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/radar/value_lists/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a ValueList object by setting the values of the parameters passed. Any parameters not provided will be left unchanged. Note that item_type is immutable.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/radar/value_lists/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of ValueList objects. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/radar/value_lists", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new ValueList object, which can then be referenced in rules.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/radar/value_lists", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Identity/VerificationReports.js
var VerificationReportResource = class extends StripeResource {
  static {
    __name(this, "VerificationReportResource");
  }
  /**
   * List all verification reports.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/identity/verification_reports", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves an existing VerificationReport
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/identity/verification_reports/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Identity/VerificationSessions.js
var VerificationSessionResource = class extends StripeResource {
  static {
    __name(this, "VerificationSessionResource");
  }
  /**
   * Returns a list of VerificationSessions
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/identity/verification_sessions", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a VerificationSession object.
   *
   * After the VerificationSession is created, display a verification modal using the session client_secret or send your users to the session's url.
   *
   * If your API key is in test mode, verification checks won't actually process, though everything else will occur as if in live mode.
   *
   * Related guide: [Verify your users' identity documents](https://docs.stripe.com/docs/identity/verify-identity-documents)
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/identity/verification_sessions", params, options);
  }
  /**
   * Retrieves the details of a VerificationSession that was previously created.
   *
   * When the session status is requires_input, you can use this method to retrieve a valid
   * client_secret or url to allow re-submission.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/identity/verification_sessions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a VerificationSession object.
   *
   * When the session status is requires_input, you can use this method to update the
   * verification check and options.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/identity/verification_sessions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * A VerificationSession object can be canceled when it is in requires_input [status](https://docs.stripe.com/docs/identity/how-sessions-work).
   *
   * Once canceled, future submission attempts are disabled. This cannot be undone. [Learn more](https://docs.stripe.com/docs/identity/verification-sessions#cancel).
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/identity/verification_sessions/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Redact a VerificationSession to remove all collected information from Stripe. This will redact
   * the VerificationSession and all objects related to it, including VerificationReports, Events,
   * request logs, etc.
   *
   * A VerificationSession object can be redacted when it is in requires_input or verified
   * [status](https://docs.stripe.com/docs/identity/how-sessions-work). Redacting a VerificationSession in requires_action
   * state will automatically cancel it.
   *
   * The redaction process may take up to four days. When the redaction process is in progress, the
   * VerificationSession's redaction.status field will be set to processing; when the process is
   * finished, it will change to redacted and an identity.verification_session.redacted event
   * will be emitted.
   *
   * Redaction is irreversible. Redacted objects are still accessible in the Stripe API, but all the
   * fields that contain personal data will be replaced by the string [redacted] or a similar
   * placeholder. The metadata field will also be erased. Redacted objects cannot be updated or
   * used for any purpose.
   *
   * [Learn more](https://docs.stripe.com/docs/identity/verification-sessions#redact).
   */
  redact(id, params, options) {
    return this._makeRequest("POST", `/v1/identity/verification_sessions/${encodeURIComponent(id)}/redact`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Accounts.js
var AccountResource3 = class extends StripeResource {
  static {
    __name(this, "AccountResource");
  }
  /**
   * With [Connect](https://docs.stripe.com/connect), you can delete accounts you manage.
   *
   * Test-mode accounts can be deleted at any time.
   *
   * Live-mode accounts that have access to the standard dashboard and Stripe is responsible for negative account balances cannot be deleted, which includes Standard accounts. All other Live-mode accounts, can be deleted when all [balances](https://docs.stripe.com/api/balance/balance_object) are zero.
   *
   * If you want to delete your own account, use the [account information tab in your account settings](https://dashboard.stripe.com/settings/account) instead.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the details of an account. Pass `null` as the account id to retrieve details about your own account.
   */
  retrieve(id, params, options) {
    if (typeof id === "string") {
      return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(id)}`, params, options);
    } else {
      return this._makeRequest("GET", "/v1/account", params, options);
    }
  }
  /**
   * Updates a [connected account](https://docs.stripe.com/connect/accounts) by setting the values of the parameters passed. Any parameters not provided are
   * left unchanged.
   *
   * For accounts where [controller.requirement_collection](https://docs.stripe.com/api/accounts/object#account_object-controller-requirement_collection)
   * is application, which includes Custom accounts, you can update any information on the account.
   *
   * For accounts where [controller.requirement_collection](https://docs.stripe.com/api/accounts/object#account_object-controller-requirement_collection)
   * is stripe, which includes Standard and Express accounts, you can update all information until you create
   * an [Account Link or <a href="/api/account_sessions">Account Session](https://docs.stripe.com/api/account_links) to start Connect onboarding,
   * after which some properties can no longer be updated.
   *
   * To update your own account, use the [Dashboard](https://dashboard.stripe.com/settings/account). Refer to our
   * [Connect](https://docs.stripe.com/docs/connect/updating-accounts) documentation to learn more about updating accounts.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the details of an account.
   */
  retrieveCurrent(params, options) {
    return this._makeRequest("GET", "/v1/account", params, options);
  }
  /**
   * Returns a list of accounts connected to your platform via [Connect](https://docs.stripe.com/docs/connect). If you're not a platform, the list is empty.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/accounts", params, options, {
      methodType: "list"
    });
  }
  /**
   * With [Connect](https://docs.stripe.com/docs/connect), you can create Stripe accounts for your users.
   * To do this, you'll first need to [register your platform](https://dashboard.stripe.com/account/applications/settings).
   *
   * If you've already collected information for your connected accounts, you [can prefill that information](https://docs.stripe.com/connect/marketplace/tasks/create#prefill-account-information) when
   * creating the account. Connect Onboarding won't ask for the prefilled information during account onboarding.
   * You can prefill any information on the account.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/accounts", params, options);
  }
  /**
   * With [Connect](https://docs.stripe.com/connect), you can reject accounts that you have flagged as suspicious.
   *
   * Only accounts where your platform is liable for negative account balances, which includes Custom and Express accounts, can be rejected.
   */
  reject(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}/reject`, params, options);
  }
  /**
   * With Connect, you can unreject accounts that you have previously rejected.
   *
   * Only accounts that were rejected by your platform can be unrejected. This API cannot be used to unreject accounts that were rejected by Stripe.
   *
   * Unreject will only enable charges and/or payouts if there are no other restrictions other than those placed by a previous rejection. If you have separately paused charges and/or payouts outside of rejection, those pauses will remain in place after unrejection.
   */
  unreject(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}/unreject`, params, options);
  }
  /**
   * Returns a list of capabilities associated with the account. The capabilities are returned sorted by creation date, with the most recent capability appearing first.
   */
  listCapabilities(id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(id)}/capabilities`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves information about the specified Account Capability.
   */
  retrieveCapability(accountId, id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(accountId)}/capabilities/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing Account Capability. Request or remove a capability by updating its requested parameter.
   */
  updateCapability(accountId, id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(accountId)}/capabilities/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Delete a specified external account for a given account.
   */
  deleteExternalAccount(accountId, id, params, options) {
    return this._makeRequest("DELETE", `/v1/accounts/${encodeURIComponent(accountId)}/external_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieve a specified external account for a given account.
   */
  retrieveExternalAccount(accountId, id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(accountId)}/external_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the metadata, account holder name, account holder type of a bank account belonging to
   * a connected account and optionally sets it as the default for its currency. Other bank account
   * details are not editable by design.
   *
   * You can only update bank accounts when [account.controller.requirement_collection is application, which includes <a href="/connect/custom-accounts">Custom accounts](https://docs.stripe.com/api/accounts/object#account_object-controller-requirement_collection).
   *
   * You can re-enable a disabled bank account by performing an update call without providing any
   * arguments or changes.
   */
  updateExternalAccount(accountId, id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(accountId)}/external_accounts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * List external accounts for an account.
   */
  listExternalAccounts(id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(id)}/external_accounts`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Create an external account for a given account.
   */
  createExternalAccount(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}/external_accounts`, params, options);
  }
  /**
   * Creates a login link for a connected account to access the Express Dashboard.
   *
   * You can only create login links for accounts that use the [Express Dashboard](https://docs.stripe.com/connect/express-dashboard) and are connected to your platform.
   */
  createLoginLink(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}/login_links`, params, options);
  }
  /**
   * Deletes an existing person's relationship to the account's legal entity. Any person with a relationship for an account can be deleted through the API, except if the person is the representative. If your integration is using the executive parameter, you cannot delete the only verified executive on file.
   */
  deletePerson(accountId, id, params, options) {
    return this._makeRequest("DELETE", `/v1/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves an existing person.
   */
  retrievePerson(accountId, id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing person.
   */
  updatePerson(accountId, id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(accountId)}/persons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of people associated with the account's legal entity. The people are returned sorted by creation date, with the most recent people appearing first.
   */
  listPersons(id, params, options) {
    return this._makeRequest("GET", `/v1/accounts/${encodeURIComponent(id)}/persons`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new person.
   */
  createPerson(id, params, options) {
    return this._makeRequest("POST", `/v1/accounts/${encodeURIComponent(id)}/persons`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/AccountLinks.js
var AccountLinkResource2 = class extends StripeResource {
  static {
    __name(this, "AccountLinkResource");
  }
  /**
   * Creates an AccountLink object that includes a single-use Stripe URL that the platform can redirect their user to in order to take them through the Connect Onboarding flow.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/account_links", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/AccountSessions.js
var AccountSessionResource = class extends StripeResource {
  static {
    __name(this, "AccountSessionResource");
  }
  /**
   * Creates an AccountSession object that includes a single-use token that the platform can use on their front-end to grant client-side API access.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/account_sessions", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ApplePayDomains.js
var ApplePayDomainResource = class extends StripeResource {
  static {
    __name(this, "ApplePayDomainResource");
  }
  /**
   * Delete an apple pay domain.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/apple_pay/domains/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieve an apple pay domain.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/apple_pay/domains/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * List apple pay domains.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/apple_pay/domains", params, options, {
      methodType: "list"
    });
  }
  /**
   * Create an apple pay domain.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/apple_pay/domains", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ApplicationFees.js
var ApplicationFeeResource = class extends StripeResource {
  static {
    __name(this, "ApplicationFeeResource");
  }
  /**
   * Returns a list of application fees you've previously collected. The application fees are returned in sorted order, with the most recent fees appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/application_fees", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an application fee that your account has collected. The same information is returned when refunding the application fee.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/application_fees/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * By default, you can see the 10 most recent refunds stored directly on the application fee object, but you can also retrieve details about a specific refund stored on the application fee.
   */
  retrieveRefund(feeId, id, params, options) {
    return this._makeRequest("GET", `/v1/application_fees/${encodeURIComponent(feeId)}/refunds/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified application fee refund by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   *
   * This request only accepts metadata as an argument.
   */
  updateRefund(feeId, id, params, options) {
    return this._makeRequest("POST", `/v1/application_fees/${encodeURIComponent(feeId)}/refunds/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * You can see a list of the refunds belonging to a specific application fee. Note that the 10 most recent refunds are always available by default on the application fee object. If you need more than those 10, you can use this API method and the limit and starting_after parameters to page through additional refunds.
   */
  listRefunds(id, params, options) {
    return this._makeRequest("GET", `/v1/application_fees/${encodeURIComponent(id)}/refunds`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Refunds an application fee that has previously been collected but not yet refunded.
   * Funds will be refunded to the Stripe account from which the fee was originally collected.
   *
   * You can optionally refund only part of an application fee.
   * You can do so multiple times, until the entire fee has been refunded.
   *
   * Once entirely refunded, an application fee can't be refunded again.
   * This method will raise an error when called on an already-refunded application fee,
   * or when trying to refund more money than is left on an application fee.
   */
  createRefund(id, params, options) {
    return this._makeRequest("POST", `/v1/application_fees/${encodeURIComponent(id)}/refunds`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Balance.js
var BalanceResource = class extends StripeResource {
  static {
    __name(this, "BalanceResource");
  }
  /**
   * Retrieves the current account balance, based on the authentication that was used to make the request.
   *  For a sample request, see [Accounting for negative balances](https://docs.stripe.com/docs/connect/account-balances#accounting-for-negative-balances).
   */
  retrieve(params, options) {
    return this._makeRequest("GET", "/v1/balance", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/BalanceSettings.js
var BalanceSettingResource = class extends StripeResource {
  static {
    __name(this, "BalanceSettingResource");
  }
  /**
   * Retrieves balance settings for a given connected account.
   *  Related guide: [Making API calls for connected accounts](https://docs.stripe.com/connect/authentication)
   */
  retrieve(params, options) {
    return this._makeRequest("GET", "/v1/balance_settings", params, options);
  }
  /**
   * Updates balance settings for a given connected account.
   *  Related guide: [Making API calls for connected accounts](https://docs.stripe.com/connect/authentication)
   */
  update(params, options) {
    return this._makeRequest("POST", "/v1/balance_settings", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/BalanceTransactions.js
var BalanceTransactionResource = class extends StripeResource {
  static {
    __name(this, "BalanceTransactionResource");
  }
  /**
   * Returns a list of transactions that have contributed to the Stripe account balance (for example, charges, transfers, and so on). The transactions return in sorted order, with the most recent transactions appearing first.
   *
   * The previous name of this endpoint was “Balance history,” and it used the path /v1/balance/history.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/balance_transactions", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the balance transaction with the given ID.
   *
   * Note that this endpoint previously used the path /v1/balance/history/:id.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/balance_transactions/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Charges.js
var ChargeResource = class extends StripeResource {
  static {
    __name(this, "ChargeResource");
  }
  /**
   * Returns a list of charges you've previously created. The charges are returned in sorted order, with the most recent charges appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/charges", params, options, {
      methodType: "list"
    });
  }
  /**
   * This method is deprecated and will be removed soon. If your integration uses it, you need to update it to use a different payment flow, such as [the Payment Intents API](https://docs.stripe.com/docs/payments/payment-intents).
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/charges", params, options);
  }
  /**
   * Retrieves the details of a charge that has previously been created. Supply the unique charge ID that was returned from your previous request, and Stripe will return the corresponding charge information. The same information is returned when creating or refunding the charge.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/charges/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified charge by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/charges/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Search for charges you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/charges/search", params, options, {
      methodType: "search"
    });
  }
  /**
   * This method is deprecated and will be removed soon. If your integration uses it, you need to update it to use a different payment flow, such as [the Payment Intents API](https://docs.stripe.com/docs/payments/payment-intents).
   */
  capture(id, params, options) {
    return this._makeRequest("POST", `/v1/charges/${encodeURIComponent(id)}/capture`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ConfirmationTokens.js
var ConfirmationTokenResource2 = class extends StripeResource {
  static {
    __name(this, "ConfirmationTokenResource");
  }
  /**
   * Retrieves an existing ConfirmationToken object
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/confirmation_tokens/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/CountrySpecs.js
var CountrySpecResource = class extends StripeResource {
  static {
    __name(this, "CountrySpecResource");
  }
  /**
   * Lists all Country Spec objects available in the API.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/country_specs", params, options, {
      methodType: "list"
    });
  }
  /**
   * Returns a Country Spec for a given Country code.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/country_specs/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Coupons.js
var CouponResource = class extends StripeResource {
  static {
    __name(this, "CouponResource");
  }
  /**
   * You can delete coupons via the [coupon management](https://dashboard.stripe.com/coupons) page of the Stripe dashboard. However, deleting a coupon does not affect any customers who have already applied the coupon; it means that new customers can't redeem the coupon. You can also delete coupons via the API.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/coupons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the coupon with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/coupons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the metadata of a coupon. Other coupon details (currency, duration, amount_off) are, by design, not editable.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/coupons/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of your coupons.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/coupons", params, options, {
      methodType: "list"
    });
  }
  /**
   * You can create coupons easily via the [coupon management](https://dashboard.stripe.com/coupons) page of the Stripe dashboard. Coupon creation is also accessible via the API if you need to create coupons on the fly.
   *
   * A coupon has either a percent_off or an amount_off and currency. If you set an amount_off, that amount will be subtracted from any invoice's subtotal. For example, an invoice with a subtotal of 100 will have a final total of 0 if a coupon with an amount_off of 200 is applied to it and an invoice with a subtotal of 300 will have a final total of 100 if a coupon with an amount_off of 200 is applied to it.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/coupons", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/CreditNotes.js
var CreditNoteResource = class extends StripeResource {
  static {
    __name(this, "CreditNoteResource");
  }
  /**
   * Returns a list of credit notes.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/credit_notes", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                lines: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Issue a credit note to adjust the amount of a finalized invoice. A credit note will first reduce the invoice's amount_remaining (and amount_due), but not below zero.
   * This amount is indicated by the credit note's pre_payment_amount. The excess amount is indicated by post_payment_amount, and it can result in any combination of the following:
   *
   *
   * Refunds: create a new refund (using refund_amount) or link existing refunds (using refunds).
   * Customer balance credit: credit the customer's balance (using credit_amount) which will be automatically applied to their next invoice when it's finalized.
   * Outside of Stripe credit: record the amount that is or will be credited outside of Stripe (using out_of_band_amount).
   *
   *
   * The sum of refunds, customer balance credits, and outside of Stripe credits must equal the post_payment_amount.
   *
   * You may issue multiple credit notes for an invoice. Each credit note may increment the invoice's pre_payment_credit_notes_amount,
   * post_payment_credit_notes_amount, or both, depending on the invoice's amount_remaining at the time of credit note creation.
   *
   * For invoices that also have refunds created through the [Refund API](https://docs.stripe.com/docs/api/refunds), the credit note API subtracts those refund amounts from the maximum creditable amount. This prevents the combined credit notes and refunds from exceeding the invoice amount. If you use both, ensure the combined total does not exceed the invoice's paid amount.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/credit_notes", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "array",
            element: {
              kind: "object",
              fields: { unit_amount_decimal: { kind: "decimal_string" } }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the credit note object with the given identifier.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/credit_notes/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates an existing credit note.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/credit_notes/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Get a preview of a credit note without creating it.
   */
  preview(params, options) {
    return this._makeRequest("GET", "/v1/credit_notes/preview", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "array",
            element: {
              kind: "object",
              fields: { unit_amount_decimal: { kind: "decimal_string" } }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Marks a credit note as void. Learn more about [voiding credit notes](https://docs.stripe.com/docs/billing/invoices/credit-notes#voiding).
   */
  voidCreditNote(id, params, options) {
    return this._makeRequest("POST", `/v1/credit_notes/${encodeURIComponent(id)}/void`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving a credit note preview, you'll get a lines property containing the first handful of those items. This URL you can retrieve the full (paginated) list of line items.
   */
  listPreviewLineItems(params, options) {
    return this._makeRequest("GET", "/v1/credit_notes/preview/lines", params, options, {
      methodType: "list",
      requestSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "array",
            element: {
              kind: "object",
              fields: { unit_amount_decimal: { kind: "decimal_string" } }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving a credit note, you'll get a lines property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of line items.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/credit_notes/${encodeURIComponent(id)}/lines`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Customers.js
var CustomerResource2 = class extends StripeResource {
  static {
    __name(this, "CustomerResource");
  }
  /**
   * Permanently deletes a customer. It cannot be undone. Also immediately cancels any active subscriptions on the customer.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/customers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a Customer object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified customer by setting the values of the parameters passed. Any parameters not provided are left unchanged. For example, if you pass the source parameter, that becomes the customer's active source (such as a card) to be used for all charges in the future. When you update a customer to a new valid card source by passing the source parameter: for each of the customer's current subscriptions, if the subscription bills automatically and is in the past_due state, then the latest open invoice for the subscription with automatic collection enabled is retried. This retry doesn't count as an automatic retry, and doesn't affect the next regularly scheduled payment for the invoice. Changing the default_source for a customer doesn't trigger this behavior.
   *
   * This request accepts mostly the same arguments as the customer creation call.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          subscriptions: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    items: {
                      kind: "object",
                      fields: {
                        data: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              plan: {
                                kind: "object",
                                fields: {
                                  amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              },
                              price: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Removes the currently applied discount on a customer.
   */
  deleteDiscount(id, params, options) {
    return this._makeRequest("DELETE", `/v1/customers/${encodeURIComponent(id)}/discount`, params, options);
  }
  /**
   * Returns a list of your customers. The customers are returned sorted by creation date, with the most recent customers appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/customers", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                subscriptions: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          items: {
                            kind: "object",
                            fields: {
                              data: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    plan: {
                                      kind: "object",
                                      fields: {
                                        amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    },
                                    price: {
                                      kind: "object",
                                      fields: {
                                        currency_options: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              tiers: {
                                                kind: "array",
                                                element: {
                                                  kind: "object",
                                                  fields: {
                                                    flat_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    },
                                                    unit_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    }
                                                  }
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a new customer object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/customers", params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          subscriptions: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    items: {
                      kind: "object",
                      fields: {
                        data: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              plan: {
                                kind: "object",
                                fields: {
                                  amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              },
                              price: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Search for customers you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/customers/search", params, options, {
      methodType: "search",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                subscriptions: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          items: {
                            kind: "object",
                            fields: {
                              data: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    plan: {
                                      kind: "object",
                                      fields: {
                                        amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    },
                                    price: {
                                      kind: "object",
                                      fields: {
                                        currency_options: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              tiers: {
                                                kind: "array",
                                                element: {
                                                  kind: "object",
                                                  fields: {
                                                    flat_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    },
                                                    unit_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    }
                                                  }
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Returns a list of transactions that updated the customer's [balances](https://docs.stripe.com/docs/billing/customer/balance).
   */
  listBalanceTransactions(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/balance_transactions`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates an immutable transaction that updates the customer's credit [balance](https://docs.stripe.com/docs/billing/customer/balance).
   */
  createBalanceTransaction(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}/balance_transactions`, params, options);
  }
  /**
   * Retrieves a specific customer balance transaction that updated the customer's [balances](https://docs.stripe.com/docs/billing/customer/balance).
   */
  retrieveBalanceTransaction(customerId, id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(customerId)}/balance_transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Most credit balance transaction fields are immutable, but you may update its description and metadata.
   */
  updateBalanceTransaction(customerId, id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(customerId)}/balance_transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a customer's cash balance.
   */
  retrieveCashBalance(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/cash_balance`, params, options);
  }
  /**
   * Changes the settings on a customer's cash balance.
   */
  updateCashBalance(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}/cash_balance`, params, options);
  }
  /**
   * Returns a list of transactions that modified the customer's [cash balance](https://docs.stripe.com/docs/payments/customer-balance).
   */
  listCashBalanceTransactions(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/cash_balance_transactions`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a specific cash balance transaction, which updated the customer's [cash balance](https://docs.stripe.com/docs/payments/customer-balance).
   */
  retrieveCashBalanceTransaction(customerId, id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(customerId)}/cash_balance_transactions/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieve funding instructions for a customer cash balance. If funding instructions do not yet exist for the customer, new
   * funding instructions will be created. If funding instructions have already been created for a given customer, the same
   * funding instructions will be retrieved. In other words, we will return the same funding instructions each time.
   */
  createFundingInstructions(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}/funding_instructions`, params, options);
  }
  /**
   * Returns a list of PaymentMethods for a given Customer
   */
  listPaymentMethods(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/payment_methods`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a PaymentMethod object for a given Customer.
   */
  retrievePaymentMethod(customerId, id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(customerId)}/payment_methods/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * List sources for a specified customer.
   */
  listSources(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/sources`, params, options, {
      methodType: "list"
    });
  }
  /**
   * When you create a new credit card, you must specify a customer or recipient on which to create it.
   *
   * If the card's owner has no default card, then the new card will become the default.
   * However, if the owner already has a default, then it will not change.
   * To change the default, you should [update the customer](https://docs.stripe.com/api/customers/update) to have a new default_source.
   */
  createSource(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}/sources`, params, options);
  }
  /**
   * Retrieve a specified source for a given customer.
   */
  retrieveSource(customerId, id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(customerId)}/sources/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update a specified source for a given customer.
   */
  updateSource(customerId, id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(customerId)}/sources/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Delete a specified source for a given customer.
   */
  deleteSource(customerId, id, params, options) {
    return this._makeRequest("DELETE", `/v1/customers/${encodeURIComponent(customerId)}/sources/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Verify a specified bank account for a given customer.
   */
  verifySource(customerId, id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(customerId)}/sources/${encodeURIComponent(id)}/verify`, params, options);
  }
  /**
   * Deletes an existing tax_id object.
   */
  deleteTaxId(customerId, id, params, options) {
    return this._makeRequest("DELETE", `/v1/customers/${encodeURIComponent(customerId)}/tax_ids/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the tax_id object with the given identifier.
   */
  retrieveTaxId(customerId, id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(customerId)}/tax_ids/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of tax IDs for a customer.
   */
  listTaxIds(id, params, options) {
    return this._makeRequest("GET", `/v1/customers/${encodeURIComponent(id)}/tax_ids`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new tax_id object for a customer.
   */
  createTaxId(id, params, options) {
    return this._makeRequest("POST", `/v1/customers/${encodeURIComponent(id)}/tax_ids`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/CustomerSessions.js
var CustomerSessionResource = class extends StripeResource {
  static {
    __name(this, "CustomerSessionResource");
  }
  /**
   * Creates a Customer Session object that includes a single-use client secret that you can use on your front-end to grant client-side API access for certain customer resources.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/customer_sessions", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Disputes.js
var DisputeResource2 = class extends StripeResource {
  static {
    __name(this, "DisputeResource");
  }
  /**
   * Returns a list of your disputes.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/disputes", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the dispute with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/disputes/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * When you get a dispute, contacting your customer is always the best first step. If that doesn't work, you can submit evidence to help us resolve the dispute in your favor. You can do this in your [dashboard](https://dashboard.stripe.com/disputes), but if you prefer, you can use the API to submit evidence programmatically.
   *
   * Depending on your dispute type, different evidence fields will give you a better chance of winning your dispute. To figure out which evidence fields to provide, see our [guide to dispute types](https://docs.stripe.com/docs/disputes/categories).
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/disputes/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Closing the dispute for a charge indicates that you do not have any evidence to submit and are essentially dismissing the dispute (accepting it), acknowledging it as lost.
   *
   * The status of the dispute will change from needs_response to lost. Closing a dispute is irreversible.
   */
  close(id, params, options) {
    return this._makeRequest("POST", `/v1/disputes/${encodeURIComponent(id)}/close`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/EphemeralKeys.js
var EphemeralKeyResource = class extends StripeResource {
  static {
    __name(this, "EphemeralKeyResource");
  }
  /**
   * Invalidates a short-lived API key for a given resource.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/ephemeral_keys/${encodeURIComponent(id)}`, params, options);
  }
  create(params, options) {
    return this._makeRequest("POST", "/v1/ephemeral_keys", params, options, {
      validator: /* @__PURE__ */ __name((data, options2) => {
        if (!options2.headers || !options2.headers["Stripe-Version"]) {
          throw new Error("Passing apiVersion in a separate options hash is required to create an ephemeral key. See https://stripe.com/docs/api/versioning?lang=node");
        }
      }, "validator")
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Events.js
var EventResource2 = class extends StripeResource {
  static {
    __name(this, "EventResource");
  }
  /**
   * List events, going back up to 30 days. Each event data is rendered according to Stripe API version at its creation time, specified in [event object](https://docs.stripe.com/api/events/object) api_version attribute (not according to your current Stripe API version or Stripe-Version header).
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/events", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an event if it was created in the last 30 days. Supply the unique identifier of the event, which you might have received in a webhook.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/events/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ExchangeRates.js
var ExchangeRateResource = class extends StripeResource {
  static {
    __name(this, "ExchangeRateResource");
  }
  /**
   * [Deprecated] The ExchangeRate APIs are deprecated. Please use the [FX Quotes API](https://docs.stripe.com/payments/currencies/localize-prices/fx-quotes-api) instead.
   *
   * Returns a list of objects that contain the rates at which foreign currencies are converted to one another. Only shows the currencies for which Stripe supports.
   * @deprecated
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/exchange_rates", params, options, {
      methodType: "list"
    });
  }
  /**
   * [Deprecated] The ExchangeRate APIs are deprecated. Please use the [FX Quotes API](https://docs.stripe.com/payments/currencies/localize-prices/fx-quotes-api) instead.
   *
   * Retrieves the exchange rates from the given currency to every supported currency.
   * @deprecated
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/exchange_rates/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/multipart.js
var multipartDataGenerator = /* @__PURE__ */ __name((data, headers2, segmentBoundary) => {
  headers2["Content-Type"] = `multipart/form-data; boundary=${segmentBoundary}`;
  const textEncoder = new TextEncoder();
  let buffer = new Uint8Array(0);
  const endBuffer = textEncoder.encode("\r\n");
  function push(l) {
    const prevBuffer = buffer;
    const newBuffer = l instanceof Uint8Array ? l : new Uint8Array(textEncoder.encode(l));
    buffer = new Uint8Array(prevBuffer.length + newBuffer.length + 2);
    buffer.set(prevBuffer);
    buffer.set(newBuffer, prevBuffer.length);
    buffer.set(endBuffer, buffer.length - 2);
  }
  __name(push, "push");
  function stripCrLf(s) {
    return s.replace(/\r\n|\r|\n/g, " ");
  }
  __name(stripCrLf, "stripCrLf");
  function quote(s) {
    return `"${stripCrLf(s.replace(/"/g, "%22"))}"`;
  }
  __name(quote, "quote");
  const flattenedData = flattenAndStringify(data);
  for (const k in flattenedData) {
    if (!Object.prototype.hasOwnProperty.call(flattenedData, k)) {
      continue;
    }
    const v = flattenedData[k];
    push(`--${segmentBoundary}`);
    if (Object.prototype.hasOwnProperty.call(v, "data")) {
      const typedEntry = v;
      push(`Content-Disposition: form-data; name=${quote(k)}; filename=${quote(typedEntry.name || "blob")}`);
      push(`Content-Type: ${stripCrLf(typedEntry.type || "application/octet-stream")}`);
      push("");
      push(typedEntry.data);
    } else {
      push(`Content-Disposition: form-data; name=${quote(k)}`);
      push("");
      push(v);
    }
  }
  push(`--${segmentBoundary}--`);
  return buffer;
}, "multipartDataGenerator");
function multipartRequestDataProcessor(method, data, headers2, callback) {
  data = data || {};
  if (method !== "POST") {
    return callback(null, queryStringifyRequestData(data));
  }
  this._stripe._platformFunctions.tryBufferData(data).then((bufferedData) => {
    const buffer = multipartDataGenerator(
      bufferedData,
      headers2,
      // segment boundaries must be generated from a cryptographically secure method
      // see: https://go/j/RUN_DEVSDK-2807
      this._stripe._platformFunctions.uuid4()
    );
    return callback(null, buffer);
  }).catch((err) => callback(err, null));
}
__name(multipartRequestDataProcessor, "multipartRequestDataProcessor");

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Files.js
var FileResource = class extends StripeResource {
  static {
    __name(this, "FileResource");
  }
  constructor() {
    super(...arguments);
    this.requestDataProcessor = multipartRequestDataProcessor;
  }
  /**
   * Returns a list of the files that your account has access to. Stripe sorts and returns the files by their creation dates, placing the most recently created files at the top.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/files", params, options, {
      methodType: "list"
    });
  }
  /**
   * To upload a file to Stripe, you need to send a request of type multipart/form-data. Include the file you want to upload in the request, and the parameters for creating a file.
   *
   * All of Stripe's officially supported Client libraries support sending multipart/form-data.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/files", params, options, {
      headers: {
        "Content-Type": "multipart/form-data"
      },
      apiBase: "files"
    });
  }
  /**
   * Retrieves the details of an existing file object. After you supply a unique file ID, Stripe returns the corresponding file object. Learn how to [access file contents](https://docs.stripe.com/docs/file-upload#download-file-contents).
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/files/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/FileLinks.js
var FileLinkResource = class extends StripeResource {
  static {
    __name(this, "FileLinkResource");
  }
  /**
   * Returns a list of file links.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/file_links", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new file link object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/file_links", params, options);
  }
  /**
   * Retrieves the file link with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/file_links/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing file link object. Expired links can no longer be updated.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/file_links/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Invoices.js
var InvoiceResource = class extends StripeResource {
  static {
    __name(this, "InvoiceResource");
  }
  /**
   * Permanently deletes a one-off invoice draft. This cannot be undone. Attempts to delete invoices that are no longer in a draft state will fail; once an invoice has been finalized or if an invoice is for a subscription, it must be [voided](https://docs.stripe.com/api/invoices/void).
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/invoices/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the invoice with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/invoices/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Draft invoices are fully editable. Once an invoice is [finalized](https://docs.stripe.com/docs/billing/invoices/workflow#finalized),
   * you can no longer change most of its details, including monetary values and collection_method. For most invoices,
   * this also includes description.
   *
   * If you would like to stop the Stripe Billing engine from automatically finalizing, reattempting payments on,
   * sending reminders for, or [automatically reconciling](https://docs.stripe.com/docs/billing/invoices/reconciliation) invoices, pass
   * auto_advance=false.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * You can list all invoices, or list the invoices for a specific customer. The invoices are returned sorted by creation date, with the most recently created invoices appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/invoices", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                lines: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          pricing: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          quantity_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * This endpoint creates a draft invoice for a given customer. The invoice remains a draft until you [finalize the invoice, which allows you to [pay](/api/invoices/pay) or <a href="/api/invoices/send">send](https://docs.stripe.com/api/invoices/finalize) the invoice to your customers.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/invoices", params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Search for invoices you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/invoices/search", params, options, {
      methodType: "search",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                lines: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          pricing: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          quantity_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Adds multiple line items to an invoice. This is only possible when an invoice is still a draft.
   */
  addLines(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/add_lines`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                },
                quantity_decimal: { kind: "decimal_string" }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Attaches a PaymentIntent or an Out of Band Payment to the invoice, adding it to the list of payments.
   *
   * For the PaymentIntent, when the PaymentIntent's status changes to succeeded, the payment is credited
   * to the invoice, increasing its amount_paid. When the invoice is fully paid, the
   * invoice's status becomes paid.
   *
   * If the PaymentIntent's status is already succeeded when it's attached, it's
   * credited to the invoice immediately.
   *
   * See: [Partial payments](https://docs.stripe.com/docs/invoicing/partial-payments) to learn more.
   */
  attachPayment(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/attach_payment`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Stripe automatically finalizes drafts before sending and attempting payment on invoices. However, if you'd like to finalize a draft invoice manually, you can do so using this method.
   */
  finalizeInvoice(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/finalize`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Marking an invoice as uncollectible is useful for keeping track of bad debts that can be written off for accounting purposes.
   */
  markUncollectible(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/mark_uncollectible`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Stripe automatically creates and then attempts to collect payment on invoices for customers on subscriptions according to your [subscriptions settings](https://dashboard.stripe.com/account/billing/automatic). However, if you'd like to attempt payment on an invoice out of the normal collection schedule or for some other reason, you can do so.
   */
  pay(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/pay`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Removes multiple line items from an invoice. This is only possible when an invoice is still a draft.
   */
  removeLines(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/remove_lines`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Stripe will automatically send invoices to customers according to your [subscriptions settings](https://dashboard.stripe.com/account/billing/automatic). However, if you'd like to manually send an invoice to your customer out of the normal schedule, you can do so. When sending invoices that have already been paid, there will be no reference to the payment in the email.
   *
   * Requests made in test-mode result in no emails being sent, despite sending an invoice.sent event.
   */
  sendInvoice(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/send`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates multiple line items on an invoice. This is only possible when an invoice is still a draft.
   */
  updateLines(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/update_lines`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                },
                quantity_decimal: { kind: "decimal_string" }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Mark a finalized invoice as void. This cannot be undone. Voiding an invoice is similar to [deletion](https://docs.stripe.com/api/invoices/delete), however it only applies to finalized invoices and maintains a papertrail where the invoice can still be found.
   *
   * Consult with local regulations to determine whether and how an invoice might be amended, canceled, or voided in the jurisdiction you're doing business in. You might need to [issue another invoice or <a href="/api/credit_notes/create">credit note](https://docs.stripe.com/api/invoices/create) instead. Stripe recommends that you consult with your legal counsel for advice specific to your business.
   */
  voidInvoice(id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(id)}/void`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * At any time, you can preview the upcoming invoice for a subscription or subscription schedule. This will show you all the charges that are pending, including subscription renewal charges, invoice item charges, etc. It will also show you any discounts that are applicable to the invoice.
   *
   * You can also preview the effects of creating or updating a subscription or subscription schedule, including a preview of any prorations that will take place. To ensure that the actual proration is calculated exactly the same as the previewed proration, you should pass the subscription_details.proration_date parameter when doing the actual subscription update.
   *
   * The recommended way to get only the prorations being previewed on the invoice is to consider line items where parent.subscription_item_details.proration is true.
   *
   * Note that when you are viewing an upcoming invoice, you are simply viewing a preview – the invoice has not yet been created. As such, the upcoming invoice will not show up in invoice listing calls, and you cannot use the API to pay or edit the invoice. If you want to change the amount that your customer will be billed, you can add, remove, or update pending invoice items, or update the customer's discount.
   *
   * Note: Currency conversion calculations use the latest exchange rates. Exchange rates may vary between the time of the preview and the time of the actual invoice creation. [Learn more](https://docs.stripe.com/currencies/conversions)
   */
  createPreview(params, options) {
    return this._makeRequest("POST", "/v1/invoices/create_preview", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          invoice_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                },
                quantity_decimal: { kind: "decimal_string" },
                unit_amount_decimal: { kind: "decimal_string" }
              }
            }
          },
          schedule_details: {
            kind: "object",
            fields: {
              phases: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    add_invoice_items: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          price_data: {
                            kind: "object",
                            fields: {
                              unit_amount_decimal: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    },
                    items: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          price_data: {
                            kind: "object",
                            fields: {
                              unit_amount_decimal: { kind: "decimal_string" }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          },
          subscription_details: {
            kind: "object",
            fields: {
              items: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price_data: {
                      kind: "object",
                      fields: { unit_amount_decimal: { kind: "decimal_string" } }
                    }
                  }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          lines: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    pricing: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    quantity_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving an invoice, you'll get a lines property containing the total count of line items and the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of line items.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/invoices/${encodeURIComponent(id)}/lines`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                pricing: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                quantity_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates an invoice's line item. Some fields, such as tax_amounts, only live on the invoice line item,
   * so they can only be updated through this endpoint. Other fields, such as amount, live on both the invoice
   * item and the invoice line item, so updates on this endpoint will propagate to the invoice item as well.
   * Updating an invoice's line item is only possible before the invoice is finalized.
   */
  updateLineItem(invoiceId, id, params, options) {
    return this._makeRequest("POST", `/v1/invoices/${encodeURIComponent(invoiceId)}/lines/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          price_data: {
            kind: "object",
            fields: { unit_amount_decimal: { kind: "decimal_string" } }
          },
          quantity_decimal: { kind: "decimal_string" }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          pricing: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          quantity_decimal: {
            kind: "nullable",
            inner: { kind: "decimal_string" }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/InvoiceItems.js
var InvoiceItemResource = class extends StripeResource {
  static {
    __name(this, "InvoiceItemResource");
  }
  /**
   * Deletes an invoice item, removing it from an invoice. Deleting invoice items is only possible when they're not attached to invoices, or if it's attached to a draft invoice.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/invoiceitems/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the invoice item with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/invoiceitems/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          pricing: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          quantity_decimal: { kind: "decimal_string" }
        }
      }
    });
  }
  /**
   * Updates the amount or description of an invoice item on an upcoming invoice. Updating an invoice item is only possible before the invoice it's attached to is closed.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/invoiceitems/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          price_data: {
            kind: "object",
            fields: { unit_amount_decimal: { kind: "decimal_string" } }
          },
          quantity_decimal: { kind: "decimal_string" },
          unit_amount_decimal: { kind: "decimal_string" }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          pricing: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          quantity_decimal: { kind: "decimal_string" }
        }
      }
    });
  }
  /**
   * Returns a list of your invoice items. Invoice items are returned sorted by creation date, with the most recently created invoice items appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/invoiceitems", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                pricing: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                quantity_decimal: { kind: "decimal_string" }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates an item to be added to a draft invoice (up to 250 items per invoice). If no invoice is specified, the item will be on the next invoice created for the customer specified.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/invoiceitems", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          price_data: {
            kind: "object",
            fields: { unit_amount_decimal: { kind: "decimal_string" } }
          },
          quantity_decimal: { kind: "decimal_string" },
          unit_amount_decimal: { kind: "decimal_string" }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          pricing: {
            kind: "nullable",
            inner: {
              kind: "object",
              fields: {
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          quantity_decimal: { kind: "decimal_string" }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/InvoicePayments.js
var InvoicePaymentResource = class extends StripeResource {
  static {
    __name(this, "InvoicePaymentResource");
  }
  /**
   * When retrieving an invoice, there is an includable payments property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of payments.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/invoice_payments", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the invoice payment with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/invoice_payments/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/InvoiceRenderingTemplates.js
var InvoiceRenderingTemplateResource = class extends StripeResource {
  static {
    __name(this, "InvoiceRenderingTemplateResource");
  }
  /**
   * List all templates, ordered by creation date, with the most recently created template appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/invoice_rendering_templates", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves an invoice rendering template with the given ID. It by default returns the latest version of the template. Optionally, specify a version to see previous versions.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/invoice_rendering_templates/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the status of an invoice rendering template to ‘archived' so no new Stripe objects (customers, invoices, etc.) can reference it. The template can also no longer be updated. However, if the template is already set on a Stripe object, it will continue to be applied on invoices generated by it.
   */
  archive(id, params, options) {
    return this._makeRequest("POST", `/v1/invoice_rendering_templates/${encodeURIComponent(id)}/archive`, params, options);
  }
  /**
   * Unarchive an invoice rendering template so it can be used on new Stripe objects again.
   */
  unarchive(id, params, options) {
    return this._makeRequest("POST", `/v1/invoice_rendering_templates/${encodeURIComponent(id)}/unarchive`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Mandates.js
var MandateResource = class extends StripeResource {
  static {
    __name(this, "MandateResource");
  }
  /**
   * Retrieves a Mandate object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/mandates/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/OAuth.js
var OAuthResource = class extends StripeResource {
  static {
    __name(this, "OAuthResource");
  }
  constructor() {
    super(...arguments);
    this.basePath = makeURLInterpolator("/");
  }
  authorizeUrl(params, options) {
    params = params || {};
    options = options || {};
    let path = "oauth/authorize";
    if (options.express) {
      path = `express/${path}`;
    }
    if (!params.response_type) {
      params.response_type = "code";
    }
    if (!params.client_id) {
      params.client_id = this._stripe.getClientId();
    }
    if (!params.scope) {
      params.scope = "read_write";
    }
    const connectHost = this._stripe.resolveBaseAddress("connect");
    return `https://${connectHost}/${path}?${queryStringifyRequestData(params)}`;
  }
  token(params, options) {
    return this._makeRequest("POST", "/oauth/token", params, options, {
      apiBase: "connect"
    });
  }
  deauthorize(params, options) {
    if (!params.client_id) {
      params.client_id = this._stripe.getClientId();
    }
    return this._makeRequest("POST", "/oauth/deauthorize", params, options, {
      apiBase: "connect"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentAttemptRecords.js
var PaymentAttemptRecordResource = class extends StripeResource {
  static {
    __name(this, "PaymentAttemptRecordResource");
  }
  /**
   * List all the Payment Attempt Records attached to the specified Payment Record.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_attempt_records", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a Payment Attempt Record with the given ID
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_attempt_records/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentIntents.js
var PaymentIntentResource = class extends StripeResource {
  static {
    __name(this, "PaymentIntentResource");
  }
  /**
   * Returns a list of PaymentIntents.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_intents", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a PaymentIntent object.
   *
   * After the PaymentIntent is created, attach a payment method and [confirm](https://docs.stripe.com/docs/api/payment_intents/confirm)
   * to continue the payment. Learn more about <a href="/docs/payments/payment-intents">the available payment flows
   * with the Payment Intents API.
   *
   * When you use confirm=true during creation, it's equivalent to creating
   * and confirming the PaymentIntent in the same call. You can use any parameters
   * available in the [confirm API](https://docs.stripe.com/docs/api/payment_intents/confirm) when you supply
   * confirm=true.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payment_intents", params, options);
  }
  /**
   * Retrieves the details of a PaymentIntent that has previously been created.
   *
   * You can retrieve a PaymentIntent client-side using a publishable key when the client_secret is in the query string.
   *
   * If you retrieve a PaymentIntent with a publishable key, it only returns a subset of properties. Refer to the [payment intent](https://docs.stripe.com/api/payment_intents/object) object reference for more details.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates properties on a PaymentIntent object without confirming.
   *
   * Depending on which properties you update, you might need to confirm the
   * PaymentIntent again. For example, updating the payment_method
   * always requires you to confirm the PaymentIntent again. If you prefer to
   * update and confirm at the same time, we recommend updating properties through
   * the [confirm API](https://docs.stripe.com/docs/api/payment_intents/confirm) instead.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Search for PaymentIntents you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/payment_intents/search", params, options, {
      methodType: "search"
    });
  }
  /**
   * Manually reconcile the remaining amount for a customer_balance PaymentIntent.
   */
  applyCustomerBalance(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/apply_customer_balance`, params, options);
  }
  /**
   * You can cancel a PaymentIntent object when it's in one of these statuses: requires_payment_method, requires_capture, requires_confirmation, requires_action or, [in rare cases](https://docs.stripe.com/docs/payments/intents), processing.
   *
   * After it's canceled, no additional charges are made by the PaymentIntent and any operations on the PaymentIntent fail with an error. For PaymentIntents with a status of requires_capture, the remaining amount_capturable is automatically refunded.
   *
   * You can directly cancel the PaymentIntent for a Checkout Session only when the PaymentIntent has a status of requires_capture. Otherwise, you must [expire the Checkout Session](https://docs.stripe.com/docs/api/checkout/sessions/expire).
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Capture the funds of an existing uncaptured PaymentIntent when its status is requires_capture.
   *
   * Uncaptured PaymentIntents are cancelled a set number of days (7 by default) after their creation.
   *
   * Learn more about [separate authorization and capture](https://docs.stripe.com/docs/payments/capture-later).
   */
  capture(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/capture`, params, options);
  }
  /**
   * Confirm that your customer intends to pay with current or provided
   * payment method. Upon confirmation, the PaymentIntent will attempt to initiate
   * a payment.
   *
   * If the selected payment method requires additional authentication steps, the
   * PaymentIntent will transition to the requires_action status and
   * suggest additional actions via next_action. If payment fails,
   * the PaymentIntent transitions to the requires_payment_method status or the
   * canceled status if the confirmation limit is reached. If
   * payment succeeds, the PaymentIntent will transition to the succeeded
   * status (or requires_capture, if capture_method is set to manual).
   *
   * If the confirmation_method is automatic, payment may be attempted
   * using our [client SDKs](https://docs.stripe.com/docs/stripe-js/reference#stripe-handle-card-payment)
   * and the PaymentIntent's [client_secret](https://docs.stripe.com/api#payment_intent_object-client_secret).
   * After next_actions are handled by the client, no additional
   * confirmation is required to complete the payment.
   *
   * If the confirmation_method is manual, all payment attempts must be
   * initiated using a secret key.
   *
   * If any actions are required for the payment, the PaymentIntent will
   * return to the requires_confirmation state
   * after those actions are completed. Your server needs to then
   * explicitly re-confirm the PaymentIntent to initiate the next payment
   * attempt.
   *
   * There is a variable upper limit on how many times a PaymentIntent can be confirmed.
   * After this limit is reached, any further calls to this endpoint will
   * transition the PaymentIntent to the canceled state.
   */
  confirm(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/confirm`, params, options);
  }
  /**
   * Perform an incremental authorization on an eligible
   * [PaymentIntent](https://docs.stripe.com/docs/api/payment_intents/object). To be eligible, the
   * PaymentIntent's status must be requires_capture and
   * [incremental_authorization_supported](https://docs.stripe.com/docs/api/charges/object#charge_object-payment_method_details-card_present-incremental_authorization_supported)
   * must be true.
   *
   * Incremental authorizations attempt to increase the authorized amount on
   * your customer's card to the new, higher amount provided. Similar to the
   * initial authorization, incremental authorizations can be declined. A
   * single PaymentIntent can call this endpoint multiple times to further
   * increase the authorized amount.
   *
   * If the incremental authorization succeeds, the PaymentIntent object
   * returns with the updated
   * [amount](https://docs.stripe.com/docs/api/payment_intents/object#payment_intent_object-amount).
   * If the incremental authorization fails, a
   * [card_declined](https://docs.stripe.com/docs/error-codes#card-declined) error returns, and no other
   * fields on the PaymentIntent or Charge update. The PaymentIntent
   * object remains capturable for the previously authorized amount.
   *
   * Each PaymentIntent can have a maximum of 10 incremental authorization attempts, including declines.
   * After it's captured, a PaymentIntent can no longer be incremented.
   *
   * Learn more about incremental authorizations with
   * [in-person payments](https://docs.stripe.com/docs/terminal/features/incremental-authorizations) and
   * [online payments](https://docs.stripe.com/docs/payments/incremental-authorization?platform=web&ui=elements).
   */
  incrementAuthorization(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/increment_authorization`, params, options);
  }
  /**
   * Verifies microdeposits on a PaymentIntent object.
   */
  verifyMicrodeposits(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_intents/${encodeURIComponent(id)}/verify_microdeposits`, params, options);
  }
  /**
   * Lists all LineItems of a given PaymentIntent.
   */
  listAmountDetailsLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_intents/${encodeURIComponent(id)}/amount_details_line_items`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentLinks.js
var PaymentLinkResource = class extends StripeResource {
  static {
    __name(this, "PaymentLinkResource");
  }
  /**
   * Returns a list of your payment links.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_links", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                line_items: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          price: {
                            kind: "nullable",
                            inner: {
                              kind: "object",
                              fields: {
                                currency_options: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      tiers: {
                                        kind: "array",
                                        element: {
                                          kind: "object",
                                          fields: {
                                            flat_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            },
                                            unit_amount_decimal: {
                                              kind: "nullable",
                                              inner: { kind: "decimal_string" }
                                            }
                                          }
                                        }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a payment link.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payment_links", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieve a payment link.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_links/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates a payment link.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_links/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    price: {
                      kind: "nullable",
                      inner: {
                        kind: "object",
                        fields: {
                          currency_options: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                tiers: {
                                  kind: "array",
                                  element: {
                                    kind: "object",
                                    fields: {
                                      flat_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      },
                                      unit_amount_decimal: {
                                        kind: "nullable",
                                        inner: { kind: "decimal_string" }
                                      }
                                    }
                                  }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving a payment link, there is an includable line_items property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of line items.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_links/${encodeURIComponent(id)}/line_items`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      currency_options: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            tiers: {
                              kind: "array",
                              element: {
                                kind: "object",
                                fields: {
                                  flat_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentMethods.js
var PaymentMethodResource = class extends StripeResource {
  static {
    __name(this, "PaymentMethodResource");
  }
  /**
   * Returns a list of all PaymentMethods.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_methods", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a PaymentMethod object. Read the [Stripe.js reference](https://docs.stripe.com/docs/stripe-js/reference#stripe-create-payment-method) to learn how to create PaymentMethods via Stripe.js.
   *
   * Instead of creating a PaymentMethod directly, we recommend using the [PaymentIntents API to accept a payment immediately or the <a href="/docs/payments/save-and-reuse">SetupIntent](https://docs.stripe.com/docs/payments/accept-a-payment) API to collect payment method details ahead of a future payment.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payment_methods", params, options);
  }
  /**
   * Retrieves a PaymentMethod object attached to the StripeAccount. To retrieve a payment method attached to a Customer, you should use [Retrieve a Customer's PaymentMethods](https://docs.stripe.com/docs/api/payment_methods/customer)
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_methods/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a PaymentMethod object. A PaymentMethod must be attached to a customer to be updated.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_methods/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Attaches a PaymentMethod object to a Customer.
   *
   * To attach a new PaymentMethod to a customer for future payments, we recommend you use a [SetupIntent](https://docs.stripe.com/docs/api/setup_intents)
   * or a PaymentIntent with [setup_future_usage](https://docs.stripe.com/docs/api/payment_intents/create#create_payment_intent-setup_future_usage).
   * These approaches will perform any necessary steps to set up the PaymentMethod for future payments. Using the /v1/payment_methods/:id/attach
   * endpoint without first using a SetupIntent or PaymentIntent with setup_future_usage does not optimize the PaymentMethod for
   * future use, which makes later declines and payment friction more likely.
   * See [Optimizing cards for future payments](https://docs.stripe.com/docs/payments/payment-intents#future-usage) for more information about setting up
   * future payments.
   *
   * To use this PaymentMethod as the default for invoice or subscription payments,
   * set [invoice_settings.default_payment_method](https://docs.stripe.com/docs/api/customers/update#update_customer-invoice_settings-default_payment_method),
   * on the Customer to the PaymentMethod's ID.
   */
  attach(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_methods/${encodeURIComponent(id)}/attach`, params, options);
  }
  /**
   * Detaches a PaymentMethod object from a Customer. Detachment is permanent and irreversible — once detached, a PaymentMethod can no longer be used for payments or re-attached to a Customer.
   */
  detach(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_methods/${encodeURIComponent(id)}/detach`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentMethodConfigurations.js
var PaymentMethodConfigurationResource = class extends StripeResource {
  static {
    __name(this, "PaymentMethodConfigurationResource");
  }
  /**
   * List payment method configurations
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_method_configurations", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a payment method configuration
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payment_method_configurations", params, options);
  }
  /**
   * Retrieve payment method configuration
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_method_configurations/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Update payment method configuration
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_method_configurations/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentMethodDomains.js
var PaymentMethodDomainResource = class extends StripeResource {
  static {
    __name(this, "PaymentMethodDomainResource");
  }
  /**
   * Lists the details of existing payment method domains.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_method_domains", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a payment method domain.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payment_method_domains", params, options);
  }
  /**
   * Retrieves the details of an existing payment method domain.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_method_domains/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing payment method domain.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_method_domains/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Some payment methods might require additional steps to register a domain. If the requirements weren't satisfied when the domain was created, the payment method will be inactive on the domain.
   * The payment method doesn't appear in Elements or Embedded Checkout for this domain until it is active.
   *
   * To activate a payment method on an existing payment method domain, complete the required registration steps specific to the payment method, and then validate the payment method domain with this endpoint.
   *
   * Related guides: [Payment method domains](https://docs.stripe.com/docs/payments/payment-methods/pmd-registration).
   */
  validate(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_method_domains/${encodeURIComponent(id)}/validate`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PaymentRecords.js
var PaymentRecordResource = class extends StripeResource {
  static {
    __name(this, "PaymentRecordResource");
  }
  /**
   * List all the Payment Records for a given merchant.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payment_records", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a Payment Record with the given ID
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payment_records/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Report a new payment attempt on the specified Payment Record. A new payment
   *  attempt can only be specified if all other payment attempts are canceled or failed.
   */
  reportPaymentAttempt(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_payment_attempt`, params, options);
  }
  /**
   * Report that the most recent payment attempt on the specified Payment Record
   *  was canceled.
   */
  reportPaymentAttemptCanceled(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_payment_attempt_canceled`, params, options);
  }
  /**
   * Report that the most recent payment attempt on the specified Payment Record
   *  failed or errored.
   */
  reportPaymentAttemptFailed(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_payment_attempt_failed`, params, options);
  }
  /**
   * Report that the most recent payment attempt on the specified Payment Record
   *  was guaranteed.
   */
  reportPaymentAttemptGuaranteed(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_payment_attempt_guaranteed`, params, options);
  }
  /**
   * Report informational updates on the specified Payment Record.
   */
  reportPaymentAttemptInformational(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_payment_attempt_informational`, params, options);
  }
  /**
   * Report that the most recent payment attempt on the specified Payment Record
   *  was refunded.
   */
  reportRefund(id, params, options) {
    return this._makeRequest("POST", `/v1/payment_records/${encodeURIComponent(id)}/report_refund`, params, options);
  }
  /**
   * Report a new Payment Record. You may report a Payment Record as it is
   *  initialized and later report updates through the other report_* methods, or report Payment
   *  Records in a terminal state directly, through this method.
   */
  reportPayment(params, options) {
    return this._makeRequest("POST", "/v1/payment_records/report_payment", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Payouts.js
var PayoutResource = class extends StripeResource {
  static {
    __name(this, "PayoutResource");
  }
  /**
   * Returns a list of existing payouts sent to third-party bank accounts or payouts that Stripe sent to you. The payouts return in sorted order, with the most recently created payouts appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/payouts", params, options, {
      methodType: "list"
    });
  }
  /**
   * To send funds to your own bank account, create a new payout object. Your [Stripe balance](https://docs.stripe.com/api#balance) must cover the payout amount. If it doesn't, you receive an “Insufficient Funds” error.
   *
   * If your API key is in test mode, money won't actually be sent, though every other action occurs as if you're in live mode.
   *
   * If you create a manual payout on a Stripe account that uses multiple payment source types, you need to specify the source type balance that the payout draws from. The [balance object](https://docs.stripe.com/api/balances/object) details available and pending amounts by source type.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/payouts", params, options);
  }
  /**
   * Retrieves the details of an existing payout. Supply the unique payout ID from either a payout creation request or the payout list. Stripe returns the corresponding payout information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/payouts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified payout by setting the values of the parameters you pass. We don't change parameters that you don't provide. This request only accepts the metadata as arguments.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/payouts/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * You can cancel a previously created payout if its status is pending. Stripe refunds the funds to your available balance. You can't cancel automatic Stripe payouts.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/payouts/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Reverses a payout by debiting the destination bank account. At this time, you can only reverse payouts for connected accounts to US and Canadian bank accounts. If the payout is manual and in the pending status, use /v1/payouts/:id/cancel instead.
   *
   * By requesting a reversal through /v1/payouts/:id/reverse, you confirm that the authorized signatory of the selected bank account authorizes the debit on the bank account and that no other authorization is required.
   */
  reverse(id, params, options) {
    return this._makeRequest("POST", `/v1/payouts/${encodeURIComponent(id)}/reverse`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Plans.js
var PlanResource = class extends StripeResource {
  static {
    __name(this, "PlanResource");
  }
  /**
   * Deleting plans means new subscribers can't be added. Existing subscribers aren't affected.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/plans/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the plan with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/plans/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          amount_decimal: { kind: "nullable", inner: { kind: "decimal_string" } },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates the specified plan by setting the values of the parameters passed. Any parameters not provided are left unchanged. By design, you cannot change a plan's ID, amount, currency, or billing cycle.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/plans/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          amount_decimal: { kind: "nullable", inner: { kind: "decimal_string" } },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Returns a list of your plans.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/plans", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * You can now model subscriptions more flexibly using the [Prices API](https://docs.stripe.com/api#prices). It replaces the Plans API and is backwards compatible to simplify your migration.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/plans", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          amount_decimal: { kind: "decimal_string" },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: { kind: "decimal_string" },
                unit_amount_decimal: { kind: "decimal_string" }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          amount_decimal: { kind: "nullable", inner: { kind: "decimal_string" } },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Prices.js
var PriceResource = class extends StripeResource {
  static {
    __name(this, "PriceResource");
  }
  /**
   * Returns a list of your active prices, excluding [inline prices](https://docs.stripe.com/docs/products-prices/pricing-models#inline-pricing). For the list of inactive prices, set active to false.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/prices", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                currency_options: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a new [Price for an existing <a href="https://docs.stripe.com/api/products">Product](https://docs.stripe.com/api/prices). The Price can be recurring or one-time.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/prices", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          currency_options: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: { kind: "decimal_string" },
                      unit_amount_decimal: { kind: "decimal_string" }
                    }
                  }
                },
                unit_amount_decimal: { kind: "decimal_string" }
              }
            }
          },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: { kind: "decimal_string" },
                unit_amount_decimal: { kind: "decimal_string" }
              }
            }
          },
          unit_amount_decimal: { kind: "decimal_string" }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          currency_options: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          unit_amount_decimal: {
            kind: "nullable",
            inner: { kind: "decimal_string" }
          }
        }
      }
    });
  }
  /**
   * Retrieves the price with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/prices/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          currency_options: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          unit_amount_decimal: {
            kind: "nullable",
            inner: { kind: "decimal_string" }
          }
        }
      }
    });
  }
  /**
   * Updates the specified price by setting the values of the parameters passed. Any parameters not provided are left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/prices/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          currency_options: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          tiers: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                flat_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          },
          unit_amount_decimal: {
            kind: "nullable",
            inner: { kind: "decimal_string" }
          }
        }
      }
    });
  }
  /**
   * Search for prices you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/prices/search", params, options, {
      methodType: "search",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                currency_options: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                tiers: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      flat_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                },
                unit_amount_decimal: {
                  kind: "nullable",
                  inner: { kind: "decimal_string" }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Products.js
var ProductResource2 = class extends StripeResource {
  static {
    __name(this, "ProductResource");
  }
  /**
   * Delete a product. Deleting a product is only possible if it has no prices associated with it. Additionally, deleting a product with type=good is only possible if it has no SKUs associated with it.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/products/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the details of an existing product. Supply the unique product ID from either a product creation request or the product list, and Stripe will return the corresponding product information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/products/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specific product by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/products/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of your products. The products are returned sorted by creation date, with the most recently created products appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/products", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new product object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/products", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          default_price_data: {
            kind: "object",
            fields: {
              currency_options: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: { kind: "decimal_string" },
                          unit_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    },
                    unit_amount_decimal: { kind: "decimal_string" }
                  }
                }
              },
              unit_amount_decimal: { kind: "decimal_string" }
            }
          }
        }
      }
    });
  }
  /**
   * Search for products you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/products/search", params, options, {
      methodType: "search"
    });
  }
  /**
   * Deletes the feature attachment to a product
   */
  deleteFeature(productId, id, params, options) {
    return this._makeRequest("DELETE", `/v1/products/${encodeURIComponent(productId)}/features/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves a product_feature, which represents a feature attachment to a product
   */
  retrieveFeature(productId, id, params, options) {
    return this._makeRequest("GET", `/v1/products/${encodeURIComponent(productId)}/features/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieve a list of features for a product
   */
  listFeatures(id, params, options) {
    return this._makeRequest("GET", `/v1/products/${encodeURIComponent(id)}/features`, params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a product_feature, which represents a feature attachment to a product
   */
  createFeature(id, params, options) {
    return this._makeRequest("POST", `/v1/products/${encodeURIComponent(id)}/features`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/PromotionCodes.js
var PromotionCodeResource = class extends StripeResource {
  static {
    __name(this, "PromotionCodeResource");
  }
  /**
   * Returns a list of your promotion codes.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/promotion_codes", params, options, {
      methodType: "list"
    });
  }
  /**
   * A promotion code points to an underlying promotion. You can optionally restrict the code to a specific customer, redemption limit, and expiration date.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/promotion_codes", params, options);
  }
  /**
   * Retrieves the promotion code with the given ID. In order to retrieve a promotion code by the customer-facing code use [list](https://docs.stripe.com/docs/api/promotion_codes/list) with the desired code.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/promotion_codes/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified promotion code by setting the values of the parameters passed. Most fields are, by design, not editable.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/promotion_codes/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Quotes.js
var QuoteResource = class extends StripeResource {
  static {
    __name(this, "QuoteResource");
  }
  /**
   * Returns a list of your quotes.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/quotes", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                computed: {
                  kind: "object",
                  fields: {
                    upfront: {
                      kind: "object",
                      fields: {
                        line_items: {
                          kind: "object",
                          fields: {
                            data: {
                              kind: "array",
                              element: {
                                kind: "object",
                                fields: {
                                  price: {
                                    kind: "nullable",
                                    inner: {
                                      kind: "object",
                                      fields: {
                                        currency_options: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              tiers: {
                                                kind: "array",
                                                element: {
                                                  kind: "object",
                                                  fields: {
                                                    flat_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    },
                                                    unit_amount_decimal: {
                                                      kind: "nullable",
                                                      inner: {
                                                        kind: "decimal_string"
                                                      }
                                                    }
                                                  }
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * A quote models prices and services for a customer. Default options for header, description, footer, and expires_at can be set in the dashboard via the [quote template](https://dashboard.stripe.com/settings/billing/quote).
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/quotes", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: { kind: "decimal_string" }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the quote with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/quotes/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * A quote models prices and services for a customer.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/quotes/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          line_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Accepts the specified quote.
   */
  accept(id, params, options) {
    return this._makeRequest("POST", `/v1/quotes/${encodeURIComponent(id)}/accept`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Cancels the quote.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/quotes/${encodeURIComponent(id)}/cancel`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Finalizes the quote.
   */
  finalizeQuote(id, params, options) {
    return this._makeRequest("POST", `/v1/quotes/${encodeURIComponent(id)}/finalize`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          computed: {
            kind: "object",
            fields: {
              upfront: {
                kind: "object",
                fields: {
                  line_items: {
                    kind: "object",
                    fields: {
                      data: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            price: {
                              kind: "nullable",
                              inner: {
                                kind: "object",
                                fields: {
                                  currency_options: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        tiers: {
                                          kind: "array",
                                          element: {
                                            kind: "object",
                                            fields: {
                                              flat_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              },
                                              unit_amount_decimal: {
                                                kind: "nullable",
                                                inner: {
                                                  kind: "decimal_string"
                                                }
                                              }
                                            }
                                          }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  tiers: {
                                    kind: "array",
                                    element: {
                                      kind: "object",
                                      fields: {
                                        flat_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        },
                                        unit_amount_decimal: {
                                          kind: "nullable",
                                          inner: { kind: "decimal_string" }
                                        }
                                      }
                                    }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Download the PDF for a finalized quote. Explanation for special handling can be found [here](https://docs.stripe.com/quotes/overview#quote_pdf)
   */
  pdf(id, params, options) {
    return this._makeRequest("GET", `/v1/quotes/${encodeURIComponent(id)}/pdf`, params, options, {
      apiBase: "files",
      streaming: true
    });
  }
  /**
   * When retrieving a quote, there is an includable [computed.upfront.line_items](https://stripe.com/docs/api/quotes/object#quote_object-computed-upfront-line_items) property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of upfront line items.
   */
  listComputedUpfrontLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/quotes/${encodeURIComponent(id)}/computed_upfront_line_items`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      currency_options: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            tiers: {
                              kind: "array",
                              element: {
                                kind: "object",
                                fields: {
                                  flat_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * When retrieving a quote, there is an includable line_items property containing the first handful of those items. There is also a URL where you can retrieve the full (paginated) list of line items.
   */
  listLineItems(id, params, options) {
    return this._makeRequest("GET", `/v1/quotes/${encodeURIComponent(id)}/line_items`, params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price: {
                  kind: "nullable",
                  inner: {
                    kind: "object",
                    fields: {
                      currency_options: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            tiers: {
                              kind: "array",
                              element: {
                                kind: "object",
                                fields: {
                                  flat_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  },
                                  unit_amount_decimal: {
                                    kind: "nullable",
                                    inner: { kind: "decimal_string" }
                                  }
                                }
                              }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      tiers: {
                        kind: "array",
                        element: {
                          kind: "object",
                          fields: {
                            flat_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            },
                            unit_amount_decimal: {
                              kind: "nullable",
                              inner: { kind: "decimal_string" }
                            }
                          }
                        }
                      },
                      unit_amount_decimal: {
                        kind: "nullable",
                        inner: { kind: "decimal_string" }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Refunds.js
var RefundResource2 = class extends StripeResource {
  static {
    __name(this, "RefundResource");
  }
  /**
   * Returns a list of all refunds you created. We return the refunds in sorted order, with the most recent refunds appearing first. The 10 most recent refunds are always available by default on the Charge object.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/refunds", params, options, {
      methodType: "list"
    });
  }
  /**
   * When you create a new refund, you must specify a Charge or a PaymentIntent object on which to create it.
   *
   * Creating a new refund will refund a charge that has previously been created but not yet refunded.
   * Funds will be refunded to the credit or debit card that was originally charged.
   *
   * You can optionally refund only part of a charge.
   * You can do so multiple times, until the entire charge has been refunded.
   *
   * Once entirely refunded, a charge can't be refunded again.
   * This method will raise an error when called on an already-refunded charge,
   * or when trying to refund more money than is left on a charge.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/refunds", params, options);
  }
  /**
   * Retrieves the details of an existing refund.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/refunds/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the refund that you specify by setting the values of the passed parameters. Any parameters that you don't provide remain unchanged.
   *
   * This request only accepts metadata as an argument.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/refunds/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancels a refund with a status of requires_action.
   *
   * You can't cancel refunds in other states. Only refunds for payment methods that require customer action can enter the requires_action state.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/refunds/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Reviews.js
var ReviewResource = class extends StripeResource {
  static {
    __name(this, "ReviewResource");
  }
  /**
   * Returns a list of Review objects that have open set to true. The objects are sorted in descending order by creation date, with the most recently created object appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/reviews", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves a Review object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/reviews/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Approves a Review object, closing it and removing it from the list of reviews.
   */
  approve(id, params, options) {
    return this._makeRequest("POST", `/v1/reviews/${encodeURIComponent(id)}/approve`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/SetupAttempts.js
var SetupAttemptResource = class extends StripeResource {
  static {
    __name(this, "SetupAttemptResource");
  }
  /**
   * Returns a list of SetupAttempts that associate with a provided SetupIntent.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/setup_attempts", params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/SetupIntents.js
var SetupIntentResource = class extends StripeResource {
  static {
    __name(this, "SetupIntentResource");
  }
  /**
   * Returns a list of SetupIntents.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/setup_intents", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a SetupIntent object.
   *
   * After you create the SetupIntent, attach a payment method and [confirm](https://docs.stripe.com/docs/api/setup_intents/confirm)
   * it to collect any required permissions to charge the payment method later.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/setup_intents", params, options);
  }
  /**
   * Retrieves the details of a SetupIntent that has previously been created.
   *
   * Client-side retrieval using a publishable key is allowed when the client_secret is provided in the query string.
   *
   * When retrieved with a publishable key, only a subset of properties will be returned. Please refer to the [SetupIntent](https://docs.stripe.com/api#setup_intent_object) object reference for more details.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/setup_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates a SetupIntent object.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/setup_intents/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * You can cancel a SetupIntent object when it's in one of these statuses: requires_payment_method, requires_confirmation, or requires_action.
   *
   * After you cancel it, setup is abandoned and any operations on the SetupIntent fail with an error. You can't cancel the SetupIntent for a Checkout Session. [Expire the Checkout Session](https://docs.stripe.com/docs/api/checkout/sessions/expire) instead.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/setup_intents/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Confirm that your customer intends to set up the current or
   * provided payment method. For example, you would confirm a SetupIntent
   * when a customer hits the “Save” button on a payment method management
   * page on your website.
   *
   * If the selected payment method does not require any additional
   * steps from the customer, the SetupIntent will transition to the
   * succeeded status.
   *
   * Otherwise, it will transition to the requires_action status and
   * suggest additional actions via next_action. If setup fails,
   * the SetupIntent will transition to the
   * requires_payment_method status or the canceled status if the
   * confirmation limit is reached.
   */
  confirm(id, params, options) {
    return this._makeRequest("POST", `/v1/setup_intents/${encodeURIComponent(id)}/confirm`, params, options);
  }
  /**
   * Verifies microdeposits on a SetupIntent object.
   */
  verifyMicrodeposits(id, params, options) {
    return this._makeRequest("POST", `/v1/setup_intents/${encodeURIComponent(id)}/verify_microdeposits`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ShippingRates.js
var ShippingRateResource = class extends StripeResource {
  static {
    __name(this, "ShippingRateResource");
  }
  /**
   * Returns a list of your shipping rates.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/shipping_rates", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new shipping rate object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/shipping_rates", params, options);
  }
  /**
   * Returns the shipping rate object with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/shipping_rates/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing shipping rate object.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/shipping_rates/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Sources.js
var SourceResource = class extends StripeResource {
  static {
    __name(this, "SourceResource");
  }
  /**
   * Retrieves an existing source object. Supply the unique source ID from a source creation request and Stripe will return the corresponding up-to-date source object information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/sources/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified source by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   *
   * This request accepts the metadata and owner as arguments. It is also possible to update type specific information for selected payment methods. Please refer to our [payment method guides](https://docs.stripe.com/docs/sources) for more detail.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/sources/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Creates a new source object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/sources", params, options);
  }
  /**
   * Verify a given source.
   */
  verify(id, params, options) {
    return this._makeRequest("POST", `/v1/sources/${encodeURIComponent(id)}/verify`, params, options);
  }
  /**
   * List source transactions for a given source.
   */
  listSourceTransactions(id, params, options) {
    return this._makeRequest("GET", `/v1/sources/${encodeURIComponent(id)}/source_transactions`, params, options, {
      methodType: "list"
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Subscriptions.js
var SubscriptionResource = class extends StripeResource {
  static {
    __name(this, "SubscriptionResource");
  }
  /**
   * Cancels a customer's subscription immediately. The customer won't be charged again for the subscription. After it's canceled, the subscription is largely immutable. You can still update its [metadata](https://docs.stripe.com/metadata) and cancellation_details.
   *
   * Pending invoice items are included on a final invoice if you generate one. Otherwise, they remain pending and can be billed on another invoice for the customer. To prevent billing, manually [delete](https://docs.stripe.com/api/invoiceitems/delete) them. If you've set the subscription to cancel at the end of the period, any pending prorations are also left in place and collected at the end of the period. But if the subscription is set to cancel immediately, pending prorations are removed if invoice_now and prorate are both set to false.
   *
   * By default, upon subscription cancellation, Stripe stops automatic collection of all finalized invoices for the customer. This is intended to prevent unexpected payment attempts after the customer has canceled a subscription. However, you can resume automatic collection of the invoices manually after subscription cancellation to have us proceed. Or, you could check for unpaid invoices before allowing the customer to cancel the subscription at all.
   */
  cancel(id, params, options) {
    return this._makeRequest("DELETE", `/v1/subscriptions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the subscription with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/subscriptions/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates an existing subscription to match the specified parameters.
   * When changing prices or quantities, we optionally prorate the price we charge next month to make up for any price changes.
   * To preview how the proration is calculated, use the [create preview](https://docs.stripe.com/docs/api/invoices/create_preview) endpoint.
   *
   * By default, we prorate subscription changes. For example, if a customer signs up on May 1 for a 100 price, they'll be billed 100 immediately. If on May 15 they switch to a 200 price, then on June 1 they'll be billed 250 (200 for a renewal of her subscription, plus a 50 prorating adjustment for half of the previous month's 100 difference). Similarly, a downgrade generates a credit that is applied to the next invoice. We also prorate when you make quantity changes. You can also [use scripts to prorate your billing. To learn more, see <a href="/billing/subscriptions/prorations">Prorations](https://docs.stripe.com/billing/scripts/stripe-authored/proration).
   *
   * Switching prices does not normally change the billing date or generate an immediate charge unless:
   *
   *
   * The billing interval is changed (for example, from monthly to yearly).
   * The subscription moves from free to paid.
   * A trial starts or ends.
   *
   *
   * In these cases, we apply a credit for the unused time on the previous price, immediately charge the customer using the new price, and reset the billing date. Learn about how [Stripe immediately attempts payment for subscription changes](https://docs.stripe.com/docs/billing/subscriptions/upgrade-downgrade#immediate-payment).
   *
   * If you want to charge for an upgrade immediately, pass proration_behavior as always_invoice to create prorations, automatically invoice the customer for those proration adjustments, and attempt to collect payment. If you pass create_prorations, the prorations are created but not automatically invoiced. If you want to bill the customer for the prorations before the subscription's renewal date, you need to manually [invoice the customer](https://docs.stripe.com/docs/api/invoices/create).
   *
   * If you don't want to prorate, set the proration_behavior option to none. With this option, the customer is billed 100 on May 1 and 200 on June 1. Similarly, if you set proration_behavior to none when switching between different billing intervals (for example, from monthly to yearly), we don't generate any credits for the old subscription's unused time. We still reset the billing date and bill immediately for the new subscription.
   *
   * Updating the quantity on a subscription many times in an hour may result in [rate limiting. If you need to bill for a frequently changing quantity, consider integrating <a href="/docs/billing/subscriptions/usage-based">usage-based billing](https://docs.stripe.com/docs/rate-limits) instead.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/subscriptions/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          add_invoice_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          },
          items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Removes the currently applied discount on a subscription.
   */
  deleteDiscount(id, params, options) {
    return this._makeRequest("DELETE", `/v1/subscriptions/${encodeURIComponent(id)}/discount`, params, options);
  }
  /**
   * By default, returns a list of subscriptions that have not been canceled. In order to list canceled subscriptions, specify status=canceled.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/subscriptions", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                items: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          plan: {
                            kind: "object",
                            fields: {
                              amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              }
                            }
                          },
                          price: {
                            kind: "object",
                            fields: {
                              currency_options: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    tiers: {
                                      kind: "array",
                                      element: {
                                        kind: "object",
                                        fields: {
                                          flat_amount_decimal: {
                                            kind: "nullable",
                                            inner: { kind: "decimal_string" }
                                          },
                                          unit_amount_decimal: {
                                            kind: "nullable",
                                            inner: { kind: "decimal_string" }
                                          }
                                        }
                                      }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Creates a new subscription on an existing customer. Each customer can have up to 500 active or scheduled subscriptions.
   *
   * When you create a subscription with collection_method=charge_automatically, the first invoice is finalized as part of the request.
   * The payment_behavior parameter determines the exact behavior of the initial payment.
   *
   * To start subscriptions where the first invoice always begins in a draft status, use [subscription schedules](https://docs.stripe.com/docs/billing/subscriptions/subscription-schedules#managing) instead.
   * Schedules provide the flexibility to model more complex billing configurations that change over time.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/subscriptions", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          add_invoice_items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          },
          items: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                price_data: {
                  kind: "object",
                  fields: { unit_amount_decimal: { kind: "decimal_string" } }
                }
              }
            }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Search for subscriptions you've previously created using Stripe's [Search Query Language](https://docs.stripe.com/docs/search#search-query-language).
   * Don't use search in read-after-write flows where strict consistency is necessary. Under normal operating
   * conditions, data is searchable in less than a minute. Occasionally, propagation of new or updated data can be up
   * to an hour behind during outages. Search functionality is not available to merchants in India.
   */
  search(params, options) {
    return this._makeRequest("GET", "/v1/subscriptions/search", params, options, {
      methodType: "search",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                items: {
                  kind: "object",
                  fields: {
                    data: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          plan: {
                            kind: "object",
                            fields: {
                              amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              }
                            }
                          },
                          price: {
                            kind: "object",
                            fields: {
                              currency_options: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    tiers: {
                                      kind: "array",
                                      element: {
                                        kind: "object",
                                        fields: {
                                          flat_amount_decimal: {
                                            kind: "nullable",
                                            inner: { kind: "decimal_string" }
                                          },
                                          unit_amount_decimal: {
                                            kind: "nullable",
                                            inner: { kind: "decimal_string" }
                                          }
                                        }
                                      }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Upgrade the billing_mode of an existing subscription.
   */
  migrate(id, params, options) {
    return this._makeRequest("POST", `/v1/subscriptions/${encodeURIComponent(id)}/migrate`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Pauses a subscription by transitioning it to the paused status. A paused subscription does not generate invoices and will not advance to new billing periods. The subscription can be resumed later using the resume endpoint. Cannot pause subscriptions with attached schedules.
   */
  pause(id, params, options) {
    return this._makeRequest("POST", `/v1/subscriptions/${encodeURIComponent(id)}/pause`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Initiates resumption of a paused subscription, optionally resetting the billing cycle anchor and creating prorations. Resume is only available for subscriptions that use charge_automatically collection. If Stripe doesn't generate a resumption invoice, the subscription becomes active immediately. When a resumption invoice is generated, Stripe finalizes it immediately. If the invoice is paid or marked uncollectible, the subscription becomes active. If the invoice is manually voided, the subscription stays paused. If there is no payment attempt within 23 hours, Stripe voids the invoice and the subscription stays paused. Learn more about [resuming subscriptions](https://docs.stripe.com/docs/billing/subscriptions/pause#resume-subscriptions).
   */
  resume(id, params, options) {
    return this._makeRequest("POST", `/v1/subscriptions/${encodeURIComponent(id)}/resume`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          items: {
            kind: "object",
            fields: {
              data: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    plan: {
                      kind: "object",
                      fields: {
                        amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        }
                      }
                    },
                    price: {
                      kind: "object",
                      fields: {
                        currency_options: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              tiers: {
                                kind: "array",
                                element: {
                                  kind: "object",
                                  fields: {
                                    flat_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    },
                                    unit_amount_decimal: {
                                      kind: "nullable",
                                      inner: { kind: "decimal_string" }
                                    }
                                  }
                                }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        tiers: {
                          kind: "array",
                          element: {
                            kind: "object",
                            fields: {
                              flat_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              },
                              unit_amount_decimal: {
                                kind: "nullable",
                                inner: { kind: "decimal_string" }
                              }
                            }
                          }
                        },
                        unit_amount_decimal: {
                          kind: "nullable",
                          inner: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/SubscriptionItems.js
var SubscriptionItemResource = class extends StripeResource {
  static {
    __name(this, "SubscriptionItemResource");
  }
  /**
   * Deletes an item from the subscription. Removing a subscription item from a subscription will not cancel the subscription.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/subscription_items/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the subscription item with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/subscription_items/${encodeURIComponent(id)}`, params, options, {
      responseSchema: {
        kind: "object",
        fields: {
          plan: {
            kind: "object",
            fields: {
              amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          },
          price: {
            kind: "object",
            fields: {
              currency_options: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              unit_amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Updates the plan or quantity of an item on a current subscription.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/subscription_items/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          price_data: {
            kind: "object",
            fields: { unit_amount_decimal: { kind: "decimal_string" } }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          plan: {
            kind: "object",
            fields: {
              amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          },
          price: {
            kind: "object",
            fields: {
              currency_options: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              unit_amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Returns a list of your subscription items for a given subscription.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/subscription_items", params, options, {
      methodType: "list",
      responseSchema: {
        kind: "object",
        fields: {
          data: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                plan: {
                  kind: "object",
                  fields: {
                    amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    }
                  }
                },
                price: {
                  kind: "object",
                  fields: {
                    currency_options: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          tiers: {
                            kind: "array",
                            element: {
                              kind: "object",
                              fields: {
                                flat_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                },
                                unit_amount_decimal: {
                                  kind: "nullable",
                                  inner: { kind: "decimal_string" }
                                }
                              }
                            }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Adds a new item to an existing subscription. No existing items will be changed or replaced.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/subscription_items", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          price_data: {
            kind: "object",
            fields: { unit_amount_decimal: { kind: "decimal_string" } }
          }
        }
      },
      responseSchema: {
        kind: "object",
        fields: {
          plan: {
            kind: "object",
            fields: {
              amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              }
            }
          },
          price: {
            kind: "object",
            fields: {
              currency_options: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    tiers: {
                      kind: "array",
                      element: {
                        kind: "object",
                        fields: {
                          flat_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          },
                          unit_amount_decimal: {
                            kind: "nullable",
                            inner: { kind: "decimal_string" }
                          }
                        }
                      }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              tiers: {
                kind: "array",
                element: {
                  kind: "object",
                  fields: {
                    flat_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    },
                    unit_amount_decimal: {
                      kind: "nullable",
                      inner: { kind: "decimal_string" }
                    }
                  }
                }
              },
              unit_amount_decimal: {
                kind: "nullable",
                inner: { kind: "decimal_string" }
              }
            }
          }
        }
      }
    });
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/SubscriptionSchedules.js
var SubscriptionScheduleResource = class extends StripeResource {
  static {
    __name(this, "SubscriptionScheduleResource");
  }
  /**
   * Retrieves the list of your subscription schedules.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/subscription_schedules", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new subscription schedule object. Each customer can have up to 500 active or scheduled subscriptions.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/subscription_schedules", params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          phases: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                add_invoice_items: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      price_data: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                },
                items: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      price_data: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Retrieves the details of an existing subscription schedule. You only need to supply the unique subscription schedule identifier that was returned upon subscription schedule creation.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/subscription_schedules/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing subscription schedule.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/subscription_schedules/${encodeURIComponent(id)}`, params, options, {
      requestSchema: {
        kind: "object",
        fields: {
          phases: {
            kind: "array",
            element: {
              kind: "object",
              fields: {
                add_invoice_items: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      price_data: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                },
                items: {
                  kind: "array",
                  element: {
                    kind: "object",
                    fields: {
                      price_data: {
                        kind: "object",
                        fields: {
                          unit_amount_decimal: { kind: "decimal_string" }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    });
  }
  /**
   * Cancels a subscription schedule and its associated subscription immediately (if the subscription schedule has an active subscription). A subscription schedule can only be canceled if its status is not_started or active.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/subscription_schedules/${encodeURIComponent(id)}/cancel`, params, options);
  }
  /**
   * Releases the subscription schedule immediately, which will stop scheduling of its phases, but leave any existing subscription in place. A schedule can only be released if its status is not_started or active. If the subscription schedule is currently associated with a subscription, releasing it will remove its subscription property and set the subscription's ID to the released_subscription property.
   */
  release(id, params, options) {
    return this._makeRequest("POST", `/v1/subscription_schedules/${encodeURIComponent(id)}/release`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TaxCodes.js
var TaxCodeResource = class extends StripeResource {
  static {
    __name(this, "TaxCodeResource");
  }
  /**
   * A list of [all tax codes available](https://stripe.com/docs/tax/tax-categories) to add to Products in order to allow specific tax calculations.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/tax_codes", params, options, {
      methodType: "list"
    });
  }
  /**
   * Retrieves the details of an existing tax code. Supply the unique tax code ID and Stripe will return the corresponding tax code information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax_codes/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TaxIds.js
var TaxIdResource = class extends StripeResource {
  static {
    __name(this, "TaxIdResource");
  }
  /**
   * Deletes an existing account or customer tax_id object.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/tax_ids/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves an account or customer tax_id object.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax_ids/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of tax IDs.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/tax_ids", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new account or customer tax_id object.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tax_ids", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TaxRates.js
var TaxRateResource = class extends StripeResource {
  static {
    __name(this, "TaxRateResource");
  }
  /**
   * Returns a list of your tax rates. Tax rates are returned sorted by creation date, with the most recently created tax rates appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/tax_rates", params, options, {
      methodType: "list"
    });
  }
  /**
   * Creates a new tax rate.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tax_rates", params, options);
  }
  /**
   * Retrieves a tax rate with the given ID
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tax_rates/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates an existing tax rate.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/tax_rates/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tokens.js
var TokenResource2 = class extends StripeResource {
  static {
    __name(this, "TokenResource");
  }
  /**
   * Retrieves the token with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/tokens/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Creates a single-use token that represents a bank account's details.
   * You can use this token with any v1 API method in place of a bank account dictionary. You can only use this token once. To do so, attach it to a [connected account](https://docs.stripe.com/api#accounts) where [controller.requirement_collection](https://docs.stripe.com/api/accounts/object#account_object-controller-requirement_collection) is application, which includes Custom accounts.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/tokens", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Topups.js
var TopupResource = class extends StripeResource {
  static {
    __name(this, "TopupResource");
  }
  /**
   * Returns a list of top-ups.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/topups", params, options, {
      methodType: "list"
    });
  }
  /**
   * Top up the balance of an account
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/topups", params, options);
  }
  /**
   * Retrieves the details of a top-up that has previously been created. Supply the unique top-up ID that was returned from your previous request, and Stripe will return the corresponding top-up information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/topups/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the metadata of a top-up. Other top-up details are not editable by design.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/topups/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Cancels a top-up. Only pending top-ups can be canceled.
   */
  cancel(id, params, options) {
    return this._makeRequest("POST", `/v1/topups/${encodeURIComponent(id)}/cancel`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Transfers.js
var TransferResource = class extends StripeResource {
  static {
    __name(this, "TransferResource");
  }
  /**
   * Returns a list of existing transfers sent to connected accounts. The transfers are returned in sorted order, with the most recently created transfers appearing first.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/transfers", params, options, {
      methodType: "list"
    });
  }
  /**
   * To send funds from your Stripe account to a connected account, you create a new transfer object. Your [Stripe balance](https://docs.stripe.com/api#balance) must be able to cover the transfer amount, or you'll receive an “Insufficient Funds” error.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/transfers", params, options);
  }
  /**
   * Retrieves the details of an existing transfer. Supply the unique transfer ID from either a transfer creation request or the transfer list, and Stripe will return the corresponding transfer information.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/transfers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified transfer by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   *
   * This request accepts only metadata as an argument.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/transfers/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * You can see a list of the reversals belonging to a specific transfer. Note that the 10 most recent reversals are always available by default on the transfer object. If you need more than those 10, you can use this API method and the limit and starting_after parameters to page through additional reversals.
   */
  listReversals(id, params, options) {
    return this._makeRequest("GET", `/v1/transfers/${encodeURIComponent(id)}/reversals`, params, options, {
      methodType: "list"
    });
  }
  /**
   * When you create a new reversal, you must specify a transfer to create it on.
   *
   * When reversing transfers, you can optionally reverse part of the transfer. You can do so as many times as you wish until the entire transfer has been reversed.
   *
   * Once entirely reversed, a transfer can't be reversed again. This method will return an error when called on an already-reversed transfer, or when trying to reverse more money than is left on a transfer.
   */
  createReversal(id, params, options) {
    return this._makeRequest("POST", `/v1/transfers/${encodeURIComponent(id)}/reversals`, params, options);
  }
  /**
   * By default, you can see the 10 most recent reversals stored directly on the transfer object, but you can also retrieve details about a specific reversal stored on the transfer.
   */
  retrieveReversal(transferId, id, params, options) {
    return this._makeRequest("GET", `/v1/transfers/${encodeURIComponent(transferId)}/reversals/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the specified reversal by setting the values of the parameters passed. Any parameters not provided will be left unchanged.
   *
   * This request only accepts metadata and description as arguments.
   */
  updateReversal(transferId, id, params, options) {
    return this._makeRequest("POST", `/v1/transfers/${encodeURIComponent(transferId)}/reversals/${encodeURIComponent(id)}`, params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/WebhookEndpoints.js
var WebhookEndpointResource = class extends StripeResource {
  static {
    __name(this, "WebhookEndpointResource");
  }
  /**
   * You can also delete webhook endpoints via the [webhook endpoint management](https://dashboard.stripe.com/account/webhooks) page of the Stripe dashboard.
   */
  del(id, params, options) {
    return this._makeRequest("DELETE", `/v1/webhook_endpoints/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Retrieves the webhook endpoint with the given ID.
   */
  retrieve(id, params, options) {
    return this._makeRequest("GET", `/v1/webhook_endpoints/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Updates the webhook endpoint. You may edit the url, the list of enabled_events, and the status of your endpoint.
   */
  update(id, params, options) {
    return this._makeRequest("POST", `/v1/webhook_endpoints/${encodeURIComponent(id)}`, params, options);
  }
  /**
   * Returns a list of your webhook endpoints.
   */
  list(params, options) {
    return this._makeRequest("GET", "/v1/webhook_endpoints", params, options, {
      methodType: "list"
    });
  }
  /**
   * A webhook endpoint must have a url and a list of enabled_events. You may optionally specify the Boolean connect parameter. If set to true, then a Connect webhook endpoint that notifies the specified url about events from all connected accounts is created; otherwise an account webhook endpoint that notifies the specified url only about events from your account is created. You can also create webhook endpoints in the [webhooks settings](https://dashboard.stripe.com/account/webhooks) section of the Dashboard.
   */
  create(params, options) {
    return this._makeRequest("POST", "/v1/webhook_endpoints", params, options);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources.js
var Apps = resourceNamespace("apps", {
  Installs: InstallResource,
  Secrets: SecretResource
});
var Billing = resourceNamespace("billing", {
  Alerts: AlertResource,
  CreditBalanceSummary: CreditBalanceSummaryResource,
  CreditBalanceTransactions: CreditBalanceTransactionResource,
  CreditGrants: CreditGrantResource,
  FeedbackOptions: FeedbackOptionResource,
  MeterEventAdjustments: MeterEventAdjustmentResource,
  MeterEvents: MeterEventResource,
  Meters: MeterResource
});
var BillingPortal = resourceNamespace("billingPortal", {
  Configurations: ConfigurationResource,
  Sessions: SessionResource
});
var Checkout = resourceNamespace("checkout", {
  Sessions: SessionResource2
});
var Climate = resourceNamespace("climate", {
  Orders: OrderResource,
  Products: ProductResource,
  Suppliers: SupplierResource
});
var Entitlements = resourceNamespace("entitlements", {
  ActiveEntitlements: ActiveEntitlementResource,
  Features: FeatureResource
});
var FinancialConnections = resourceNamespace("financialConnections", {
  Accounts: AccountResource,
  Sessions: SessionResource3,
  Transactions: TransactionResource
});
var Forwarding = resourceNamespace("forwarding", {
  Requests: RequestResource
});
var Identity = resourceNamespace("identity", {
  VerificationReports: VerificationReportResource,
  VerificationSessions: VerificationSessionResource
});
var Issuing = resourceNamespace("issuing", {
  Authorizations: AuthorizationResource,
  Cardholders: CardholderResource,
  Cards: CardResource,
  Disputes: DisputeResource,
  PersonalizationDesigns: PersonalizationDesignResource,
  PhysicalBundles: PhysicalBundleResource,
  Tokens: TokenResource,
  Transactions: TransactionResource2
});
var ProductCatalog = resourceNamespace("productCatalog", {
  TrialOffers: TrialOfferResource
});
var Radar = resourceNamespace("radar", {
  EarlyFraudWarnings: EarlyFraudWarningResource,
  PaymentEvaluations: PaymentEvaluationResource,
  ValueListItems: ValueListItemResource,
  ValueLists: ValueListResource
});
var Reporting = resourceNamespace("reporting", {
  ReportRuns: ReportRunResource,
  ReportTypes: ReportTypeResource
});
var Sigma = resourceNamespace("sigma", {
  ScheduledQueryRuns: ScheduledQueryRunResource
});
var Tax = resourceNamespace("tax", {
  Associations: AssociationResource,
  Calculations: CalculationResource,
  Locations: LocationResource,
  Registrations: RegistrationResource,
  Settings: SettingResource,
  Transactions: TransactionResource3
});
var Terminal = resourceNamespace("terminal", {
  Configurations: ConfigurationResource2,
  ConnectionTokens: ConnectionTokenResource,
  Locations: LocationResource2,
  OnboardingLinks: OnboardingLinkResource,
  Readers: ReaderResource
});
var TestHelpers = resourceNamespace("testHelpers", {
  ConfirmationTokens: ConfirmationTokenResource,
  Customers: CustomerResource,
  Refunds: RefundResource,
  TestClocks: TestClockResource,
  Issuing: resourceNamespace("issuing", {
    Authorizations: AuthorizationResource2,
    Cards: CardResource2,
    PersonalizationDesigns: PersonalizationDesignResource2,
    Transactions: TransactionResource4
  }),
  Terminal: resourceNamespace("terminal", {
    Readers: ReaderResource2
  }),
  Treasury: resourceNamespace("treasury", {
    InboundTransfers: InboundTransferResource,
    OutboundPayments: OutboundPaymentResource,
    OutboundTransfers: OutboundTransferResource,
    ReceivedCredits: ReceivedCreditResource,
    ReceivedDebits: ReceivedDebitResource
  })
});
var ThreeDSecure = resourceNamespace("threeDSecure", {
  Authentications: AuthenticationResource
});
var Treasury = resourceNamespace("treasury", {
  CreditReversals: CreditReversalResource,
  DebitReversals: DebitReversalResource,
  FinancialAccounts: FinancialAccountResource,
  InboundTransfers: InboundTransferResource2,
  OutboundPayments: OutboundPaymentResource2,
  OutboundTransfers: OutboundTransferResource2,
  ReceivedCredits: ReceivedCreditResource2,
  ReceivedDebits: ReceivedDebitResource2,
  TransactionEntries: TransactionEntryResource,
  Transactions: TransactionResource5
});
var V2 = resourceNamespace("v2", {
  Billing: resourceNamespace("billing", {
    MeterEventAdjustments: MeterEventAdjustmentResource2,
    MeterEventSession: MeterEventSessionResource,
    MeterEventStream: MeterEventStreamResource,
    MeterEvents: MeterEventResource2
  }),
  Commerce: resourceNamespace("commerce", {
    ProductCatalog: resourceNamespace("productCatalog", {
      Imports: ImportResource
    })
  }),
  Core: resourceNamespace("core", {
    AccountLinks: AccountLinkResource,
    AccountTokens: AccountTokenResource,
    Accounts: AccountResource2,
    EventDestinations: EventDestinationResource,
    Events: EventResource,
    Vault: resourceNamespace("vault", {
      GbBankAccounts: GbBankAccountResource,
      UsBankAccounts: UsBankAccountResource
    })
  }),
  MoneyManagement: resourceNamespace("moneyManagement", {
    Adjustments: AdjustmentResource,
    FinancialAccounts: FinancialAccountResource2,
    FinancialAddresses: FinancialAddressResource,
    InboundTransfers: InboundTransferResource3,
    OutboundPayments: OutboundPaymentResource3,
    OutboundSetupIntents: OutboundSetupIntentResource,
    PayoutIntents: PayoutIntentResource,
    PayoutMethods: PayoutMethodResource,
    PayoutMethodsBankAccountSpec: PayoutMethodsBankAccountSpecResource,
    ReceivedCredits: ReceivedCreditResource3,
    RecipientVerifications: RecipientVerificationResource,
    TransactionEntries: TransactionEntryResource2,
    Transactions: TransactionResource6,
    TestHelpers: resourceNamespace("testHelpers", {
      FinancialAddresses: FinancialAddressResource2
    })
  }),
  TestHelpers: resourceNamespace("testHelpers", {
    MoneyManagement: MoneyManagementResource
  })
});

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/StripeEventNotificationHandler.js
var KNOWN_EVENT_TYPES = /* @__PURE__ */ new Set([
  // event-types: The beginning of the section generated from our OpenAPI spec
  "v1.account.application.authorized",
  "v1.account.application.deauthorized",
  "v1.account.external_account.created",
  "v1.account.external_account.deleted",
  "v1.account.external_account.updated",
  "v1.account.updated",
  "v1.application_fee.created",
  "v1.application_fee.refund.updated",
  "v1.application_fee.refunded",
  "v1.balance.available",
  "v1.balance_settings.updated",
  "v1.billing.alert.triggered",
  "v1.billing.credit_balance_transaction.created",
  "v1.billing.credit_grant.created",
  "v1.billing.credit_grant.updated",
  "v1.billing.meter.created",
  "v1.billing.meter.deactivated",
  "v1.billing.meter.error_report_triggered",
  "v1.billing.meter.no_meter_found",
  "v1.billing.meter.reactivated",
  "v1.billing.meter.updated",
  "v1.billing_portal.configuration.created",
  "v1.billing_portal.configuration.updated",
  "v1.billing_portal.session.created",
  "v1.capability.updated",
  "v1.cash_balance.funds_available",
  "v1.charge.captured",
  "v1.charge.dispute.closed",
  "v1.charge.dispute.created",
  "v1.charge.dispute.funds_reinstated",
  "v1.charge.dispute.funds_withdrawn",
  "v1.charge.dispute.updated",
  "v1.charge.expired",
  "v1.charge.failed",
  "v1.charge.pending",
  "v1.charge.refund.updated",
  "v1.charge.refunded",
  "v1.charge.succeeded",
  "v1.charge.updated",
  "v1.checkout.session.async_payment_failed",
  "v1.checkout.session.async_payment_succeeded",
  "v1.checkout.session.completed",
  "v1.checkout.session.expired",
  "v1.climate.order.canceled",
  "v1.climate.order.created",
  "v1.climate.order.delayed",
  "v1.climate.order.delivered",
  "v1.climate.order.product_substituted",
  "v1.climate.product.created",
  "v1.climate.product.pricing_updated",
  "v1.coupon.created",
  "v1.coupon.deleted",
  "v1.coupon.updated",
  "v1.credit_note.created",
  "v1.credit_note.updated",
  "v1.credit_note.voided",
  "v1.customer.created",
  "v1.customer.deleted",
  "v1.customer.discount.created",
  "v1.customer.discount.deleted",
  "v1.customer.discount.source_changed",
  "v1.customer.discount.updated",
  "v1.customer.subscription.active",
  "v1.customer.subscription.cancel_at_changed",
  "v1.customer.subscription.created",
  "v1.customer.subscription.default_payment_method_changed",
  "v1.customer.subscription.deleted",
  "v1.customer.subscription.incomplete",
  "v1.customer.subscription.incomplete_expired",
  "v1.customer.subscription.item_added",
  "v1.customer.subscription.item_price_changed",
  "v1.customer.subscription.item_quantity_changed",
  "v1.customer.subscription.item_removed",
  "v1.customer.subscription.item_tax_rates_changed",
  "v1.customer.subscription.past_due",
  "v1.customer.subscription.paused",
  "v1.customer.subscription.pending_update_applied",
  "v1.customer.subscription.pending_update_expired",
  "v1.customer.subscription.resumed",
  "v1.customer.subscription.trial_will_end",
  "v1.customer.subscription.trialing",
  "v1.customer.subscription.unpaid",
  "v1.customer.subscription.updated",
  "v1.customer.tax_id.created",
  "v1.customer.tax_id.deleted",
  "v1.customer.tax_id.updated",
  "v1.customer.updated",
  "v1.customer_cash_balance_transaction.created",
  "v1.entitlements.active_entitlement_summary.entitlement_added",
  "v1.entitlements.active_entitlement_summary.entitlement_removed",
  "v1.entitlements.active_entitlement_summary.updated",
  "v1.file.created",
  "v1.financial_connections.account.account_numbers_updated",
  "v1.financial_connections.account.balance_refresh_failed",
  "v1.financial_connections.account.balance_refresh_succeeded",
  "v1.financial_connections.account.created",
  "v1.financial_connections.account.deactivated",
  "v1.financial_connections.account.disconnected",
  "v1.financial_connections.account.expected_deactivation_date_updated",
  "v1.financial_connections.account.inferred_balances_refresh_failed",
  "v1.financial_connections.account.inferred_balances_refresh_succeeded",
  "v1.financial_connections.account.ownership_refresh_failed",
  "v1.financial_connections.account.ownership_refresh_succeeded",
  "v1.financial_connections.account.reactivated",
  "v1.financial_connections.account.refreshed_balance",
  "v1.financial_connections.account.refreshed_ownership",
  "v1.financial_connections.account.refreshed_transactions",
  "v1.financial_connections.account.risk_intelligence_refresh_failed",
  "v1.financial_connections.account.risk_intelligence_refresh_succeeded",
  "v1.financial_connections.account.supported_payment_method_types_updated",
  "v1.financial_connections.account.transactions_refresh_failed",
  "v1.financial_connections.account.transactions_refresh_succeeded",
  "v1.financial_connections.account.upcoming_account_number_expiry",
  "v1.financial_connections.account.upcoming_deactivation",
  "v1.identity.verification_session.canceled",
  "v1.identity.verification_session.created",
  "v1.identity.verification_session.processing",
  "v1.identity.verification_session.redacted",
  "v1.identity.verification_session.requires_input",
  "v1.identity.verification_session.verified",
  "v1.invoice.created",
  "v1.invoice.deleted",
  "v1.invoice.discount_added",
  "v1.invoice.discount_removed",
  "v1.invoice.finalization_failed",
  "v1.invoice.finalized",
  "v1.invoice.line_item_added",
  "v1.invoice.line_item_pricing_changed",
  "v1.invoice.line_item_quantity_changed",
  "v1.invoice.line_item_removed",
  "v1.invoice.marked_uncollectible",
  "v1.invoice.overdue",
  "v1.invoice.overpaid",
  "v1.invoice.paid",
  "v1.invoice.payment_action_required",
  "v1.invoice.payment_attempt_required",
  "v1.invoice.payment_failed",
  "v1.invoice.payment_succeeded",
  "v1.invoice.sent",
  "v1.invoice.upcoming",
  "v1.invoice.updated",
  "v1.invoice.voided",
  "v1.invoice.will_be_due",
  "v1.invoice_payment.canceled",
  "v1.invoice_payment.open",
  "v1.invoice_payment.paid",
  "v1.invoiceitem.amount_changed",
  "v1.invoiceitem.created",
  "v1.invoiceitem.deleted",
  "v1.invoiceitem.discount_added",
  "v1.invoiceitem.discount_removed",
  "v1.issuing_authorization.created",
  "v1.issuing_authorization.request",
  "v1.issuing_authorization.updated",
  "v1.issuing_card.created",
  "v1.issuing_card.updated",
  "v1.issuing_cardholder.created",
  "v1.issuing_cardholder.updated",
  "v1.issuing_dispute.closed",
  "v1.issuing_dispute.created",
  "v1.issuing_dispute.funds_reinstated",
  "v1.issuing_dispute.funds_rescinded",
  "v1.issuing_dispute.submitted",
  "v1.issuing_dispute.updated",
  "v1.issuing_personalization_design.activated",
  "v1.issuing_personalization_design.deactivated",
  "v1.issuing_personalization_design.rejected",
  "v1.issuing_personalization_design.updated",
  "v1.issuing_token.created",
  "v1.issuing_token.updated",
  "v1.issuing_transaction.created",
  "v1.issuing_transaction.purchase_details_receipt_updated",
  "v1.issuing_transaction.updated",
  "v1.mandate.updated",
  "v1.payment_intent.amount_capturable_updated",
  "v1.payment_intent.canceled",
  "v1.payment_intent.created",
  "v1.payment_intent.partially_funded",
  "v1.payment_intent.payment_failed",
  "v1.payment_intent.processing",
  "v1.payment_intent.requires_action",
  "v1.payment_intent.succeeded",
  "v1.payment_link.created",
  "v1.payment_link.updated",
  "v1.payment_method.attached",
  "v1.payment_method.automatically_updated",
  "v1.payment_method.detached",
  "v1.payment_method.updated",
  "v1.payout.canceled",
  "v1.payout.created",
  "v1.payout.failed",
  "v1.payout.paid",
  "v1.payout.reconciliation_completed",
  "v1.payout.updated",
  "v1.person.created",
  "v1.person.deleted",
  "v1.person.updated",
  "v1.plan.created",
  "v1.plan.deleted",
  "v1.plan.updated",
  "v1.price.activated",
  "v1.price.created",
  "v1.price.deactivated",
  "v1.price.deleted",
  "v1.price.lookup_key_changed",
  "v1.price.tax_behavior_changed",
  "v1.price.updated",
  "v1.product.activated",
  "v1.product.created",
  "v1.product.deactivated",
  "v1.product.default_price_changed",
  "v1.product.deleted",
  "v1.product.tax_code_changed",
  "v1.product.updated",
  "v1.promotion_code.created",
  "v1.promotion_code.fully_redeemed",
  "v1.promotion_code.updated",
  "v1.quote.accepted",
  "v1.quote.canceled",
  "v1.quote.created",
  "v1.quote.finalized",
  "v1.radar.early_fraud_warning.created",
  "v1.radar.early_fraud_warning.updated",
  "v1.refund.created",
  "v1.refund.failed",
  "v1.refund.updated",
  "v1.review.closed",
  "v1.review.opened",
  "v1.setup_intent.canceled",
  "v1.setup_intent.created",
  "v1.setup_intent.requires_action",
  "v1.setup_intent.setup_failed",
  "v1.setup_intent.succeeded",
  "v1.sigma.scheduled_query_run.created",
  "v1.source.canceled",
  "v1.source.chargeable",
  "v1.source.failed",
  "v1.source.refund_attributes_required",
  "v1.subscription_schedule.aborted",
  "v1.subscription_schedule.canceled",
  "v1.subscription_schedule.completed",
  "v1.subscription_schedule.created",
  "v1.subscription_schedule.expiring",
  "v1.subscription_schedule.phase_added",
  "v1.subscription_schedule.phase_default_tax_rates_changed",
  "v1.subscription_schedule.phase_end_date_changed",
  "v1.subscription_schedule.phase_removed",
  "v1.subscription_schedule.phase_trial_end_changed",
  "v1.subscription_schedule.released",
  "v1.subscription_schedule.updated",
  "v1.tax.settings.updated",
  "v1.tax_rate.created",
  "v1.tax_rate.updated",
  "v1.terminal.reader.action_failed",
  "v1.terminal.reader.action_succeeded",
  "v1.terminal.reader.action_updated",
  "v1.test_helpers.test_clock.advancing",
  "v1.test_helpers.test_clock.created",
  "v1.test_helpers.test_clock.deleted",
  "v1.test_helpers.test_clock.internal_failure",
  "v1.test_helpers.test_clock.ready",
  "v1.topup.canceled",
  "v1.topup.created",
  "v1.topup.failed",
  "v1.topup.reversed",
  "v1.topup.succeeded",
  "v1.transfer.created",
  "v1.transfer.reversed",
  "v1.transfer.updated",
  "v2.commerce.product_catalog.imports.failed",
  "v2.commerce.product_catalog.imports.processing",
  "v2.commerce.product_catalog.imports.succeeded",
  "v2.commerce.product_catalog.imports.succeeded_with_errors",
  "v2.core.account.closed",
  "v2.core.account.created",
  "v2.core.account.updated",
  "v2.core.account[configuration.customer].capability_status_updated",
  "v2.core.account[configuration.customer].updated",
  "v2.core.account[configuration.merchant].capability_status_updated",
  "v2.core.account[configuration.merchant].updated",
  "v2.core.account[configuration.recipient].capability_status_updated",
  "v2.core.account[configuration.recipient].updated",
  "v2.core.account[defaults].updated",
  "v2.core.account[future_requirements].updated",
  "v2.core.account[identity].updated",
  "v2.core.account[requirements].updated",
  "v2.core.account_link.returned",
  "v2.core.account_person.created",
  "v2.core.account_person.deleted",
  "v2.core.account_person.updated",
  "v2.core.event_destination.ping",
  "v2.money_management.adjustment.created",
  "v2.money_management.financial_account.created",
  "v2.money_management.financial_account.updated",
  "v2.money_management.financial_address.activated",
  "v2.money_management.financial_address.failed",
  "v2.money_management.inbound_transfer.available",
  "v2.money_management.inbound_transfer.bank_debit_failed",
  "v2.money_management.inbound_transfer.bank_debit_processing",
  "v2.money_management.inbound_transfer.bank_debit_queued",
  "v2.money_management.inbound_transfer.bank_debit_returned",
  "v2.money_management.inbound_transfer.bank_debit_succeeded",
  "v2.money_management.outbound_payment.canceled",
  "v2.money_management.outbound_payment.created",
  "v2.money_management.outbound_payment.failed",
  "v2.money_management.outbound_payment.posted",
  "v2.money_management.outbound_payment.returned",
  "v2.money_management.outbound_payment.under_review",
  "v2.money_management.outbound_payment.updated",
  "v2.money_management.payout_intent.canceled",
  "v2.money_management.payout_intent.created",
  "v2.money_management.payout_intent.pending",
  "v2.money_management.payout_intent.posted",
  "v2.money_management.payout_intent.processing",
  "v2.money_management.payout_intent.requires_action",
  "v2.money_management.payout_intent.updated",
  "v2.money_management.payout_method.created",
  "v2.money_management.payout_method.updated",
  "v2.money_management.received_credit.available",
  "v2.money_management.received_credit.failed",
  "v2.money_management.received_credit.returned",
  "v2.money_management.received_credit.succeeded",
  "v2.money_management.recipient_verification.created",
  "v2.money_management.recipient_verification.updated",
  "v2.money_management.transaction.created",
  "v2.money_management.transaction.updated"
  // event-types: The end of the section generated from our OpenAPI spec
]);
var BaseEventNotificationHandler = class {
  static {
    __name(this, "BaseEventNotificationHandler");
  }
  // the body is empty but the parameter properties are not, so the lint is ignorable
  // eslint-disable-next-line no-useless-constructor
  constructor(client, fallbackCallback) {
    this.client = client;
    this.fallbackCallback = fallbackCallback;
    this.registeredHandlers = {};
    this.preHandleCallback = null;
    this.hasHandledEvent = false;
  }
  on(type, callback) {
    this.assertCanRegister();
    if (this.registeredHandlers[type]) {
      throw new Error(`Callback for event type "${type}" is already registered.`);
    }
    this.registeredHandlers[type] = callback;
    return this;
  }
  /**
   * Callbacks are expected to be registered once on startup, so registering
   * anything after handling has begun indicates a bug.
   */
  assertCanRegister() {
    if (this.hasHandledEvent) {
      throw new Error("Cannot register new callbacks after an event has been handled. This is indicative of a bug.");
    }
  }
  /**
   * Registers a function that will be run before any event-specific callbacks. A useful place to store event-agnostic logic, such as logging or checking for [duplicate event deliveries](https://docs.stripe.com/webhooks#handle-duplicate-events).
   *
   * Returning `true` causes handling to continue as normal; returning `false` returns from `.handle()` immediately, so neither the registered callback nor the fallback callback are called.
   */
  preHandle(callback) {
    this.assertCanRegister();
    if (this.preHandleCallback) {
      throw new Error("A preHandle callback is already registered");
    }
    this.preHandleCallback = callback;
    return this;
  }
  registeredEventTypes() {
    const keys = Object.keys(this.registeredHandlers);
    keys.sort();
    return keys;
  }
  async dispatchEvent(event) {
    const eventClient = this.client.withStripeContext(event.context);
    if (this.preHandleCallback && !await this.preHandleCallback(event, eventClient)) {
      return;
    }
    const handler = this.registeredHandlers[event.type];
    if (handler) {
      return await handler(event, eventClient);
    } else {
      return await this.fallbackCallback(event, eventClient, {
        isKnownEventType: KNOWN_EVENT_TYPES.has(event.type)
      });
    }
  }
};
var StripeEventNotificationHandler = class extends BaseEventNotificationHandler {
  static {
    __name(this, "StripeEventNotificationHandler");
  }
  constructor(client, webhookSecret, fallbackCallback) {
    super(client, fallbackCallback);
    this.webhookSecret = webhookSecret;
    if (isBlankWebhookSecret(webhookSecret)) {
      throw new Error("webhookSecret must be a non-empty string");
    }
  }
  static withoutVerification(client, fallbackCallback) {
    return new StripeEventNotificationHandlerWithoutVerification(client, fallbackCallback);
  }
  async handle(rawBody, signature) {
    this.hasHandledEvent = true;
    return await this.dispatchEvent(await this.client.parseEventNotificationAsync(rawBody, signature, this.webhookSecret));
  }
};
var StripeEventNotificationHandlerWithoutVerification = class extends BaseEventNotificationHandler {
  static {
    __name(this, "StripeEventNotificationHandlerWithoutVerification");
  }
  async handle(rawBody) {
    this.hasHandledEvent = true;
    return await this.dispatchEvent(this.client.parseEventNotificationWithoutVerification(rawBody));
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Apps/index.js
var Apps2 = class {
  static {
    __name(this, "Apps");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.installs = new InstallResource(stripe);
    this.secrets = new SecretResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Billing/index.js
var Billing2 = class {
  static {
    __name(this, "Billing");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.alerts = new AlertResource(stripe);
    this.creditBalanceSummaries = new CreditBalanceSummaryResource(stripe);
    this.creditBalanceTransactions = new CreditBalanceTransactionResource(stripe);
    this.creditGrants = new CreditGrantResource(stripe);
    this.feedbackOptions = new FeedbackOptionResource(stripe);
    this.meters = new MeterResource(stripe);
    this.meterEvents = new MeterEventResource(stripe);
    this.meterEventAdjustments = new MeterEventAdjustmentResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/BillingPortal/index.js
var BillingPortal2 = class {
  static {
    __name(this, "BillingPortal");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.configurations = new ConfigurationResource(stripe);
    this.sessions = new SessionResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Checkout/index.js
var Checkout2 = class {
  static {
    __name(this, "Checkout");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.sessions = new SessionResource2(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Climate/index.js
var Climate2 = class {
  static {
    __name(this, "Climate");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.orders = new OrderResource(stripe);
    this.products = new ProductResource(stripe);
    this.suppliers = new SupplierResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Entitlements/index.js
var Entitlements2 = class {
  static {
    __name(this, "Entitlements");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.activeEntitlements = new ActiveEntitlementResource(stripe);
    this.features = new FeatureResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/FinancialConnections/index.js
var FinancialConnections2 = class {
  static {
    __name(this, "FinancialConnections");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.accounts = new AccountResource(stripe);
    this.sessions = new SessionResource3(stripe);
    this.transactions = new TransactionResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Forwarding/index.js
var Forwarding2 = class {
  static {
    __name(this, "Forwarding");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.requests = new RequestResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Identity/index.js
var Identity2 = class {
  static {
    __name(this, "Identity");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.verificationReports = new VerificationReportResource(stripe);
    this.verificationSessions = new VerificationSessionResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Issuing/index.js
var Issuing2 = class {
  static {
    __name(this, "Issuing");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.authorizations = new AuthorizationResource(stripe);
    this.cards = new CardResource(stripe);
    this.cardholders = new CardholderResource(stripe);
    this.disputes = new DisputeResource(stripe);
    this.personalizationDesigns = new PersonalizationDesignResource(stripe);
    this.physicalBundles = new PhysicalBundleResource(stripe);
    this.tokens = new TokenResource(stripe);
    this.transactions = new TransactionResource2(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ProductCatalog/index.js
var ProductCatalog2 = class {
  static {
    __name(this, "ProductCatalog");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.trialOffers = new TrialOfferResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Radar/index.js
var Radar2 = class {
  static {
    __name(this, "Radar");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.earlyFraudWarnings = new EarlyFraudWarningResource(stripe);
    this.paymentEvaluations = new PaymentEvaluationResource(stripe);
    this.valueLists = new ValueListResource(stripe);
    this.valueListItems = new ValueListItemResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Reporting/index.js
var Reporting2 = class {
  static {
    __name(this, "Reporting");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.reportRuns = new ReportRunResource(stripe);
    this.reportTypes = new ReportTypeResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Sigma/index.js
var Sigma2 = class {
  static {
    __name(this, "Sigma");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.scheduledQueryRuns = new ScheduledQueryRunResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Tax/index.js
var Tax2 = class {
  static {
    __name(this, "Tax");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.associations = new AssociationResource(stripe);
    this.calculations = new CalculationResource(stripe);
    this.locations = new LocationResource(stripe);
    this.registrations = new RegistrationResource(stripe);
    this.settings = new SettingResource(stripe);
    this.transactions = new TransactionResource3(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Terminal/index.js
var Terminal2 = class {
  static {
    __name(this, "Terminal");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.configurations = new ConfigurationResource2(stripe);
    this.connectionTokens = new ConnectionTokenResource(stripe);
    this.locations = new LocationResource2(stripe);
    this.onboardingLinks = new OnboardingLinkResource(stripe);
    this.readers = new ReaderResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Issuing/index.js
var Issuing3 = class {
  static {
    __name(this, "Issuing");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.authorizations = new AuthorizationResource2(stripe);
    this.cards = new CardResource2(stripe);
    this.personalizationDesigns = new PersonalizationDesignResource2(stripe);
    this.transactions = new TransactionResource4(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Terminal/index.js
var Terminal3 = class {
  static {
    __name(this, "Terminal");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.readers = new ReaderResource2(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/Treasury/index.js
var Treasury2 = class {
  static {
    __name(this, "Treasury");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.inboundTransfers = new InboundTransferResource(stripe);
    this.outboundPayments = new OutboundPaymentResource(stripe);
    this.outboundTransfers = new OutboundTransferResource(stripe);
    this.receivedCredits = new ReceivedCreditResource(stripe);
    this.receivedDebits = new ReceivedDebitResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/TestHelpers/index.js
var TestHelpers2 = class {
  static {
    __name(this, "TestHelpers");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.confirmationTokens = new ConfirmationTokenResource(stripe);
    this.customers = new CustomerResource(stripe);
    this.refunds = new RefundResource(stripe);
    this.testClocks = new TestClockResource(stripe);
    this.issuing = new Issuing3(stripe);
    this.terminal = new Terminal3(stripe);
    this.treasury = new Treasury2(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/ThreeDSecure/index.js
var ThreeDSecure2 = class {
  static {
    __name(this, "ThreeDSecure");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.authentications = new AuthenticationResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/Treasury/index.js
var Treasury3 = class {
  static {
    __name(this, "Treasury");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.creditReversals = new CreditReversalResource(stripe);
    this.debitReversals = new DebitReversalResource(stripe);
    this.financialAccounts = new FinancialAccountResource(stripe);
    this.inboundTransfers = new InboundTransferResource2(stripe);
    this.outboundPayments = new OutboundPaymentResource2(stripe);
    this.outboundTransfers = new OutboundTransferResource2(stripe);
    this.receivedCredits = new ReceivedCreditResource2(stripe);
    this.receivedDebits = new ReceivedDebitResource2(stripe);
    this.transactions = new TransactionResource5(stripe);
    this.transactionEntries = new TransactionEntryResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Billing/index.js
var Billing3 = class {
  static {
    __name(this, "Billing");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.meterEvents = new MeterEventResource2(stripe);
    this.meterEventAdjustments = new MeterEventAdjustmentResource2(stripe);
    this.meterEventSession = new MeterEventSessionResource(stripe);
    this.meterEventStream = new MeterEventStreamResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Commerce/ProductCatalog/index.js
var ProductCatalog3 = class {
  static {
    __name(this, "ProductCatalog");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.imports = new ImportResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Commerce/index.js
var Commerce = class {
  static {
    __name(this, "Commerce");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.productCatalog = new ProductCatalog3(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/Vault/index.js
var Vault = class {
  static {
    __name(this, "Vault");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.gbBankAccounts = new GbBankAccountResource(stripe);
    this.usBankAccounts = new UsBankAccountResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/Core/index.js
var Core = class {
  static {
    __name(this, "Core");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.accounts = new AccountResource2(stripe);
    this.accountLinks = new AccountLinkResource(stripe);
    this.accountTokens = new AccountTokenResource(stripe);
    this.events = new EventResource(stripe);
    this.eventDestinations = new EventDestinationResource(stripe);
    this.vault = new Vault(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/TestHelpers/index.js
var TestHelpers3 = class {
  static {
    __name(this, "TestHelpers");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.financialAddresses = new FinancialAddressResource2(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/MoneyManagement/index.js
var MoneyManagement = class {
  static {
    __name(this, "MoneyManagement");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.adjustments = new AdjustmentResource(stripe);
    this.financialAccounts = new FinancialAccountResource2(stripe);
    this.financialAddresses = new FinancialAddressResource(stripe);
    this.inboundTransfers = new InboundTransferResource3(stripe);
    this.outboundPayments = new OutboundPaymentResource3(stripe);
    this.outboundSetupIntents = new OutboundSetupIntentResource(stripe);
    this.payoutIntents = new PayoutIntentResource(stripe);
    this.payoutMethods = new PayoutMethodResource(stripe);
    this.payoutMethodsBankAccountSpecs = new PayoutMethodsBankAccountSpecResource(stripe);
    this.receivedCredits = new ReceivedCreditResource3(stripe);
    this.recipientVerifications = new RecipientVerificationResource(stripe);
    this.transactions = new TransactionResource6(stripe);
    this.transactionEntries = new TransactionEntryResource2(stripe);
    this.testHelpers = new TestHelpers3(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/TestHelpers/index.js
var TestHelpers4 = class {
  static {
    __name(this, "TestHelpers");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.moneyManagements = new MoneyManagementResource(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/resources/V2/index.js
var V22 = class {
  static {
    __name(this, "V2");
  }
  constructor(stripe) {
    this.stripe = stripe;
    this.billing = new Billing3(stripe);
    this.commerce = new Commerce(stripe);
    this.core = new Core(stripe);
    this.moneyManagement = new MoneyManagement(stripe);
    this.testHelpers = new TestHelpers4(stripe);
  }
};

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/stripe.core.js
var DEFAULT_HOST = "api.stripe.com";
var DEFAULT_PORT = "443";
var DEFAULT_BASE_PATH = "/v1/";
var DEFAULT_API_VERSION = ApiVersion;
var DEFAULT_TIMEOUT = 8e4;
var MAX_NETWORK_RETRY_DELAY_SEC = 5;
var INITIAL_NETWORK_RETRY_DELAY_SEC = 0.5;
var APP_INFO_PROPERTIES = [
  "name",
  "version",
  "url",
  "partner_id"
];
var ALLOWED_CONFIG_PROPERTIES = [
  "authenticator",
  "apiVersion",
  "typescript",
  "maxNetworkRetries",
  "httpAgent",
  "httpClient",
  "timeout",
  "host",
  "port",
  "protocol",
  "telemetry",
  "emitEventBodies",
  "appInfo",
  "stripeAccount",
  "stripeContext"
];
var defaultRequestSenderFactory = /* @__PURE__ */ __name((stripe) => new RequestSender(stripe, StripeResource.MAX_BUFFERED_REQUEST_METRICS), "defaultRequestSenderFactory");
var Stripe = class _Stripe {
  static {
    __name(this, "Stripe");
  }
  static initialize(platformFunctions, requestSenderFactory = defaultRequestSenderFactory) {
    _Stripe._platformFunctions = platformFunctions;
    _Stripe._requestSenderFactory = requestSenderFactory;
    _Stripe.webhooks = createWebhooks(platformFunctions);
    _Stripe.createNodeHttpClient = platformFunctions.createNodeHttpClient;
    _Stripe.createFetchHttpClient = platformFunctions.createFetchHttpClient;
    _Stripe.createNodeCryptoProvider = platformFunctions.createNodeCryptoProvider;
    _Stripe.createSubtleCryptoProvider = platformFunctions.createSubtleCryptoProvider;
    const env = platformFunctions.getEnv();
    const runtimeVersion = platformFunctions.getRuntimeVersion();
    if (env?.CLAUDECODE || env?.CLAUDE_CODE_CHILD_SESSION) {
      try {
        platformFunctions.writeStderr('<claude-code-hint v="1" type="plugin" value="stripe@claude-plugins-official" />\n');
      } catch {
      }
    }
    _Stripe.aiAgent = env ? detectAIAgent(env) : "";
    _Stripe.AI_AGENT = _Stripe.aiAgent;
    _Stripe.USER_AGENT = {
      bindings_version: _Stripe.PACKAGE_VERSION,
      lang: "node",
      typescript: false,
      ...runtimeVersion ? { lang_version: runtimeVersion } : {},
      ..._Stripe.aiAgent ? { ai_agent: _Stripe.aiAgent } : {}
    };
  }
  constructor(key, config = {}, constructorOptions) {
    this._authenticator = null;
    const props = this._getPropsFromConfig(config);
    this._platformFunctions = _Stripe._platformFunctions;
    Object.defineProperty(this, "_emitter", {
      value: constructorOptions?.emitter ?? this._platformFunctions.createEmitter(),
      enumerable: false,
      configurable: false,
      writable: false
    });
    this.VERSION = _Stripe.PACKAGE_VERSION;
    this.on = this._emitter.on.bind(this._emitter);
    this.once = this._emitter.once.bind(this._emitter);
    this.off = this._emitter.removeListener.bind(this._emitter);
    const agent2 = props.httpAgent || null;
    this._api = {
      host: props.host || DEFAULT_HOST,
      port: props.port || DEFAULT_PORT,
      protocol: props.protocol || "https",
      basePath: DEFAULT_BASE_PATH,
      version: props.apiVersion || DEFAULT_API_VERSION,
      timeout: validateInteger("timeout", props.timeout, DEFAULT_TIMEOUT),
      maxNetworkRetries: validateInteger("maxNetworkRetries", props.maxNetworkRetries, this._platformFunctions.getDefaultMaxNetworkRetries()),
      agent: agent2,
      httpClient: props.httpClient || (agent2 ? this._platformFunctions.createNodeHttpClient(agent2) : this._platformFunctions.createDefaultHttpClient()),
      dev: false,
      stripeAccount: props.stripeAccount || null,
      stripeContext: props.stripeContext || null
    };
    const typescript = props.typescript || false;
    if (typescript !== _Stripe.USER_AGENT.typescript) {
      _Stripe.USER_AGENT.typescript = typescript;
    }
    if (props.appInfo) {
      this._setAppInfo(props.appInfo);
    }
    this._setAuthenticator(key, props.authenticator || null);
    this.errors = Error_exports;
    this.Decimal = Decimal;
    this.webhooks = _Stripe.webhooks;
    this._prevRequestMetrics = constructorOptions?.prevRequestMetrics ?? [];
    this._enableTelemetry = props.telemetry !== false;
    this._emitEventBodies = props.emitEventBodies === true;
    this._requestSender = _Stripe._requestSenderFactory(this);
    this.accountLinks = new AccountLinkResource2(this);
    this.accountSessions = new AccountSessionResource(this);
    this.accounts = new AccountResource3(this);
    this.applePayDomains = new ApplePayDomainResource(this);
    this.applicationFees = new ApplicationFeeResource(this);
    this.balance = new BalanceResource(this);
    this.balanceSettings = new BalanceSettingResource(this);
    this.balanceTransactions = new BalanceTransactionResource(this);
    this.charges = new ChargeResource(this);
    this.confirmationTokens = new ConfirmationTokenResource2(this);
    this.countrySpecs = new CountrySpecResource(this);
    this.coupons = new CouponResource(this);
    this.creditNotes = new CreditNoteResource(this);
    this.customerSessions = new CustomerSessionResource(this);
    this.customers = new CustomerResource2(this);
    this.disputes = new DisputeResource2(this);
    this.ephemeralKeys = new EphemeralKeyResource(this);
    this.events = new EventResource2(this);
    this.exchangeRates = new ExchangeRateResource(this);
    this.fileLinks = new FileLinkResource(this);
    this.files = new FileResource(this);
    this.invoiceItems = new InvoiceItemResource(this);
    this.invoicePayments = new InvoicePaymentResource(this);
    this.invoiceRenderingTemplates = new InvoiceRenderingTemplateResource(this);
    this.invoices = new InvoiceResource(this);
    this.mandates = new MandateResource(this);
    this.paymentAttemptRecords = new PaymentAttemptRecordResource(this);
    this.paymentIntents = new PaymentIntentResource(this);
    this.paymentLinks = new PaymentLinkResource(this);
    this.paymentMethodConfigurations = new PaymentMethodConfigurationResource(this);
    this.paymentMethodDomains = new PaymentMethodDomainResource(this);
    this.paymentMethods = new PaymentMethodResource(this);
    this.paymentRecords = new PaymentRecordResource(this);
    this.payouts = new PayoutResource(this);
    this.plans = new PlanResource(this);
    this.prices = new PriceResource(this);
    this.products = new ProductResource2(this);
    this.promotionCodes = new PromotionCodeResource(this);
    this.quotes = new QuoteResource(this);
    this.refunds = new RefundResource2(this);
    this.reviews = new ReviewResource(this);
    this.setupAttempts = new SetupAttemptResource(this);
    this.setupIntents = new SetupIntentResource(this);
    this.shippingRates = new ShippingRateResource(this);
    this.sources = new SourceResource(this);
    this.subscriptionItems = new SubscriptionItemResource(this);
    this.subscriptionSchedules = new SubscriptionScheduleResource(this);
    this.subscriptions = new SubscriptionResource(this);
    this.taxCodes = new TaxCodeResource(this);
    this.taxIds = new TaxIdResource(this);
    this.taxRates = new TaxRateResource(this);
    this.tokens = new TokenResource2(this);
    this.topups = new TopupResource(this);
    this.transfers = new TransferResource(this);
    this.webhookEndpoints = new WebhookEndpointResource(this);
    this.apps = new Apps2(this);
    this.billing = new Billing2(this);
    this.billingPortal = new BillingPortal2(this);
    this.checkout = new Checkout2(this);
    this.climate = new Climate2(this);
    this.entitlements = new Entitlements2(this);
    this.financialConnections = new FinancialConnections2(this);
    this.forwarding = new Forwarding2(this);
    this.identity = new Identity2(this);
    this.issuing = new Issuing2(this);
    this.productCatalog = new ProductCatalog2(this);
    this.radar = new Radar2(this);
    this.reporting = new Reporting2(this);
    this.sigma = new Sigma2(this);
    this.tax = new Tax2(this);
    this.terminal = new Terminal2(this);
    this.testHelpers = new TestHelpers2(this);
    this.threeDSecure = new ThreeDSecure2(this);
    this.treasury = new Treasury3(this);
    this.v2 = new V22(this);
    this.account = this.accounts;
    this.oauth = new OAuthResource(this);
  }
  /**
   * Allows for sending "raw" requests to the Stripe API, which can be used for
   * testing new API endpoints or performing requests that the library does
   * not support yet.
   *
   * @param method - HTTP request method, 'GET', 'POST', or 'DELETE'
   * @param path - The path of the request, e.g. '/v1/beta_endpoint'
   * @param params - The parameters to include in the request body.
   * @param options - Additional request options.
   */
  rawRequest(method, path, params, options) {
    return this._requestSender._rawRequest(method, path, params, options);
  }
  /**
   * @private
   */
  _setAuthenticator(key, authenticator) {
    if (!key && !authenticator) {
      authenticator = this._platformFunctions.createDefaultAuthenticator();
    }
    if (key && authenticator) {
      throw new Error("Can't specify both apiKey and authenticator");
    }
    if (!key && !authenticator) {
      throw new Error("Neither apiKey nor config.authenticator provided");
    }
    this._authenticator = key ? createApiKeyAuthenticator(key) : authenticator;
  }
  /**
   * @private
   * This may be removed in the future.
   */
  _setAppInfo(info) {
    if (info && typeof info !== "object") {
      throw new Error("AppInfo must be an object.");
    }
    if (info && !info.name) {
      throw new Error("AppInfo.name is required");
    }
    info = info || {};
    this._appInfo = APP_INFO_PROPERTIES.reduce((accum, prop) => {
      if (typeof info[prop] == "string") {
        accum = accum || {};
        accum[prop] = info[prop];
      }
      return accum;
    }, {});
  }
  setClientId(clientId) {
    this._clientId = clientId;
  }
  getClientId() {
    return this._clientId;
  }
  /**
   * @private
   * Please open or upvote an issue at github.com/stripe/stripe-node
   * if you use this, detailing your use-case.
   *
   * It may be deprecated and removed in the future.
   */
  getConstant(c) {
    switch (c) {
      case "DEFAULT_HOST":
        return DEFAULT_HOST;
      case "DEFAULT_PORT":
        return DEFAULT_PORT;
      case "DEFAULT_BASE_PATH":
        return DEFAULT_BASE_PATH;
      case "DEFAULT_API_VERSION":
        return DEFAULT_API_VERSION;
      case "DEFAULT_TIMEOUT":
        return DEFAULT_TIMEOUT;
      case "MAX_NETWORK_RETRY_DELAY_SEC":
        return MAX_NETWORK_RETRY_DELAY_SEC;
      case "INITIAL_NETWORK_RETRY_DELAY_SEC":
        return INITIAL_NETWORK_RETRY_DELAY_SEC;
    }
    return _Stripe[c];
  }
  resolveBaseAddress(apiBase) {
    const instanceHost = this.getApiField("host");
    if (instanceHost !== DEFAULT_HOST) {
      return instanceHost;
    }
    return DEFAULT_BASE_ADDRESSES[apiBase];
  }
  getMaxNetworkRetries() {
    return this.getApiField("maxNetworkRetries");
  }
  /**
   * @private
   * This may be removed in the future.
   */
  _setApiNumberField(prop, n, defaultVal) {
    const val = validateInteger(prop, n, defaultVal);
    this._setApiField(prop, val);
  }
  getMaxNetworkRetryDelay() {
    return MAX_NETWORK_RETRY_DELAY_SEC;
  }
  getInitialNetworkRetryDelay() {
    return INITIAL_NETWORK_RETRY_DELAY_SEC;
  }
  /**
   * @private
   * Please open or upvote an issue at github.com/stripe/stripe-node
   * if you use this, detailing your use-case.
   *
   * It may be deprecated and removed in the future.
   *
   * Gets a JSON version of a User-Agent and uses a cached version for a slight
   * speed advantage.
   */
  getClientUserAgent(cb) {
    return this.getClientUserAgentSeeded(_Stripe.USER_AGENT, cb);
  }
  /**
   * @private
   * Please open or upvote an issue at github.com/stripe/stripe-node
   * if you use this, detailing your use-case.
   *
   * It may be deprecated and removed in the future.
   *
   * Gets a JSON version of a User-Agent by encoding a seeded object and
   * fetching a uname from the system.
   */
  getClientUserAgentSeeded(seed, cb) {
    const userAgent = {};
    for (const field in seed) {
      if (!Object.prototype.hasOwnProperty.call(seed, field)) {
        continue;
      }
      userAgent[field] = encodeURIComponent(seed[field] ?? "null");
    }
    const platformInfo = this._platformFunctions.getPlatformInfo();
    if (platformInfo && this.getTelemetryEnabled()) {
      userAgent.platform = encodeURIComponent(platformInfo);
    } else {
      delete userAgent.platform;
    }
    const client = this.getApiField("httpClient");
    if (client) {
      userAgent.httplib = encodeURIComponent(client.getClientName());
    }
    if (this._appInfo) {
      userAgent.application = this._appInfo;
    }
    if (this.getTelemetryEnabled()) {
      const telemetryId = this._platformFunctions.getTelemetryId();
      if (telemetryId) {
        userAgent.telemetry_id = telemetryId;
      }
    }
    cb(JSON.stringify(userAgent));
  }
  /**
   * @private
   * Please open or upvote an issue at github.com/stripe/stripe-node
   * if you use this, detailing your use-case.
   *
   * It may be deprecated and removed in the future.
   */
  getAppInfoAsString() {
    if (!this._appInfo) {
      return "";
    }
    let formatted = this._appInfo.name;
    if (this._appInfo.version) {
      formatted += `/${this._appInfo.version}`;
    }
    if (this._appInfo.url) {
      formatted += ` (${this._appInfo.url})`;
    }
    return formatted;
  }
  getTelemetryEnabled() {
    return this._enableTelemetry;
  }
  getEmitEventBodiesEnabled() {
    return this._emitEventBodies;
  }
  /**
   * @private
   * This may be removed in the future.
   */
  _prepResources() {
    for (const name in resources_exports) {
      if (!Object.prototype.hasOwnProperty.call(resources_exports, name)) {
        continue;
      }
      this[pascalToCamelCase(name.replace("Resource", ""))] = new resources_exports[name](this);
    }
  }
  /**
   * @private
   * This may be removed in the future.
   */
  _getPropsFromConfig(config) {
    if (!config) {
      return {};
    }
    const isString = typeof config === "string";
    const isObject4 = config === Object(config) && !Array.isArray(config);
    if (!isObject4 && !isString) {
      throw new Error("Config must either be an object or a string");
    }
    if (isString) {
      return {
        apiVersion: config
      };
    }
    const values = Object.keys(config).filter((value) => !ALLOWED_CONFIG_PROPERTIES.includes(value));
    if (values.length > 0) {
      throw new Error(`Config object may only contain the following: ${ALLOWED_CONFIG_PROPERTIES.join(", ")}`);
    }
    return config;
  }
  /**
   * @private
   * This may be removed in the future.
   */
  _setApiField(key, value) {
    this._api[key] = value;
  }
  /**
   * @private
   * Please open or upvote an issue at github.com/stripe/stripe-node
   * if you use this, detailing your use-case.
   *
   * It may be deprecated and removed in the future.
   */
  getApiField(key) {
    return this._api[key];
  }
  _buildEventNotification(parsed) {
    if (parsed.object === "event") {
      throw new Error("You passed a v1 Event to a method that expects a thin event notification. Use the corresponding constructEvent method instead.");
    }
    if (parsed.object != null && parsed.object !== "v2.core.event") {
      throw new Error(`Unexpected object type '${parsed.object}'. Expected 'v2.core.event' for an event notification.`);
    }
    if (parsed.context) {
      parsed.context = StripeContext.parse(parsed.context);
    }
    parsed.fetchEvent = () => {
      return this._requestSender._rawRequest(
        "GET",
        // `id` comes from the notification body, so encode it the way the
        // generated resources do -- otherwise it can inject path or query segments.
        `/v2/core/events/${encodeURIComponent(parsed.id)}`,
        void 0,
        {
          stripeContext: parsed.context,
          headers: {
            "Stripe-Request-Trigger": `event=${parsed.id}`
          }
        },
        ["fetch_event"]
      );
    };
    parsed.fetchRelatedObject = () => {
      if (!parsed.related_object) {
        return Promise.resolve(null);
      }
      return this._requestSender._rawRequest("GET", parsed.related_object.url, void 0, {
        stripeContext: parsed.context,
        headers: {
          "Stripe-Request-Trigger": `event=${parsed.id}`
        }
      }, ["fetch_related_object"]);
    };
    return parsed;
  }
  /**
   * Constructs a [thin event notification](https://docs.stripe.com/event-destinations#thin-payload) from an
   * incoming webhook after verifying its authenticity. To work with a webhook that has already been
   * verified (i.e. one from a cloud provider, an asynchronous queue, or during testing), see
   * `parseEventNotificationWithoutVerification`.
   */
  parseEventNotification(payload, header, secret, tolerance, cryptoProvider, receivedAt) {
    if (!this.webhooks.signature) {
      throw new Error("ERR: missing signature helper, unable to verify");
    }
    this.webhooks.signature.verifyHeader(payload, header, secret, tolerance || this.webhooks.DEFAULT_TOLERANCE, cryptoProvider || this._platformFunctions.createDefaultCryptoProvider(), receivedAt);
    return this._buildEventNotification(parsePayload(payload));
  }
  async parseEventNotificationAsync(payload, header, secret, tolerance, cryptoProvider, receivedAt) {
    if (!this.webhooks.signature) {
      throw new Error("ERR: missing signature helper, unable to verify");
    }
    await this.webhooks.signature.verifyHeaderAsync(payload, header, secret, tolerance || this.webhooks.DEFAULT_TOLERANCE, cryptoProvider || this._platformFunctions.createDefaultCryptoProvider(), receivedAt);
    return this._buildEventNotification(parsePayload(payload));
  }
  /**
   * Constructs a [thin event notification](https://docs.stripe.com/event-destinations#thin-payload) from an
   * incoming webhook without first verifying its authenticity. Should be used after calling
   * `webhooks.verifySignatureHeader(...)` or with input from a trusted source (such as
   * [AWS EventBridge](https://docs.stripe.com/event-destinations/eventbridge), or
   * [Azure Event Grid](https://docs.stripe.com/event-destinations/eventgrid) payload). Or, to verify &
   * parse in a single call, use `parseEventNotification(...)` instead.
   */
  parseEventNotificationWithoutVerification(payload) {
    return this._buildEventNotification(maybeExtractFromCloudProviderEnvelope(payload));
  }
  /**
   * Creates a new Stripe client with the same configuration and a different
   * Stripe context. The new client does not inherit this client's Stripe account.
   */
  withStripeContext(stripeContext) {
    const StripeClient = this.constructor;
    const client = new StripeClient("", {
      apiVersion: this.getApiField("version"),
      authenticator: this._authenticator ?? void 0,
      typescript: StripeClient.USER_AGENT.typescript === true ? true : void 0,
      maxNetworkRetries: this.getApiField("maxNetworkRetries"),
      httpClient: this.getApiField("httpClient"),
      timeout: this.getApiField("timeout"),
      host: this.getApiField("host"),
      port: this.getApiField("port"),
      protocol: this.getApiField("protocol"),
      telemetry: this.getTelemetryEnabled(),
      emitEventBodies: this.getEmitEventBodiesEnabled(),
      appInfo: this._appInfo,
      stripeContext: stripeContext ?? void 0
    }, {
      emitter: this._emitter,
      prevRequestMetrics: this._prevRequestMetrics
    });
    const clientId = this.getClientId();
    if (clientId) {
      client.setClientId(clientId);
    }
    return client;
  }
  notificationHandler(webhookSecret, fallbackCallback) {
    return new StripeEventNotificationHandler(this, webhookSecret, fallbackCallback);
  }
  notificationHandlerWithoutVerification(fallbackCallback) {
    return StripeEventNotificationHandler.withoutVerification(this, fallbackCallback);
  }
};
Stripe.PACKAGE_VERSION = "23.1.0";
Stripe.API_VERSION = ApiVersion;
Stripe.MAJOR_API_VERSION = ApiMajorVersion;
Stripe.aiAgent = "";
Stripe.AI_AGENT = "";
Stripe.USER_AGENT = {
  bindings_version: Stripe.PACKAGE_VERSION,
  lang: "node",
  typescript: false
};
Stripe.StripeResource = StripeResource;
Stripe.resources = resources_exports;
Stripe.HttpClient = HttpClient;
Stripe.HttpClientResponse = HttpClientResponse;
Stripe.CryptoProvider = CryptoProvider;
Stripe.StripeContext = StripeContext;
Stripe.errors = Error_exports;
Stripe.Decimal = Decimal;
Stripe._requestSenderFactory = defaultRequestSenderFactory;

// node_modules/.pnpm/stripe@23.1.0_@types+node@26.6.6/node_modules/stripe/esm/stripe.esm.worker.js
Stripe.initialize(new WebPlatformFunctions());
var stripe_esm_worker_default = Stripe;

// worker/credits.ts
function creditsMode(env) {
  const key = env.STRIPE_SECRET_KEY || "";
  if (env.CREDITS_MODE === "sandbox" && /^(?:sk|rk)_test_.+/.test(key))
    return false;
  if (env.CREDITS_MODE === "live" && /^rk_live_.+/.test(key) && (stripeTax(env) || gstRates(env)))
    return true;
  return null;
}
__name(creditsMode, "creditsMode");
var METRONOME = "https://api.metronome.com";
var LIFE_YEARS = 2;
var UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
var reject = /* @__PURE__ */ __name((status2, message2) => {
  throw new Rejection(status2, message2);
}, "reject");
function packs(env) {
  let rows2;
  try {
    rows2 = JSON.parse(env.CREDIT_PACKS || "[]");
  } catch {
    return reject(503, "Credit packs unavailable");
  }
  const whole = /* @__PURE__ */ __name((n) => Number.isSafeInteger(n) && n > 0, "whole");
  if (!Array.isArray(rows2) || rows2.some(
    (p) => !p || typeof p.sku !== "string" || typeof p.label !== "string" || !/^price_[a-zA-Z0-9]+$/.test(p.price_id) || !whole(p.price_cents) || !whole(p.commit_cents) || p.commit_cents > p.price_cents
  ) || new Set(rows2.map((p) => p.sku)).size !== rows2.length)
    reject(503, "Credit packs unavailable");
  return rows2;
}
__name(packs, "packs");
function configured(env) {
  let mc;
  try {
    mc = JSON.parse(env.METRONOME_CONFIG || "null");
  } catch {
    mc = null;
  }
  const live = creditsMode(env);
  if (live === null || !env.CHECKOUT_DB || !env.STRIPE_WEBHOOK_SECRET || !env.METRONOME_API_KEY || !env.CHECKOUT_ORIGIN?.startsWith("https://") || !mc || !UUID.test(mc.rate_card_id) || !UUID.test(mc.credit_product_id) || !UUID.test(mc.credit_type_id) || mc.ai_product_id == null !== (mc.allowance_product_id == null) || mc.ai_product_id != null && !UUID.test(mc.ai_product_id) || mc.allowance_product_id != null && !UUID.test(mc.allowance_product_id))
    reject(503, "Credits are not configured");
  return {
    live,
    db: env.CHECKOUT_DB,
    mc,
    stripe: new stripe_esm_worker_default(env.STRIPE_SECRET_KEY, {
      httpClient: stripe_esm_worker_default.createFetchHttpClient(),
      maxNetworkRetries: 0,
      timeout: 1e4
    }),
    metronome: metronomeClient(env.METRONOME_API_KEY)
  };
}
__name(configured, "configured");
function metronomeClient(key) {
  return async (method, path, body6) => {
    const res = await fetch(METRONOME + path, {
      method,
      headers: {
        authorization: "Bearer " + key,
        "content-type": "application/json"
      },
      body: body6 === void 0 ? void 0 : JSON.stringify(body6),
      signal: AbortSignal.timeout(1e4)
    });
    const text3 = await res.text();
    let data;
    try {
      data = text3 ? JSON.parse(text3) : null;
    } catch {
      data = null;
    }
    return { status: res.status, data };
  };
}
__name(metronomeClient, "metronomeClient");
var at = /* @__PURE__ */ __name((value, ...path) => path.reduce(
  (o, k) => o && typeof o === "object" ? o[k] : void 0,
  value
), "at");
var text = /* @__PURE__ */ __name((value) => typeof value === "string" && value ? value : void 0, "text");
var rows = /* @__PURE__ */ __name((value) => Array.isArray(value) ? value : [], "rows");
var hour = /* @__PURE__ */ __name((ms) => {
  const d = new Date(ms);
  d.setUTCMinutes(0, 0, 0);
  return d;
}, "hour");
async function ensureContract(db, metronome, mc, accountId, now) {
  const row = await db.prepare("SELECT * FROM credit_accounts WHERE account_id = ?").bind(accountId).first();
  if (row?.metronome_contract_id)
    return {
      customer: row.metronome_customer_id,
      contract: row.metronome_contract_id
    };
  let customer = row?.metronome_customer_id;
  if (!customer) {
    const found = await metronome(
      "GET",
      "/v1/customers?ingest_alias=" + encodeURIComponent(accountId)
    );
    if (found.status !== 200) reject(503, "Credits provider unavailable");
    customer = text(at(found.data, "data", 0, "id"));
    if (!customer) {
      const made2 = await metronome("POST", "/v1/customers", {
        name: accountId,
        ingest_aliases: [accountId]
      });
      customer = made2.status === 200 ? text(at(made2.data, "data", "id")) : void 0;
      if (!customer) reject(503, "Credits provider unavailable");
    }
    await db.prepare(
      "INSERT INTO credit_accounts(account_id, metronome_customer_id) VALUES (?, ?) ON CONFLICT(account_id) DO NOTHING"
    ).bind(accountId, customer).run();
  }
  let contract;
  const made = await metronome("POST", "/v1/contracts/create", {
    customer_id: customer,
    rate_card_id: mc.rate_card_id,
    starting_at: hour(now).toISOString(),
    uniqueness_key: "credits-" + accountId
  });
  if (made.status === 200) contract = text(at(made.data, "data", "id"));
  else if (made.status === 409) {
    const list2 = await metronome("POST", "/v2/contracts/list", {
      customer_id: customer
    });
    contract = text(
      at(
        rows(at(list2.data, "data")).find(
          (c) => at(c, "rate_card_id") === mc.rate_card_id
        ),
        "id"
      )
    );
  }
  if (!contract) reject(503, "Credits provider unavailable");
  await db.prepare(
    "UPDATE credit_accounts SET metronome_contract_id = ? WHERE account_id = ?"
  ).bind(contract, accountId).run();
  return { customer, contract };
}
__name(ensureContract, "ensureContract");
async function meterOrder(env, orderId, month, now = Date.now()) {
  let c;
  try {
    c = configured(env);
  } catch {
    return "skipped";
  }
  let owner2 = null;
  try {
    owner2 = await c.db.prepare("SELECT account_id, sku FROM checkout_orders WHERE id = ?").bind(orderId).first();
    if (!owner2?.account_id) return "skipped";
    const ids = await ensureContract(
      c.db,
      c.metronome,
      c.mc,
      owner2.account_id,
      now
    );
    const amount2 = allowanceDue(env, c.mc, owner2.sku);
    if (month && amount2)
      await addAllowance(c.metronome, c.mc, ids, month, amount2);
    return "made";
  } catch {
    if (month && owner2?.account_id && allowanceDue(env, c.mc, owner2.sku))
      reject(503, "AI allowance not added yet");
    return "failed";
  }
}
__name(meterOrder, "meterOrder");
function allowanceDue(env, mc, sku) {
  return mc.ai_product_id && mc.allowance_product_id ? planAllowance(env, sku) : null;
}
__name(allowanceDue, "allowanceDue");
async function addAllowance(metronome, mc, ids, month, amount2) {
  const start2 = hour(month.start);
  const end = hour(month.end);
  if (end <= start2) reject(502, "The paid month has no period");
  const edit = await metronome("POST", "/v2/contracts/edit", {
    customer_id: ids.customer,
    contract_id: ids.contract,
    uniqueness_key: "allowance-" + month.invoice,
    add_credits: [
      {
        product_id: mc.allowance_product_id,
        name: "AI allowance " + month.invoice,
        priority: 1,
        applicable_product_ids: [mc.ai_product_id],
        access_schedule: {
          credit_type_id: mc.credit_type_id,
          schedule_items: [
            {
              amount: amount2,
              starting_at: start2.toISOString(),
              ending_before: end.toISOString()
            }
          ]
        }
      }
    ]
  });
  if (edit.status !== 200 && edit.status !== 409)
    reject(503, "AI allowance not added yet");
}
__name(addAllowance, "addAllowance");
async function createTopUp(env, input2) {
  const { db, stripe, live } = configured(env);
  const pack = packs(env).find((p) => p.sku === input2.sku);
  if (!pack) reject(400, "Select an available credit pack");
  if (live && stripeTax(env) && !await australiaRegistered(stripe))
    reject(503, "Credits are not configured");
  const price = await stripe.prices.retrieve(pack.price_id);
  if (price.livemode !== live || !price.active || price.type !== "one_time" || price.currency !== "aud" || price.unit_amount !== pack.price_cents)
    reject(503, "Credit price unavailable");
  const id = crypto.randomUUID();
  await db.prepare(
    "INSERT INTO credit_topups(id, account_id, created_by, sku, price_id, price_cents, commit_cents, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
  ).bind(
    id,
    input2.accountId,
    input2.uid,
    pack.sku,
    pack.price_id,
    pack.price_cents,
    pack.commit_cents,
    Date.now()
  ).run();
  const tax = checkoutTax(env, "inclusive");
  const session = await stripe.checkout.sessions.create(
    {
      mode: "payment",
      line_items: [{ price: pack.price_id, quantity: 1, ...tax.line }],
      ...tax.session,
      client_reference_id: id,
      metadata: { topup_id: id, account_id: input2.accountId },
      payment_intent_data: {
        metadata: { topup_id: id, account_id: input2.accountId }
      },
      // A tax invoice for the GST collected now (cash basis, Samuel).
      invoice_creation: { enabled: true },
      // Adaptive pricing showed US dollars in the sandbox proof.
      adaptive_pricing: { enabled: false },
      success_url: env.CHECKOUT_ORIGIN + "/?topup=" + id,
      cancel_url: env.CHECKOUT_ORIGIN + "/?topup=" + id
    },
    { idempotencyKey: "topup-v1-" + id }
  );
  if (session.livemode !== live || !session.url || new URL(session.url).origin !== "https://checkout.stripe.com")
    reject(502, "Unexpected provider answer");
  await db.prepare("UPDATE credit_topups SET session_id = ? WHERE id = ?").bind(session.id, id).run();
  return { topup_id: id, url: session.url };
}
__name(createTopUp, "createTopUp");
async function creditEvent(env, event) {
  const { db, stripe, metronome, mc, live: mode } = configured(env);
  const session = event.data.object;
  const topupId = session.metadata?.topup_id;
  if (!topupId || !UUID.test(topupId)) reject(400, "Missing top-up reference");
  const row = await db.prepare("SELECT * FROM credit_topups WHERE id = ?").bind(topupId).first();
  if (!row || row.session_id !== session.id) reject(400, "Unknown top-up");
  await db.prepare(
    "INSERT INTO credit_events(event_id, topup_id, type, received_at) VALUES (?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING"
  ).bind(event.id, topupId, event.type, Date.now()).run();
  if (row.commit_id) return;
  const live = await stripe.checkout.sessions.retrieve(row.session_id);
  if (live.livemode !== mode || live.mode !== "payment" || live.metadata?.topup_id !== row.id || live.currency !== "aud" || live.amount_total !== row.price_cents)
    reject(502, "Provider top-up mismatch");
  if (live.payment_status !== "paid") {
    if (event.type === "checkout.session.async_payment_failed")
      await db.prepare(
        "UPDATE credit_topups SET failed_at = ? WHERE id = ? AND failed_at IS NULL"
      ).bind(Date.now(), row.id).run();
    return;
  }
  const paidAt = row.paid_at ?? Date.now();
  const commit = stripeTax(env) ? row.price_cents - (live.total_details?.amount_tax ?? 0) : row.commit_cents;
  if (!Number.isInteger(commit) || commit <= 0 || commit > row.price_cents)
    reject(502, "Provider top-up mismatch");
  await db.prepare(
    "UPDATE credit_topups SET paid_at = ?, commit_cents = ? WHERE id = ? AND paid_at IS NULL"
  ).bind(paidAt, commit, row.id).run();
  await addCommit(db, metronome, mc, { ...row, commit_cents: commit }, paidAt);
}
__name(creditEvent, "creditEvent");
async function addCommit(db, metronome, mc, row, paidAt) {
  const { customer, contract } = await ensureContract(
    db,
    metronome,
    mc,
    row.account_id,
    paidAt
  );
  const start2 = hour(paidAt);
  const end = new Date(start2);
  end.setUTCFullYear(end.getUTCFullYear() + LIFE_YEARS);
  const name = "Top-up " + row.id;
  const edit = await metronome("POST", "/v2/contracts/edit", {
    customer_id: customer,
    contract_id: contract,
    uniqueness_key: "topup-" + row.id,
    add_commits: [
      {
        product_id: mc.credit_product_id,
        type: "PREPAID",
        priority: 10,
        name,
        access_schedule: {
          credit_type_id: mc.credit_type_id,
          schedule_items: [
            {
              amount: row.commit_cents / 100,
              starting_at: start2.toISOString(),
              ending_before: end.toISOString()
            }
          ]
        }
      }
    ]
  });
  let commitId;
  if (edit.status === 200)
    commitId = text(at(edit.data, "data", "edit", "add_commits", 0, "id"));
  else if (edit.status === 409) {
    const got = await metronome("POST", "/v2/contracts/get", {
      customer_id: customer,
      contract_id: contract
    });
    commitId = text(
      at(
        rows(at(got.data, "data", "commits")).find(
          (c) => at(c, "name") === name
        ),
        "id"
      )
    );
  }
  if (!commitId) reject(503, "Credit not added yet");
  await db.prepare(
    "UPDATE credit_topups SET commit_id = ? WHERE id = ? AND commit_id IS NULL"
  ).bind(commitId, row.id).run();
}
__name(addCommit, "addCommit");

// worker/errors.ts
var PLACEHOLDER_DSN = "https://console@platform.arcforge.au/1";
var MAX_REPORT = 64 * 1024;
function parseDsn(value) {
  if (!value) return null;
  try {
    const u = new URL(value);
    const projectId = u.pathname.replace(/^\/+/, "");
    if (u.protocol !== "https:" || !u.username || !/^\d+$/.test(projectId))
      return null;
    return { dsn: value, host: u.host, projectId };
  } catch {
    return null;
  }
}
__name(parseDsn, "parseDsn");
var EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
function redact(text3) {
  return text3.replace(EMAIL, "[email]");
}
__name(redact, "redact");
function pathOnly(url) {
  if (typeof url !== "string") return void 0;
  try {
    const u = new URL(url, "https://platform.invalid");
    return u.pathname;
  } catch {
    return void 0;
  }
}
__name(pathOnly, "pathOnly");
function isObject3(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
__name(isObject3, "isObject");
var text2 = /* @__PURE__ */ __name((value, max = 200) => typeof value === "string" ? redact(value).slice(0, max) : void 0, "text");
var num = /* @__PURE__ */ __name((value) => typeof value === "number" && Number.isFinite(value) ? value : void 0, "num");
function scrubFrame(frame) {
  if (!isObject3(frame)) return null;
  const path = /* @__PURE__ */ __name((v) => {
    if (typeof v !== "string") return void 0;
    const p = v.startsWith("http") ? pathOnly(v) : v.split(/[?#]/)[0];
    return p === void 0 ? void 0 : redact(p).slice(0, 500);
  }, "path");
  return {
    filename: path(frame.filename),
    abs_path: path(frame.abs_path),
    function: text2(frame.function),
    module: text2(frame.module),
    lineno: num(frame.lineno),
    colno: num(frame.colno),
    in_app: typeof frame.in_app === "boolean" ? frame.in_app : void 0
  };
}
__name(scrubFrame, "scrubFrame");
function scrubStack(stack) {
  if (!isObject3(stack) || !Array.isArray(stack.frames)) return void 0;
  return {
    frames: stack.frames.slice(-50).map(scrubFrame).filter((f) => f !== null)
  };
}
__name(scrubStack, "scrubStack");
function scrubMechanism(mechanism) {
  if (!isObject3(mechanism)) return void 0;
  return {
    type: text2(mechanism.type, 50),
    handled: typeof mechanism.handled === "boolean" ? mechanism.handled : void 0
  };
}
__name(scrubMechanism, "scrubMechanism");
function scrubTags(tags) {
  if (!isObject3(tags)) return void 0;
  const out = {};
  for (const [k, v] of Object.entries(tags).slice(0, 20))
    if (typeof v === "string") out[redact(k).slice(0, 32)] = text2(v);
  return out;
}
__name(scrubTags, "scrubTags");
function scrubEvent(event) {
  const out = {};
  for (const k of [
    "event_id",
    "timestamp",
    "platform",
    "level",
    "logger",
    "release",
    "environment"
  ])
    if (typeof event[k] === "string" || typeof event[k] === "number")
      out[k] = event[k];
  const tags = scrubTags(event.tags);
  if (tags) out.tags = tags;
  if (isObject3(event.sdk))
    out.sdk = {
      name: text2(event.sdk.name, 64),
      version: text2(event.sdk.version, 32)
    };
  if (typeof event.message === "string") out.message = text2(event.message, 2e3);
  const exception = event.exception;
  if (isObject3(exception) && Array.isArray(exception.values))
    out.exception = {
      values: exception.values.slice(0, 5).filter(isObject3).map((v) => ({
        type: text2(v.type),
        value: text2(v.value, 2e3),
        mechanism: scrubMechanism(v.mechanism),
        stacktrace: scrubStack(v.stacktrace)
      }))
    };
  const path = isObject3(event.request) ? pathOnly(event.request.url) : void 0;
  if (path) out.request = { url: path };
  const contexts = event.contexts;
  if (isObject3(contexts)) {
    const keep = {};
    for (const k of ["browser", "os", "device", "runtime"]) {
      const c = contexts[k];
      if (isObject3(c))
        keep[k] = Object.fromEntries(
          ["name", "version", "family", "model"].filter((f) => typeof c[f] === "string").map((f) => [f, text2(c[f], 64)])
        );
    }
    out.contexts = keep;
  }
  const crumbs = event.breadcrumbs;
  const list2 = Array.isArray(crumbs) ? crumbs : isObject3(crumbs) ? crumbs.values : void 0;
  if (Array.isArray(list2))
    out.breadcrumbs = list2.filter(isObject3).filter((b) => b.category === "navigation").slice(-20).map((b) => {
      const data = isObject3(b.data) ? b.data : {};
      return {
        category: "navigation",
        timestamp: num(b.timestamp),
        data: { from: pathOnly(data.from), to: pathOnly(data.to) }
      };
    });
  return out;
}
__name(scrubEvent, "scrubEvent");
function rewriteEnvelope(body6, dsn) {
  const lines = body6.split("\n");
  let header;
  try {
    header = JSON.parse(lines[0]);
  } catch {
    return null;
  }
  if (!isObject3(header) || header.dsn !== PLACEHOLDER_DSN) return null;
  const items = [];
  for (let i = 1; i + 1 < lines.length; i += 2) {
    let item;
    let payload;
    try {
      item = JSON.parse(lines[i]);
      if (!isObject3(item) || item.type !== "event") continue;
      payload = JSON.parse(lines[i + 1]);
    } catch {
      return null;
    }
    if (!isObject3(payload)) return null;
    const clean = JSON.stringify(scrubEvent(payload));
    items.push(
      JSON.stringify({
        type: "event",
        length: new TextEncoder().encode(clean).length
      }),
      clean
    );
  }
  if (!items.length) return null;
  const head = {
    event_id: text2(header.event_id, 64),
    sent_at: text2(header.sent_at, 64),
    dsn
  };
  return [JSON.stringify(head), ...items].join("\n") + "\n";
}
__name(rewriteEnvelope, "rewriteEnvelope");
async function readCapped(request, max) {
  if (!request.body) return "";
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  for (; ; ) {
    const { done: done2, value } = await reader.read();
    if (done2) break;
    size += value.byteLength;
    if (size > max) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  const all = new Uint8Array(size);
  let at2 = 0;
  for (const c of chunks) {
    all.set(c, at2);
    at2 += c.byteLength;
  }
  return new TextDecoder().decode(all);
}
__name(readCapped, "readCapped");
async function forward(target, envelope, fetcher) {
  return fetcher(`https://${target.host}/api/${target.projectId}/envelope/`, {
    method: "POST",
    headers: { "content-type": "application/x-sentry-envelope" },
    body: envelope
  });
}
__name(forward, "forward");
async function handleErrorReport(request, env, fetcher = fetch) {
  if (request.method !== "POST") return new Response(null, { status: 405 });
  if (!env.CONSOLE_ORIGIN || request.headers.get("origin") !== env.CONSOLE_ORIGIN)
    return new Response(null, { status: 403 });
  const length = Number(request.headers.get("content-length") ?? "0");
  if (!Number.isFinite(length) || length > MAX_REPORT)
    return new Response(null, { status: 413 });
  const target = parseDsn(env.SENTRY_DSN);
  if (!target) return new Response(null, { status: 204 });
  const body6 = await readCapped(request, MAX_REPORT);
  if (body6 === null) return new Response(null, { status: 413 });
  const envelope = rewriteEnvelope(body6, target.dsn);
  if (!envelope) return new Response(null, { status: 400 });
  const res = await forward(target, envelope, fetcher);
  return new Response(null, { status: res.ok ? 200 : 502 });
}
__name(handleErrorReport, "handleErrorReport");
function workerEvent(error, path, now = Date.now()) {
  const e = error instanceof Error ? error : new Error(String(error));
  return {
    event_id: crypto.randomUUID().replace(/-/g, ""),
    timestamp: now / 1e3,
    platform: "javascript",
    level: "error",
    logger: "worker",
    environment: "production",
    tags: { side: "worker" },
    exception: {
      values: [
        {
          type: redact(e.name),
          value: redact(e.message),
          stacktrace: e.stack ? {
            frames: e.stack.split("\n").slice(1, 30).reverse().map((l) => ({ function: redact(l.trim()) }))
          } : void 0
        }
      ]
    },
    request: { url: path }
  };
}
__name(workerEvent, "workerEvent");
async function reportWorkerError(error, path, env, fetcher = fetch) {
  await send(scrubEvent(workerEvent(error, path)), env, fetcher);
}
__name(reportWorkerError, "reportWorkerError");
async function reportPurchase(order, env, fetcher = fetch) {
  const mode = order.live ? "live" : "test";
  await send(
    {
      event_id: crypto.randomUUID().replace(/-/g, ""),
      timestamp: Date.now() / 1e3,
      platform: "javascript",
      level: "info",
      logger: "worker",
      environment: "production",
      message: `New purchase (${mode}): ${order.sku}`,
      fingerprint: ["purchase", order.id],
      tags: { side: "worker", notice: "purchase", plan: order.sku, mode }
    },
    env,
    fetcher
  );
}
__name(reportPurchase, "reportPurchase");
async function send(body6, env, fetcher) {
  const target = parseDsn(env.SENTRY_DSN);
  if (!target) return;
  const event = JSON.stringify(body6);
  const envelope = [
    JSON.stringify({ dsn: target.dsn, sent_at: (/* @__PURE__ */ new Date()).toISOString() }),
    JSON.stringify({
      type: "event",
      length: new TextEncoder().encode(event).length
    }),
    event
  ].join("\n") + "\n";
  try {
    await forward(target, envelope, fetcher);
  } catch {
  }
}
__name(send, "send");

// worker/checkout.ts
var amount = /* @__PURE__ */ __name((v) => v === void 0 || v === null || typeof v === "number" && Number.isFinite(v) && v > 0, "amount");
var Rejection = class extends Error {
  constructor(status2, message2) {
    super(message2);
    this.status = status2;
  }
  status;
  static {
    __name(this, "Rejection");
  }
};
var reject2 = /* @__PURE__ */ __name((status2, message2) => {
  throw new Rejection(status2, message2);
}, "reject");
var json2 = /* @__PURE__ */ __name((data, status2 = 200) => Response.json(data, { status: status2, headers: { "cache-control": "no-store" } }), "json");
function catalogue(env) {
  const rows2 = JSON.parse(env.CHECKOUT_CATALOGUE || "[]");
  if (!Array.isArray(rows2) || rows2.some(
    (p) => !p || typeof p.sku !== "string" || typeof p.label !== "string" || !["draft", "locked", void 0].includes(p.price_state) || !amount(p.price_aud_month) || !amount(p.router_budget_aud_month) || p.summary != null && typeof p.summary !== "string" || !/^price_[a-zA-Z0-9]+$/.test(p.price_id)
  ) || new Set(rows2.map((p) => p.sku)).size !== rows2.length)
    reject2(503, "Catalogue unavailable");
  return rows2;
}
__name(catalogue, "catalogue");
function planAllowance(env, sku) {
  try {
    return catalogue(env).find((p) => p.sku === sku)?.router_budget_aud_month ?? null;
  } catch {
    return null;
  }
}
__name(planAllowance, "planAllowance");
function keyMode(key) {
  if (/^(?:sk|rk)_test_.+/.test(key || "")) return false;
  if (/^rk_live_.+/.test(key || "")) return true;
  return null;
}
__name(keyMode, "keyMode");
function coupons(env) {
  let rows2;
  try {
    rows2 = JSON.parse(env.CHECKOUT_COUPONS || "{}");
  } catch {
    return reject2(503, "Checkout is not configured");
  }
  if (!rows2 || typeof rows2 !== "object" || Array.isArray(rows2) || Object.values(rows2).some(
    (c) => !c || !/^[A-Za-z0-9_-]{1,64}$/.test(c.coupon) || !Array.isArray(c.products) || c.products.some((p) => typeof p !== "string")
  ))
    reject2(503, "Checkout is not configured");
  return rows2;
}
__name(coupons, "coupons");
function gstRates(env) {
  if (!env.GST_TAX_RATES) return null;
  let rates;
  try {
    rates = JSON.parse(env.GST_TAX_RATES);
  } catch {
    return reject2(503, "Checkout is not configured");
  }
  const r = rates;
  if (!r || typeof r !== "object" || Object.keys(r).length !== 2 || !/^txr_[A-Za-z0-9]{1,64}$/.test(r.exclusive || "") || !/^txr_[A-Za-z0-9]{1,64}$/.test(r.inclusive || ""))
    reject2(503, "Checkout is not configured");
  return r;
}
__name(gstRates, "gstRates");
function stripeTax(env) {
  if (env.STRIPE_TAX === void 0) return false;
  if (env.STRIPE_TAX !== "automatic") reject2(503, "Checkout is not configured");
  return true;
}
__name(stripeTax, "stripeTax");
function checkoutTax(env, behaviour) {
  if (stripeTax(env))
    return {
      line: {},
      session: {
        automatic_tax: { enabled: true },
        billing_address_collection: "required",
        tax_id_collection: { enabled: true }
      }
    };
  const gst = gstRates(env);
  return { line: gst ? { tax_rates: [gst[behaviour]] } : {}, session: {} };
}
__name(checkoutTax, "checkoutTax");
async function australiaRegistered(stripe) {
  try {
    const list2 = await stripe.tax.registrations.list({
      status: "active",
      limit: 100
    });
    return list2.data.some((r) => r.country === "AU");
  } catch {
    return false;
  }
}
__name(australiaRegistered, "australiaRegistered");
async function admit(env, db, live, product, accountId) {
  const grant = accountId ? await db.prepare(
    "SELECT promotion FROM account_grants WHERE account_id = ? AND sku = ?"
  ).bind(accountId, product.sku).first() : null;
  const known = grant ? coupons(env)[grant.promotion] : void 0;
  const coupon = known && known.products.includes(product.sku) ? known.coupon : null;
  if (live && product.price_state !== "locked" && !coupon)
    reject2(403, "This product is not on sale yet");
  return coupon;
}
__name(admit, "admit");
async function requireGst(env, stripe, live, coupon) {
  if (!live) return;
  if (stripeTax(env) ? await australiaRegistered(stripe) : gstRates(env)) return;
  if (coupon) {
    const c = await stripe.coupons.retrieve(coupon);
    if (c.livemode === live && c.percent_off === 100 && c.duration === "forever")
      return;
  }
  reject2(503, "Checkout is not configured");
}
__name(requireGst, "requireGst");
function configured2(env) {
  const live = keyMode(env.STRIPE_SECRET_KEY);
  if (live === null || !env.CHECKOUT_DB || !env.STRIPE_WEBHOOK_SECRET || !env.CHECKOUT_ORIGIN || new URL(env.CHECKOUT_ORIGIN).origin !== env.CHECKOUT_ORIGIN || !env.CHECKOUT_ORIGIN.startsWith("https://"))
    reject2(503, "Checkout is not configured");
  return {
    live,
    db: env.CHECKOUT_DB,
    stripe: new stripe_esm_worker_default(env.STRIPE_SECRET_KEY, {
      httpClient: stripe_esm_worker_default.createFetchHttpClient(),
      maxNetworkRetries: 0,
      timeout: 1e4
    })
  };
}
__name(configured2, "configured");
async function bounded(request, max) {
  const reader = request.body?.getReader();
  if (!reader) return "";
  const chunks = [];
  let size = 0;
  for (; ; ) {
    const { done: done2, value } = await reader.read();
    if (done2) break;
    size += value.byteLength;
    if (size > max) {
      await reader.cancel();
      reject2(413, "Request too large");
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder("utf-8", { fatal: true, ignoreBOM: false }).decode(
    bytes
  );
}
__name(bounded, "bounded");
async function input(request) {
  try {
    return JSON.parse(await bounded(request, 8192));
  } catch (e) {
    if (e instanceof Rejection) throw e;
    return reject2(400, "Invalid JSON");
  }
}
__name(input, "input");
async function hash(value) {
  return Array.from(
    new Uint8Array(
      await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value))
    ),
    (b) => b.toString(16).padStart(2, "0")
  ).join("");
}
__name(hash, "hash");
async function limited(request, env) {
  const ip = request.headers.get("CF-Connecting-IP");
  if (!env.CHECKOUT_LIMITER || !ip)
    reject2(503, "Checkout protection unavailable");
  if (!(await env.CHECKOUT_LIMITER.limit({ key: await hash(ip) })).success)
    reject2(429, "Too many requests. Try again later.");
}
__name(limited, "limited");
async function owner(request, db) {
  const raw = request.headers.get("cookie")?.match(/(?:^|;\s*)__Host-checkout=([a-f0-9-]{36})\.([a-f0-9]{64})(?:;|$)/);
  if (!raw) reject2(404, "Order not found");
  const order = await db.prepare(
    "SELECT * FROM checkout_orders WHERE id = ? AND capability_hash = ?"
  ).bind(raw[1], await hash(raw[2])).first();
  if (!order) reject2(404, "Order not found");
  return order;
}
__name(owner, "owner");
async function verifyHuman(request, env, token) {
  if (!env.TURNSTILE_SECRET_KEY || typeof token !== "string" || !token || token.length > 2048)
    reject2(400, "Complete the security check");
  const result = await fetch(
    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
    {
      method: "POST",
      body: new URLSearchParams({
        secret: env.TURNSTILE_SECRET_KEY,
        response: token,
        remoteip: request.headers.get("CF-Connecting-IP")
      }),
      signal: AbortSignal.timeout(1e4)
    }
  );
  const body6 = await result.json();
  if (!result.ok || body6.success !== true || body6.hostname !== new URL(env.CHECKOUT_ORIGIN).hostname || body6.action !== "checkout")
    reject2(400, "Security check failed. Try again.");
}
__name(verifyHuman, "verifyHuman");
async function createSession(order, env, returnPath = "/buy/status") {
  const { db, stripe, live } = configured2(env);
  if (order.session_id) {
    const session2 = await stripe.checkout.sessions.retrieve(order.session_id);
    if (session2.livemode !== live || session2.metadata?.order_id !== order.id)
      reject2(502, "Provider order mismatch");
    return session2;
  }
  if (Date.now() - order.created_at >= 23 * 36e5)
    reject2(409, "Order expired. Contact support before starting again.");
  if ((order.request_version ?? 1) >= 2) {
    if (order.request_livemode !== Number(live))
      reject2(409, "Order mode changed. Contact support.");
    if (!order.request_params) reject2(409, "Order needs support reconciliation");
    const session2 = await stripe.checkout.sessions.create(
      JSON.parse(order.request_params),
      {
        idempotencyKey: `checkout-v${order.request_version}-${order.id}`,
        apiVersion: "2026-10-28.endive"
      }
    );
    if (session2.livemode !== live || session2.metadata?.order_id !== order.id)
      reject2(502, "Provider order mismatch");
    await db.prepare("UPDATE checkout_orders SET session_id = ? WHERE id = ?").bind(session2.id, order.id).run();
    return session2;
  }
  await requireGst(env, stripe, live, order.coupon);
  const tax = checkoutTax(env, "exclusive");
  const session = await stripe.checkout.sessions.create(
    {
      mode: "subscription",
      line_items: [{ price: order.price_id, quantity: 1, ...tax.line }],
      ...tax.session,
      client_reference_id: order.id,
      metadata: { order_id: order.id },
      subscription_data: { metadata: { order_id: order.id } },
      // The cost lever (Samuel, 12 and 13 November 2026): a waived price or
      // a deal is a Stripe coupon that the account's grant names. We put it
      // on the session; no person types a code. The order, subscription and
      // account are the same as any other. A fully waived order asks for
      // no card.
      ...order.coupon ? { discounts: [{ coupon: order.coupon }] } : {},
      payment_method_collection: "if_required",
      success_url: order.origin + returnPath,
      cancel_url: order.origin + returnPath
    },
    { idempotencyKey: "checkout-v1-" + order.id }
  );
  if (session.livemode !== live) reject2(502, "Unexpected provider mode");
  await db.prepare("UPDATE checkout_orders SET session_id = ? WHERE id = ?").bind(session.id, order.id).run();
  return session;
}
__name(createSession, "createSession");
async function status(order, stripe, live) {
  if (!order.session_id) return { status: "pending" };
  const session = await stripe.checkout.sessions.retrieve(order.session_id, {
    expand: ["line_items"]
  });
  if (session.livemode !== live || session.metadata?.order_id !== order.id || session.line_items?.data.length !== 1 || session.line_items.data[0].price?.id !== order.price_id || session.line_items.data[0].quantity !== 1)
    reject2(502, "Provider order mismatch");
  if (!session.subscription)
    return { status: session.status === "expired" ? "failure" : "pending" };
  const subscription = await stripe.subscriptions.retrieve(
    typeof session.subscription === "string" ? session.subscription : session.subscription.id,
    { expand: ["latest_invoice"] }
  );
  if (subscription.livemode !== live || subscription.metadata.order_id !== order.id || subscription.items.data.length !== 1 || subscription.items.data[0].price.id !== order.price_id)
    reject2(502, "Provider subscription mismatch");
  const invoice = subscription.latest_invoice;
  let paymentFailed = false;
  if (invoice && typeof invoice !== "string") {
    if (invoice.livemode !== live) reject2(502, "Unexpected provider mode");
    paymentFailed = ["void", "uncollectible"].includes(invoice.status || "");
    if (invoice.status === "open") {
      const payments = await stripe.invoicePayments.list({
        invoice: invoice.id,
        limit: 100,
        expand: ["data.payment.payment_intent"]
      });
      const payment = payments.data.find((p) => p.is_default);
      const intent = payment?.payment.payment_intent;
      if (payment && payment.livemode !== live || intent && typeof intent !== "string" && intent.livemode !== live)
        reject2(502, "Unexpected provider mode");
      paymentFailed ||= payment?.status === "canceled" || Boolean(
        intent && typeof intent !== "string" && (intent.status === "canceled" || intent.status === "requires_payment_method" && intent.last_payment_error)
      );
    }
  }
  const paid = invoice && typeof invoice !== "string" && invoice.livemode === live && invoice.status === "paid";
  return {
    status: paid && subscription.status === "active" ? "confirmed" : paymentFailed || ["past_due", "unpaid", "canceled", "incomplete_expired"].includes(
      subscription.status
    ) ? "failure" : "pending"
  };
}
__name(status, "status");
async function flushCheckoutOutbox(env) {
  if (!env.CHECKOUT_DB) throw new Error("Checkout outbox unavailable");
  if (!env.PROVISIONING_QUEUE) return;
  const rows2 = await env.CHECKOUT_DB.prepare(
    "SELECT e.* FROM stripe_events e JOIN checkout_outbox o USING(event_id) WHERE o.sent_at IS NULL LIMIT 50"
  ).all();
  for (const row of rows2.results) {
    await env.PROVISIONING_QUEUE.send({
      schema_version: 1,
      source: "stripe",
      event_id: row.event_id,
      order_id: row.order_id,
      subscription_id: row.subscription_id
    });
    await env.CHECKOUT_DB.prepare(
      "UPDATE checkout_outbox SET sent_at = ? WHERE event_id = ?"
    ).bind(Date.now(), row.event_id).run();
  }
}
__name(flushCheckoutOutbox, "flushCheckoutOutbox");
async function openAccount(db, orderId, accounts) {
  const row = await db.prepare(
    "SELECT created_by, account_name FROM checkout_orders WHERE id = ? AND account_id IS NULL AND account_name IS NOT NULL"
  ).bind(orderId).first();
  if (!row) return;
  if (!accounts) reject2(503, "Accounts unavailable");
  let made;
  try {
    made = await accounts.createAccount(row.created_by, row.account_name);
  } catch {
    return reject2(503, "Account not made yet");
  }
  await db.batch([
    db.prepare(
      "UPDATE checkout_orders SET account_id = ? WHERE id = ? AND account_id IS NULL"
    ).bind(made.id, orderId),
    db.prepare(
      "INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?)"
    ).bind(made.id, row.created_by, "account.create", orderId, Date.now())
  ]);
}
__name(openAccount, "openAccount");
async function webhook(request, env, accounts) {
  const { db, stripe, live } = configured2(env);
  if (!env.STRIPE_WEBHOOK_SECRET) reject2(503, "Webhook not configured");
  const payload = await bounded(request, 262144);
  let event;
  try {
    event = await stripe.webhooks.constructEventAsync(
      payload,
      request.headers.get("stripe-signature") || "",
      env.STRIPE_WEBHOOK_SECRET,
      300,
      stripe_esm_worker_default.createSubtleCryptoProvider()
    );
  } catch {
    return reject2(400, "Invalid Stripe signature");
  }
  if (event.livemode !== live || "livemode" in event.data.object && event.data.object.livemode !== live)
    reject2(400, "Events from the other Stripe mode are not accepted");
  let orderId;
  let subscriptionId;
  switch (event.type) {
    case "checkout.session.completed":
    case "checkout.session.async_payment_succeeded":
    case "checkout.session.async_payment_failed": {
      const session = event.data.object;
      if (session.mode === "payment" && session.metadata?.topup_id) {
        await creditEvent(env, event);
        return json2({ received: true });
      }
      if (session.livemode !== live || session.mode !== "subscription")
        reject2(400, "Invalid subscription");
      orderId = session.metadata?.order_id;
      subscriptionId = typeof session.subscription === "string" ? session.subscription : session.subscription?.id;
      break;
    }
    case "invoice.paid":
    case "invoice.payment_failed": {
      const details = event.data.object.parent?.subscription_details;
      orderId = details?.metadata?.order_id;
      subscriptionId = typeof details?.subscription === "string" ? details.subscription : details?.subscription?.id;
      break;
    }
    case "customer.subscription.updated":
    case "customer.subscription.deleted":
      orderId = event.data.object.metadata.order_id;
      subscriptionId = event.data.object.id;
      break;
    default:
      return json2({ received: true });
  }
  if (!orderId || !subscriptionId) reject2(400, "Missing order reference");
  const order = await db.prepare("SELECT id, sku FROM checkout_orders WHERE id = ?").bind(orderId).first();
  if (!order) reject2(400, "Unknown order");
  const writes = [
    db.prepare(
      "INSERT INTO stripe_events(event_id, order_id, subscription_id, received_at) VALUES (?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING"
    ).bind(event.id, orderId, subscriptionId, Date.now()),
    db.prepare(
      "INSERT INTO checkout_outbox(event_id) VALUES (?) ON CONFLICT(event_id) DO NOTHING"
    ).bind(event.id)
  ];
  const cancel = cancelWrite(db, event, orderId);
  if (cancel) writes.push(cancel);
  const marksPaid = event.type === "invoice.paid" ? writes.length : -1;
  if (marksPaid >= 0)
    writes.push(
      db.prepare(
        "UPDATE checkout_orders SET paid_at = ? WHERE id = ? AND paid_at IS NULL"
      ).bind(Date.now(), orderId)
    );
  const done2 = await db.batch(writes);
  if (marksPaid >= 0 && done2[marksPaid]?.meta?.changes === 1)
    await reportPurchase(
      { id: orderId, sku: order.sku, live },
      env
    );
  if (event.type === "invoice.paid") await openAccount(db, orderId, accounts);
  await flushCheckoutOutbox(env);
  if (event.type === "invoice.paid") {
    const invoice = event.data.object;
    const period = invoice.lines?.data?.[0]?.period;
    await meterOrder(
      env,
      orderId,
      invoice.id && period ? {
        invoice: invoice.id,
        start: period.start * 1e3,
        end: period.end * 1e3
      } : void 0
    );
  }
  return json2({ received: true });
}
__name(webhook, "webhook");
async function handleCheckout(request, env, accounts) {
  try {
    const path = new URL(request.url).pathname;
    if (path === "/webhooks/stripe") {
      if (request.method !== "POST") reject2(405, "Method not allowed");
      return await webhook(request, env, accounts);
    }
    if (path === "/checkout/catalogue" && request.method === "GET") {
      return json2({
        products: catalogue(env).map(({ sku, label }) => ({ sku, label })),
        site_key: env.TURNSTILE_SITE_KEY || null
      });
    }
    const { db, stripe, live } = configured2(env);
    await limited(request, env);
    if (request.method === "GET" && path === "/checkout/status")
      return json2(await status(await owner(request, db), stripe, live));
    if (request.method !== "POST") reject2(405, "Method not allowed");
    if (request.headers.get("origin") !== env.CHECKOUT_ORIGIN)
      reject2(403, "Origin not allowed");
    if (path === "/checkout/orders") {
      if (live)
        reject2(410, "Plans are in the console. Sign in and create an agent.");
      const body6 = await input(request);
      if (!body6 || Object.keys(body6).some((k) => !["sku", "turnstile_token"].includes(k)))
        reject2(400, "Only a catalogue selection is accepted");
      const product = catalogue(env).find((p) => p.sku === body6.sku);
      if (!product) reject2(400, "Select an available product");
      await verifyHuman(request, env, body6.turnstile_token);
      const price = await stripe.prices.retrieve(product.price_id);
      if (price.livemode !== live || !price.active || price.type !== "recurring" || !shownPrice(product, price))
        reject2(503, "Subscription price unavailable");
      const id = crypto.randomUUID();
      const secret = Array.from(
        crypto.getRandomValues(new Uint8Array(32)),
        (b) => b.toString(16).padStart(2, "0")
      ).join("");
      await db.prepare(
        "INSERT INTO checkout_orders(id, capability_hash, sku, price_id, created_at, origin) VALUES (?, ?, ?, ?, ?, ?)"
      ).bind(
        id,
        await hash(secret),
        product.sku,
        product.price_id,
        Date.now(),
        env.CHECKOUT_ORIGIN
      ).run();
      const response = json2({ order_id: id }, 201);
      response.headers.set(
        "set-cookie",
        "__Host-checkout=" + id + "." + secret + "; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000"
      );
      return response;
    }
    if (path === "/checkout/session") {
      const session = await createSession(await owner(request, db), env);
      if (!session.url || new URL(session.url).origin !== "https://checkout.stripe.com")
        reject2(409, "Checkout is closed. Check payment status.");
      return json2({ url: session.url });
    }
    return json2({ error: "Not found" }, 404);
  } catch (error) {
    if (error instanceof Rejection)
      return json2({ error: error.message }, error.status);
    return json2({ error: "Checkout unavailable. Retry this order later." }, 503);
  }
}
__name(handleCheckout, "handleCheckout");
async function readSubscription(env, id) {
  const { stripe, live } = configured2(env);
  if (!/^sub_[A-Za-z0-9]{8,64}$/.test(id)) reject2(400, "Give a subscription ID");
  let sub;
  try {
    sub = await stripe.subscriptions.retrieve(id, {
      expand: ["latest_invoice"]
    });
  } catch {
    return reject2(404, "Subscription not found");
  }
  if (sub.livemode !== live)
    reject2(400, "The subscription is in the other Stripe mode");
  const invoice = typeof sub.latest_invoice === "object" ? sub.latest_invoice : null;
  const item = sub.items.data[0];
  return {
    id: sub.id,
    livemode: sub.livemode,
    active: sub.status === "active",
    paid: invoice?.status === "paid",
    priceId: item?.price.id ?? "",
    quantity: item?.quantity ?? null,
    items: sub.items.data.length,
    orderId: sub.metadata?.order_id ?? null
  };
}
__name(readSubscription, "readSubscription");
function publishableKey(env) {
  const live = keyMode(env.STRIPE_SECRET_KEY);
  const key = env.STRIPE_PUBLISHABLE_KEY || "";
  if (live === null || !new RegExp("^pk_" + (live ? "live" : "test") + "_[A-Za-z0-9]+$").test(key))
    reject2(503, "Embedded checkout is not configured");
  return key;
}
__name(publishableKey, "publishableKey");
async function buyerLimit(env, uid) {
  if (!env.CHECKOUT_LIMITER) reject2(503, "Checkout protection unavailable");
  if (!(await env.CHECKOUT_LIMITER.limit({ key: await hash("uid:" + uid) })).success)
    reject2(429, "Too many requests. Try again later.");
}
__name(buyerLimit, "buyerLimit");
async function createAccountOrder(env, input2) {
  const { db, stripe, live } = configured2(env);
  publishableKey(env);
  await buyerLimit(env, input2.uid);
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(
    input2.requestId || ""
  ))
    reject2(400, "A purchase request ID is required");
  const scope = input2.accountId || "first";
  const selection = JSON.stringify([
    scope,
    input2.sku,
    input2.agentName,
    input2.accountName ?? null
  ]);
  const find = /* @__PURE__ */ __name(() => db.prepare(
    "SELECT * FROM checkout_orders WHERE created_by = ? AND request_id = ?"
  ).bind(input2.uid, input2.requestId).first(), "find");
  const existing = await find();
  if (existing) {
    if (existing.selection !== selection)
      reject2(409, "Purchase request already used for another selection");
    return { order_id: existing.id };
  }
  const product = catalogue(env).find((p) => p.sku === input2.sku);
  if (!product) reject2(400, "Select an available product");
  const coupon = await admit(env, db, live, product, input2.accountId);
  await requireGst(env, stripe, live, coupon);
  const price = await stripe.prices.retrieve(product.price_id);
  if (price.livemode !== live || !price.active || price.type !== "recurring" || !shownPrice(product, price))
    reject2(503, "Subscription price unavailable");
  const id = crypto.randomUUID();
  const tax = checkoutTax(env, "exclusive");
  const back2 = env.CHECKOUT_ORIGIN + "/purchase/" + id + (input2.accountId ? "?account=" + input2.accountId : "");
  const params = {
    mode: "subscription",
    ui_mode: "hosted_page",
    line_items: [{ price: product.price_id, quantity: 1, ...tax.line }],
    ...tax.session,
    client_reference_id: id,
    metadata: { order_id: id },
    subscription_data: { metadata: { order_id: id } },
    ...coupon ? { discounts: [{ coupon }] } : {},
    payment_method_collection: "if_required",
    adaptive_pricing: { enabled: false },
    success_url: back2,
    cancel_url: env.CHECKOUT_ORIGIN + (input2.accountId ? "/create-agent" : "/")
  };
  await db.prepare(
    "INSERT INTO checkout_orders(id, capability_hash, sku, price_id, created_at, origin, account_id, created_by, agent_name, account_name, coupon, request_version, request_params, request_id, selection, request_livemode) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 3, ?, ?, ?, ?) ON CONFLICT(created_by, request_id) DO NOTHING"
  ).bind(
    id,
    await hash(crypto.randomUUID()),
    product.sku,
    product.price_id,
    Date.now(),
    env.CHECKOUT_ORIGIN,
    input2.accountId,
    input2.uid,
    input2.agentName,
    input2.accountId ? null : input2.accountName ?? null,
    coupon,
    JSON.stringify(params),
    input2.requestId,
    selection,
    Number(live)
  ).run();
  const saved = await find();
  if (saved.selection !== selection)
    reject2(409, "Purchase request already used for another selection");
  return { order_id: saved.id };
}
__name(createAccountOrder, "createAccountOrder");
async function resumeAccountOrder(env, uid, orderId, accountId) {
  const { db, stripe, live } = configured2(env);
  await buyerLimit(env, uid);
  const order = await db.prepare(
    accountId ? "SELECT * FROM checkout_orders WHERE id = ? AND account_id = ?" : "SELECT * FROM checkout_orders WHERE id = ? AND created_by = ? AND account_name IS NOT NULL"
  ).bind(orderId, accountId || uid).first();
  if (!order) reject2(404, "Order not found");
  const version = order.request_version ?? 1;
  const embedded = version === 2;
  if (version < 2 && !order.session_id)
    reject2(
      409,
      "Legacy checkout needs support reconciliation. Do not start another order."
    );
  if (version >= 2) {
    if (embedded) publishableKey(env);
    if (order.request_livemode !== Number(live))
      reject2(409, "Order mode changed. Contact support.");
  }
  const sessionId = order.session_id || (await createSession(order, env)).id;
  const session = await stripe.checkout.sessions.retrieve(sessionId, {
    expand: ["line_items"]
  });
  if (session.livemode !== live || session.mode !== "subscription" || session.metadata?.order_id !== orderId || session.line_items?.data.length !== 1 || session.line_items.data[0].price?.id !== order.price_id || session.line_items.data[0].quantity !== 1)
    reject2(502, "Provider order mismatch");
  if (session.ui_mode !== (embedded ? "embedded_page" : "hosted_page"))
    reject2(502, "Provider presentation mismatch");
  if (session.status === "complete") return { state: "complete" };
  if (session.status === "expired") return { state: "expired" };
  if (session.status !== "open") reject2(502, "Unexpected provider state");
  if (embedded) {
    if (session.ui_mode !== "embedded_page" || !session.client_secret)
      reject2(502, "Provider presentation mismatch");
    return {
      state: "embedded",
      client_secret: session.client_secret,
      publishable_key: publishableKey(env)
    };
  }
  if (!session.url || new URL(session.url).origin !== "https://checkout.stripe.com")
    reject2(502, "Provider presentation mismatch");
  return { state: "hosted", url: session.url };
}
__name(resumeAccountOrder, "resumeAccountOrder");
async function setupStatus(db, orderId) {
  const row = await db.prepare("SELECT state FROM runner_orders WHERE order_id = ?").bind(orderId).first();
  return row?.state === "built" ? "ready" : row?.state === "building" ? "in_progress" : row?.state === "halted" ? "stopped" : "pending";
}
__name(setupStatus, "setupStatus");
async function accountOrderStatus(env, accountId, orderId) {
  const { db, stripe, live } = configured2(env);
  const order = await db.prepare("SELECT * FROM checkout_orders WHERE id = ? AND account_id = ?").bind(orderId, accountId).first();
  if (!order) reject2(404, "Order not found");
  return {
    ...await status(order, stripe, live),
    setup: await setupStatus(db, orderId)
  };
}
__name(accountOrderStatus, "accountOrderStatus");
async function firstBoxStatus(env, uid, orderId) {
  const { db, stripe, live } = configured2(env);
  const order = await db.prepare("SELECT * FROM checkout_orders WHERE id = ? AND created_by = ?").bind(orderId, uid).first();
  if (!order) reject2(404, "Order not found");
  return {
    ...await status(order, stripe, live),
    account_id: order.account_id,
    // A safe route hint for old /?order= returns, not payment authority.
    purchase_account: order.account_name ? null : order.account_id,
    setup: await setupStatus(db, orderId)
  };
}
__name(firstBoxStatus, "firstBoxStatus");
function shownPrice(product, price) {
  return product.price_aud_month == null || price.currency === "aud" && price.unit_amount === Math.round(product.price_aud_month * 100);
}
__name(shownPrice, "shownPrice");
async function accountProducts(env, accountId = null) {
  const { db, live } = configured2(env);
  const automatic = stripeTax(env);
  const gst = automatic || gstRates(env) ? 10 : 0;
  const cancel = /^bpc_[A-Za-z0-9]{1,64}$/.test(env.PORTAL_CONFIGURATION || "");
  const granted = /* @__PURE__ */ new Set();
  if (live && accountId) {
    const known = coupons(env);
    const { results } = await db.prepare("SELECT sku, promotion FROM account_grants WHERE account_id = ?").bind(accountId).all();
    for (const g of results ?? [])
      if (known[g.promotion]?.products.includes(g.sku)) granted.add(g.sku);
  }
  return catalogue(env).map((p) => ({
    sku: p.sku,
    label: p.label,
    ...p.price_aud_month != null ? {
      price_aud_month: p.price_aud_month,
      gst_percent: gst,
      ...gst && automatic ? { gst_australia_only: true } : {}
    } : {},
    ...p.summary ? { summary: p.summary } : {},
    ...p.router_budget_aud_month != null ? { ai_allowance: true } : {},
    cancel_anytime: cancel,
    on_sale: !live || p.price_state === "locked" || granted.has(p.sku)
  }));
}
__name(accountProducts, "accountProducts");

// worker/claws.ts
var hostnamePattern = /^[a-z0-9-]+(\.[a-z0-9-]+)+$/;
function parseClaws(raw) {
  if (!raw) return [];
  const value = JSON.parse(raw);
  if (!Array.isArray(value)) throw new Error("claws must be a JSON array");
  return value.filter(
    (c) => typeof c === "object" && c !== null && typeof c.name === "string" && typeof c.hostname === "string" && hostnamePattern.test(c.hostname)
  );
}
__name(parseClaws, "parseClaws");
function clawsFor(email, records, on = []) {
  const address = email.trim().toLowerCase();
  const at2 = address.lastIndexOf("@");
  if (at2 < 1) return [];
  const domain = address.slice(at2 + 1);
  return records.filter(
    (c) => !c.account && ((c.emails ?? []).some((e) => e.toLowerCase() === address) || (c.email_domains ?? []).some((d) => d.toLowerCase() === domain))
  ).concat(on).map((c) => ({
    name: c.name,
    label: c.label || c.name,
    url: `https://${c.hostname}/`,
    status: c.status,
    version: c.version
  })).sort((a, b) => a.label.localeCompare(b.label));
}
__name(clawsFor, "clawsFor");

// worker/keycloak.ts
var SIGNIN_RULES = [
  "none",
  "second-step",
  "security-key"
];
var RULE_ROLES = {
  "second-step": "signin-second-step",
  "security-key": "signin-security-key"
};
var EMAIL_SEARCH_LIMIT = 100;
var KeycloakError = class extends Error {
  constructor(status2, message2) {
    super(message2);
    this.status = status2;
  }
  status;
  static {
    __name(this, "KeycloakError");
  }
};
var ConflictError = class extends Error {
  static {
    __name(this, "ConflictError");
  }
};
var ACCOUNT_ID2 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var USER_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
var BOX_ID = /^[bc][0-9a-hjkmnp-tv-z]{5}$/;
var ID_LETTERS = "0123456789abcdefghjkmnpqrstvwxyz";
var globalFetch = /* @__PURE__ */ __name((input2, init) => fetch(input2, init), "globalFetch");
function directoryFrom(env, fetcher = globalFetch) {
  const need = [
    env.KEYCLOAK_ADMIN_ORIGIN,
    env.KEYCLOAK_ISSUER,
    env.KEYCLOAK_CLIENT_ID,
    env.KEYCLOAK_CLIENT_SECRET,
    env.KEYCLOAK_ACCESS_CLIENT_ID,
    env.KEYCLOAK_ACCESS_CLIENT_SECRET
  ];
  if (need.some((v) => !v)) return null;
  return new KeycloakDirectory(env, fetcher);
}
__name(directoryFrom, "directoryFrom");
var KeycloakDirectory = class _KeycloakDirectory {
  constructor(env, fetcher = globalFetch, now = Date.now) {
    this.env = env;
    this.fetcher = fetcher;
    this.now = now;
  }
  env;
  fetcher;
  now;
  static {
    __name(this, "KeycloakDirectory");
  }
  token = null;
  async accessToken() {
    if (this.token && this.token.until > this.now()) return this.token.value;
    const res = await this.fetcher(
      `${this.env.KEYCLOAK_ISSUER}/protocol/openid-connect/token`,
      {
        method: "POST",
        body: new URLSearchParams({
          grant_type: "client_credentials",
          client_id: this.env.KEYCLOAK_CLIENT_ID,
          client_secret: this.env.KEYCLOAK_CLIENT_SECRET
        })
      }
    );
    if (!res.ok) throw new KeycloakError(res.status, "token");
    const body6 = await res.json();
    this.token = {
      value: body6.access_token,
      until: this.now() + Math.max(0, body6.expires_in - 10) * 1e3
    };
    return body6.access_token;
  }
  // One admin call on the Organizations API. Only this path family is
  // routed at the edge, so the Worker never builds any other path.
  async call(method, path, body6, form) {
    const headers2 = {
      authorization: `Bearer ${await this.accessToken()}`,
      "cf-access-client-id": this.env.KEYCLOAK_ACCESS_CLIENT_ID,
      "cf-access-client-secret": this.env.KEYCLOAK_ACCESS_CLIENT_SECRET
    };
    let payload;
    if (form) payload = new URLSearchParams(form);
    else if (body6 !== void 0) {
      headers2["content-type"] = "application/json";
      payload = JSON.stringify(body6);
    }
    return this.fetcher(
      `${this.env.KEYCLOAK_ADMIN_ORIGIN}/admin/realms/arcforge/organizations${path}`,
      { method, headers: headers2, body: payload }
    );
  }
  // The second path family: one person's realm role mappings, for the
  // sign-in rule. The edge routes only .../role-mappings/realm and
  // .../role-mappings/realm/available for a user ID.
  async roleMappings(method, uid, available = false, body6) {
    if (!USER_ID.test(uid)) throw new KeycloakError(404, "no such person");
    return this.fetcher(
      `${this.env.KEYCLOAK_ADMIN_ORIGIN}/admin/realms/arcforge/users/${uid}/role-mappings/realm${available ? "/available" : ""}`,
      {
        method,
        headers: {
          authorization: `Bearer ${await this.accessToken()}`,
          "cf-access-client-id": this.env.KEYCLOAK_ACCESS_CLIENT_ID,
          "cf-access-client-secret": this.env.KEYCLOAK_ACCESS_CLIENT_SECRET,
          ...body6 ? { "content-type": "application/json" } : {}
        },
        body: body6 ? JSON.stringify(body6) : void 0
      }
    );
  }
  async ok(res, what) {
    if (!res.ok) throw new KeycloakError(res.status, what);
    return res;
  }
  async json(res, what) {
    return await (await this.ok(res, what)).json();
  }
  // Keycloak 26.8.1 has no lookup by alias, but its attribute search
  // matches the alias. Check the alias anyway.
  async org(accountId) {
    if (!ACCOUNT_ID2.test(accountId)) return null;
    const all = await this.json(
      await this.call(
        "GET",
        `?q=${encodeURIComponent(`alias:${accountId}`)}&briefRepresentation=false`
      ),
      "find account"
    );
    return all.find((o) => o.alias === accountId) ?? null;
  }
  async mustOrg(accountId) {
    const org = await this.org(accountId);
    if (!org) throw new KeycloakError(404, "no such account");
    return org;
  }
  async group(org, path, full = false) {
    const res = await this.call(
      "GET",
      `/${org.id}/groups/group-by-path/${path.split("/").map(encodeURIComponent).join("/")}${full ? "?briefRepresentation=false" : ""}`
    );
    if (res.status === 404) return null;
    return this.json(res, "group");
  }
  // Makes /a, then /a/b, and so on. Organization groups only.
  async ensureGroup(org, path) {
    const parts = path.split("/");
    let parent = null;
    for (let i = 0; i < parts.length; i++) {
      const at2 = parts.slice(0, i + 1).join("/");
      let g = await this.group(org, at2);
      if (!g) {
        const res = parent ? await this.call("POST", `/${org.id}/groups/${parent.id}/children`, {
          name: parts[i]
        }) : await this.call("POST", `/${org.id}/groups`, { name: parts[i] });
        if (!res.ok && res.status !== 409)
          throw new KeycloakError(res.status, "make group");
        g = await this.group(org, at2);
        if (!g) throw new KeycloakError(500, "group missing after create");
      }
      parent = g;
    }
    return parent;
  }
  async groupMembers(org, group) {
    return this.json(
      await this.call(
        "GET",
        `/${org.id}/groups/${group.id}/members?first=0&max=1000&briefRepresentation=true`
      ),
      "group members"
    );
  }
  async memberGroups(org, uid) {
    const res = await this.call(
      "GET",
      `/${org.id}/members/${encodeURIComponent(uid)}/groups?briefRepresentation=true`
    );
    if (res.status === 404) return null;
    return this.json(res, "member groups");
  }
  static roleFrom(groups) {
    const paths = new Set(groups.map((g) => g.path));
    if (paths.has("/owners")) return "owner";
    if (paths.has("/admins")) return "admin";
    return "member";
  }
  // A pending creator joins by the self-invite; at their first call after
  // that, an account with no Owner gets its creator as Owner. An adopted
  // account (createAccountFor) has no creator: the member whose checked
  // email is its owner_email becomes Owner instead.
  async heal(org, uid) {
    const ownerEmail = org.attributes?.owner_email?.[0];
    if (org.attributes?.created_by?.[0] !== uid && !ownerEmail) return false;
    const owners = await this.ensureGroup(org, "owners");
    if (org.attributes?.created_by?.[0] !== uid) {
      if ((await this.groupMembers(org, owners)).length > 0) return false;
      const res = await this.call(
        "GET",
        `/${org.id}/members/${encodeURIComponent(uid)}`
      );
      if (res.status === 404) return false;
      const person = await this.json(res, "member");
      if (person.emailVerified !== true || (person.email ?? "").toLowerCase() !== ownerEmail)
        return false;
    }
    if ((await this.groupMembers(org, owners)).length > 0) return false;
    await this.ok(
      await this.call(
        "PUT",
        `/${org.id}/groups/${owners.id}/members/${encodeURIComponent(uid)}`
      ),
      "heal owner"
    );
    return true;
  }
  async roleOf(accountId, uid) {
    const org = await this.org(accountId);
    if (!org) return null;
    return this.roleIn(org, uid);
  }
  async groupMemberIds(accountId, path) {
    const org = await this.mustOrg(accountId);
    const g = await this.group(org, path);
    return g ? (await this.groupMembers(org, g)).map((u) => u.id) : [];
  }
  async setInGroup(accountId, uid, path, on) {
    if (!USER_ID.test(uid)) throw new KeycloakError(404, "no such person");
    const org = await this.mustOrg(accountId);
    const g = on ? await this.ensureGroup(org, path) : await this.group(org, path);
    if (!g) return;
    await this.ok(
      await this.call(
        on ? "PUT" : "DELETE",
        `/${org.id}/groups/${g.id}/members/${encodeURIComponent(uid)}`
      ),
      on ? "add to group" : "take from group"
    );
  }
  async inGroup(accountId, uid, path) {
    const org = await this.org(accountId);
    if (!org) return false;
    const groups = await this.memberGroups(org, uid);
    return !!groups?.some((g) => g.path === `/${path}`);
  }
  async roleIn(org, uid) {
    const groups = await this.memberGroups(org, uid);
    if (!groups) return null;
    const role = _KeycloakDirectory.roleFrom(groups);
    if (role === "member" && await this.heal(org, uid)) return "owner";
    return role;
  }
  async orgsOf(uid) {
    const res = await this.call(
      "GET",
      `/members/${encodeURIComponent(uid)}/organizations?briefRepresentation=false`
    );
    if (res.status === 404) return [];
    return this.json(res, "accounts of");
  }
  async membershipsOf(uid) {
    return (await this.orgsOf(uid)).filter((org) => ACCOUNT_ID2.test(org.alias)).map((org) => ({ id: org.alias, name: accountName(org) })).sort((a, b) => a.name.localeCompare(b.name));
  }
  async accountsOf(uid) {
    const orgs = await this.orgsOf(uid);
    const out = [];
    for (const org of orgs) {
      if (!ACCOUNT_ID2.test(org.alias)) continue;
      const role = await this.roleIn(org, uid);
      if (role) out.push({ id: org.alias, name: accountName(org), role });
    }
    try {
      await this.applyRule(uid, orgs);
    } catch (e) {
      console.error("sign-in rule not applied", uid, e);
    }
    return out.sort((a, b) => a.name.localeCompare(b.name));
  }
  async account(accountId) {
    const org = await this.org(accountId);
    return org ? { id: org.alias, name: accountName(org) } : null;
  }
  // Keycloak's search matches the organisation name or a domain.
  async accountsNamed(text3) {
    const all = await this.json(
      await this.call(
        "GET",
        `?search=${encodeURIComponent(text3)}&first=0&max=20&briefRepresentation=true`
      ),
      "find accounts"
    );
    return all.filter((o) => ACCOUNT_ID2.test(o.alias)).map((o) => ({ id: o.alias, name: accountName(o) }));
  }
  // The edge lets the console reach no realm user search, only the
  // Organizations API (tofu/keycloak-host admin-api.tf). So this looks in
  // each account's members for the exact email.
  async accountsWithEmail(email) {
    const address = email.trim().toLowerCase();
    const orgs = await this.json(
      await this.call(
        "GET",
        `?first=0&max=${EMAIL_SEARCH_LIMIT + 1}&briefRepresentation=true`
      ),
      "list accounts"
    );
    const accounts = [];
    for (const org of orgs.slice(0, EMAIL_SEARCH_LIMIT)) {
      if (!ACCOUNT_ID2.test(org.alias)) continue;
      const found = await this.json(
        await this.call(
          "GET",
          `/${org.id}/members?search=${encodeURIComponent(address)}&exact=true&first=0&max=5&briefRepresentation=true`
        ),
        "find member"
      );
      if (found.some((u) => (u.email ?? "").toLowerCase() === address))
        accounts.push({ id: org.alias, name: accountName(org) });
    }
    return { accounts, complete: orgs.length <= EMAIL_SEARCH_LIMIT };
  }
  async signinRule(accountId) {
    return ruleOf(await this.mustOrg(accountId));
  }
  async setSigninRule(accountId, rule) {
    if (!SIGNIN_RULES.includes(rule)) throw new ConflictError("unknown rule");
    const org = await this.mustOrg(accountId);
    if (ruleOf(org) !== rule) {
      await this.ok(
        await this.call("PUT", `/${org.id}`, {
          ...org,
          attributes: { ...org.attributes, signin_rule: [rule] }
        }),
        "save sign-in rule"
      );
    }
    const members = await this.json(
      await this.call(
        "GET",
        `/${org.id}/members?first=0&max=1000&briefRepresentation=true`
      ),
      "members"
    );
    for (const m of members) {
      const res = await this.call(
        "GET",
        `/members/${encodeURIComponent(m.id)}/organizations?briefRepresentation=false`
      );
      await this.applyRule(m.id, await this.json(res, "accounts of"));
    }
  }
  // Gives the person the role of the strictest rule among their accounts,
  // and takes away the other rule role.
  async applyRule(uid, orgs) {
    const rules = orgs.filter((o) => ACCOUNT_ID2.test(o.alias)).map(ruleOf);
    const want = rules.includes("security-key") ? RULE_ROLES["security-key"] : rules.includes("second-step") ? RULE_ROLES["second-step"] : null;
    const ruleNames = Object.values(RULE_ROLES);
    const held2 = (await this.json(
      await this.roleMappings("GET", uid),
      "rule roles"
    )).filter((r) => ruleNames.includes(r.name));
    const drop = held2.filter((r) => r.name !== want);
    if (want && !held2.some((r) => r.name === want)) {
      const role = (await this.json(
        await this.roleMappings("GET", uid, true),
        "rule roles available"
      )).find((r) => r.name === want);
      if (!role) throw new KeycloakError(500, "rule role missing");
      await this.ok(
        await this.roleMappings("POST", uid, false, [
          { id: role.id, name: role.name }
        ]),
        "give rule"
      );
    }
    if (drop.length)
      await this.ok(
        await this.roleMappings(
          "DELETE",
          uid,
          false,
          drop.map((r) => ({ id: r.id, name: r.name }))
        ),
        "take rule"
      );
  }
  async createAccount(uid, name) {
    const clean = name.trim().replace(/\s+/g, " ").slice(0, 80);
    if (!clean) throw new ConflictError("name is empty");
    const mine = await this.json(
      await this.call(
        "GET",
        `?q=${encodeURIComponent(`created_by:${uid}`)}&briefRepresentation=false`
      ),
      "find pending"
    );
    for (const org of mine) {
      if (org.attributes?.created_by?.[0] !== uid) continue;
      if (await this.memberGroups(org, uid) === null) {
        await this.inviteSelf(org, uid);
        return { id: org.alias, name: accountName(org), pending: true };
      }
    }
    for (let tries = 0; tries < 5; tries++) {
      const id = newAccountId();
      const res = await this.call("POST", "", {
        name: `${clean} (${id})`,
        alias: id,
        enabled: true,
        redirectUrl: this.env.CONSOLE_ORIGIN || void 0,
        attributes: {
          created_by: [uid],
          created_at: [new Date(this.now()).toISOString()]
        }
      });
      if (res.status === 409) continue;
      await this.ok(res, "make account");
      const org = await this.mustOrg(id);
      await this.ensureGroup(org, "owners");
      await this.ensureGroup(org, "admins");
      await this.inviteSelf(org, uid);
      return { id, name: accountName(org), pending: true };
    }
    throw new KeycloakError(500, "no free account ID");
  }
  async createAccountFor(email, name) {
    const address = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address) || address.length > 254)
      throw new ConflictError("give one email address");
    const clean = name.trim().replace(/\s+/g, " ").slice(0, 80);
    if (!clean) throw new ConflictError("name is empty");
    for (let tries = 0; tries < 5; tries++) {
      const id = newAccountId();
      const res = await this.call("POST", "", {
        name: `${clean} (${id})`,
        alias: id,
        enabled: true,
        redirectUrl: this.env.CONSOLE_ORIGIN || void 0,
        attributes: {
          owner_email: [address],
          created_at: [new Date(this.now()).toISOString()]
        }
      });
      if (res.status === 409) continue;
      await this.ok(res, "make account");
      const org = await this.mustOrg(id);
      await this.ensureGroup(org, "owners");
      await this.ensureGroup(org, "admins");
      await this.invite(id, address);
      return { id, name: accountName(org) };
    }
    throw new KeycloakError(500, "no free account ID");
  }
  // An open invite: send it again. A second invite would get 409 from
  // Keycloak 26.8.1 AND end the first link, so never send one twice.
  async resendOpen(org, email) {
    const q = email ? `?email=${encodeURIComponent(email)}&exact=true` : "";
    const open2 = await this.json(await this.call("GET", `/${org.id}/invitations${q}`), "invitations");
    const mine = open2.find(
      (i) => (!email || i.email === email) && (i.status ?? "PENDING") === "PENDING"
    );
    if (!mine) return false;
    await this.ok(
      await this.call("POST", `/${org.id}/invitations/${mine.id}/resend`),
      "resend invite"
    );
    return true;
  }
  async inviteSelf(org, uid) {
    if (await this.resendOpen(org)) return;
    await this.ok(
      await this.call(
        "POST",
        `/${org.id}/members/invite-existing-user`,
        void 0,
        { id: uid }
      ),
      "invite creator"
    );
  }
  async members(accountId) {
    const org = await this.mustOrg(accountId);
    const all = await this.json(
      await this.call(
        "GET",
        `/${org.id}/members?first=0&max=1000&briefRepresentation=true`
      ),
      "members"
    );
    const ids = /* @__PURE__ */ __name(async (path) => {
      const g = await this.group(org, path);
      return new Set(
        g ? (await this.groupMembers(org, g)).map((u) => u.id) : []
      );
    }, "ids");
    const owners = await ids("owners");
    const admins = await ids("admins");
    return all.map((u) => ({
      uid: u.id,
      email: u.email ?? "",
      name: [u.firstName, u.lastName].filter(Boolean).join(" ") || (u.email ?? ""),
      role: owners.has(u.id) ? "owner" : admins.has(u.id) ? "admin" : "member"
    }));
  }
  async setRole(accountId, uid, role) {
    const org = await this.mustOrg(accountId);
    const current = await this.roleIn(org, uid);
    if (!current) throw new KeycloakError(404, "not a member");
    if (current === role) return;
    const owners = await this.ensureGroup(org, "owners");
    const admins = await this.ensureGroup(org, "admins");
    if (current === "owner" && (await this.groupMembers(org, owners)).length < 2)
      throw new ConflictError("an account keeps one Owner");
    const member = /* @__PURE__ */ __name((g) => `/${org.id}/groups/${g.id}/members/${encodeURIComponent(uid)}`, "member");
    if (role === "owner")
      await this.ok(await this.call("PUT", member(owners)), "set owner");
    if (role === "admin")
      await this.ok(await this.call("PUT", member(admins)), "set admin");
    if (role !== "owner" && current === "owner")
      await this.ok(await this.call("DELETE", member(owners)), "unset owner");
    if (current === "admin" && role !== "admin")
      await this.ok(await this.call("DELETE", member(admins)), "unset admin");
  }
  async invite(accountId, email) {
    const org = await this.mustOrg(accountId);
    const address = email.trim().toLowerCase();
    if (await this.resendOpen(org, address)) return;
    const res = await this.call(
      "POST",
      `/${org.id}/members/invite-user`,
      void 0,
      {
        email: address
      }
    );
    if (res.status === 409) throw new ConflictError("already a member");
    await this.ok(res, "invite");
  }
  async invitations(accountId) {
    const org = await this.mustOrg(accountId);
    const all = await this.json(await this.call("GET", `/${org.id}/invitations`), "invitations");
    return all.filter((i) => (i.status ?? "PENDING") === "PENDING").map((i) => ({
      id: i.id,
      email: i.email,
      sentAt: i.sentDate ? new Date(i.sentDate * 1e3).toISOString() : void 0
    }));
  }
  async invitation(org, inviteId) {
    if (!/^[0-9a-f-]{36}$/.test(inviteId))
      throw new KeycloakError(404, "no such invite");
    return `/${org.id}/invitations/${inviteId}`;
  }
  async cancelInvite(accountId, inviteId) {
    const org = await this.mustOrg(accountId);
    await this.ok(
      await this.call("DELETE", await this.invitation(org, inviteId)),
      "cancel invite"
    );
  }
  // Keycloak 26.8.1 gives the resent invite a new ID: list again after it.
  async resendInvite(accountId, inviteId) {
    const org = await this.mustOrg(accountId);
    await this.ok(
      await this.call("POST", `${await this.invitation(org, inviteId)}/resend`),
      "resend invite"
    );
  }
  // Waits on Samuel's choice of how a member leaves (platform#821): the
  // console-accounts key cannot remove a membership in Keycloak 26.8.1.
  async removeMember() {
    throw new KeycloakError(501, "remove member is not built yet");
  }
  // The box group owns its grant, next to its users.
  async supportGrant(accountId, boxId) {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, "no such box");
    const org = await this.mustOrg(accountId);
    const group = await this.group(org, `boxes/${boxId}`, true);
    const raw = group?.attributes?.support_grant?.[0];
    if (!raw) return null;
    try {
      const grant = JSON.parse(raw);
      if (!grant || typeof grant !== "object" || Array.isArray(grant) || Object.keys(grant).sort().join(",") !== "at,granted_by,reason,until" || typeof grant.at !== "string" || !Number.isFinite(Date.parse(grant.at)) || typeof grant.granted_by !== "string" || !USER_ID.test(grant.granted_by) || typeof grant.reason !== "string" || grant.until !== null && (typeof grant.until !== "string" || !Number.isFinite(Date.parse(grant.until))))
        throw new Error("invalid support grant");
      return grant;
    } catch {
      throw new KeycloakError(502, "invalid support grant");
    }
  }
  async setSupportGrant(accountId, boxId, grant) {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, "no such box");
    const org = await this.mustOrg(accountId);
    const group = await this.group(org, `boxes/${boxId}`, true) ?? await this.ensureGroup(org, `boxes/${boxId}`);
    await this.ok(
      await this.call("PUT", `/${org.id}/groups/${group.id}`, {
        name: group.name,
        description: group.description,
        attributes: {
          ...group.attributes,
          support_grant: [JSON.stringify(grant)]
        }
      }),
      "set support grant"
    );
  }
  async boxUsers(accountId, boxId) {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, "no such box");
    const org = await this.mustOrg(accountId);
    const out = /* @__PURE__ */ new Map();
    for (const level of ["operate", "administer"]) {
      const g = await this.group(org, `boxes/${boxId}/${level}`);
      if (!g) continue;
      for (const u of await this.groupMembers(org, g))
        out.set(u.id, { uid: u.id, email: u.email ?? "", level });
    }
    return [...out.values()];
  }
  async setBoxUser(accountId, boxId, uid, level) {
    if (!BOX_ID.test(boxId)) throw new KeycloakError(404, "no such box");
    const org = await this.mustOrg(accountId);
    const groups = await this.memberGroups(org, uid);
    if (!groups) throw new KeycloakError(404, "not a member");
    const inside = new Set(groups.map((g) => g.path));
    for (const l of ["operate", "administer"]) {
      const path = `boxes/${boxId}/${l}`;
      const g = await this.ensureGroup(org, path);
      const at2 = `/${org.id}/groups/${g.id}/members/${encodeURIComponent(uid)}`;
      if (l === level) await this.ok(await this.call("PUT", at2), "set box user");
      else if (inside.has(`/${path}`))
        await this.ok(await this.call("DELETE", at2), "unset box user");
    }
  }
};
function ruleOf(org) {
  const v = org.attributes?.signin_rule?.[0];
  return SIGNIN_RULES.includes(v) ? v : "none";
}
__name(ruleOf, "ruleOf");
function accountName(org) {
  const tail = ` (${org.alias})`;
  return org.name.endsWith(tail) ? org.name.slice(0, -tail.length) : org.name;
}
__name(accountName, "accountName");
function newAccountId(random = randomBytes) {
  return "c" + [...random(5)].map((b) => ID_LETTERS[b % ID_LETTERS.length]).join("");
}
__name(newAccountId, "newAccountId");
function randomBytes(n) {
  return crypto.getRandomValues(new Uint8Array(n));
}
__name(randomBytes, "randomBytes");

// worker/audit.ts
async function audit(ctx, accountId, action, target) {
  if (!ctx.db) return;
  await ctx.db.prepare(
    "INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?)"
  ).bind(accountId, ctx.identity.uid ?? "", action, target, Date.now()).run();
}
__name(audit, "audit");

// worker/routes/accounts.ts
var MAX_OWNED = 5;
var NAME = /^[\p{L}\p{N}][\p{L}\p{N} .,'&()+-]{0,59}$/u;
var AGENT = /^[A-Za-z0-9][A-Za-z0-9 -]{0,39}$/;
var ACCOUNT_ID3 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var ORDER_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function accountName2(raw) {
  if (typeof raw !== "string") return null;
  const name = raw.normalize("NFC").trim().replace(/\s+/g, " ");
  return NAME.test(name) ? name : null;
}
__name(accountName2, "accountName");
function ordersFrom(env) {
  return {
    products: /* @__PURE__ */ __name((accountId) => accountProducts(env, accountId), "products"),
    resume: /* @__PURE__ */ __name((uid, orderId, accountId) => resumeAccountOrder(env, uid, orderId, accountId), "resume"),
    create: /* @__PURE__ */ __name((input2) => createAccountOrder(env, input2), "create"),
    status: /* @__PURE__ */ __name((accountId, orderId) => accountOrderStatus(env, accountId, orderId), "status"),
    firstStatus: /* @__PURE__ */ __name((uid, orderId) => firstBoxStatus(env, uid, orderId), "firstStatus")
  };
}
__name(ordersFrom, "ordersFrom");
async function body(request) {
  try {
    const value = await request.json();
    if (value && typeof value === "object" && !Array.isArray(value))
      return value;
  } catch {
  }
  return {};
}
__name(body, "body");
function accountsRoute(orders) {
  const route2 = /* @__PURE__ */ __name(async (request, ctx) => {
    const path = ctx.url.pathname;
    const order = path.match(
      /^\/api\/accounts\/([^/]+)\/orders(?:\/([^/]+)(\/session)?)?$/
    );
    const first = path.match(/^\/api\/orders(?:\/([^/]+)(\/session)?)?$/);
    if (!order && !first) return null;
    if (!ctx.dir || !ctx.identity.uid)
      return json({ error: "not connected" }, 404);
    try {
      const match = order || first;
      const orderId = order ? match[2] : match[1];
      const session = order ? match[3] : match[2];
      if (session) {
        if (request.method !== "POST")
          return json({ error: "method not allowed" }, 405);
        if (!ORDER_ID.test(orderId))
          return json({ error: "Order not found" }, 404);
        if (order) {
          if (!ACCOUNT_ID3.test(order[1])) throw new HttpError(404, "not found");
          await authorize(ctx.dir, ctx.identity, order[1], "boxes.buy");
        }
        return json(
          await orders(ctx).resume(ctx.identity.uid, orderId, order?.[1])
        );
      }
      if (order)
        return await orderRoute(request, ctx, orders(ctx), order[1], order[2]);
      return await firstBox(request, ctx, orders(ctx), first[1]);
    } catch (e) {
      if (e instanceof Rejection) return json({ error: e.message }, e.status);
      if (e instanceof HttpError || e instanceof KeycloakError) throw e;
      return json(
        { error: "Checkout unavailable. Resume this order later." },
        503
      );
    }
  }, "route");
  return route2;
}
__name(accountsRoute, "accountsRoute");
async function firstBox(request, ctx, orders, orderId) {
  const uid = ctx.identity.uid;
  if (orderId !== void 0) {
    if (request.method !== "GET")
      return json({ error: "method not allowed" }, 405);
    if (!ORDER_ID.test(orderId)) return json({ error: "Order not found" }, 404);
    return json(await orders.firstStatus(uid, orderId));
  }
  if (request.method === "GET")
    return json({ products: await orders.products(null) });
  if (request.method !== "POST")
    return json({ error: "method not allowed" }, 405);
  const input2 = await body(request);
  if (typeof input2.request_id !== "string" || !ORDER_ID.test(input2.request_id))
    return json({ error: "A purchase request ID is required" }, 400);
  if (Object.keys(input2).some(
    (k) => !["sku", "agent_name", "account_name", "request_id"].includes(k)
  ))
    return json(
      { error: "Only a product, an agent name and an account name" },
      400
    );
  const name = accountName2(input2.account_name);
  if (!name)
    return json(
      {
        error: "Name the account with 1 to 60 letters, digits, spaces or simple punctuation"
      },
      400
    );
  const agentName = agent(input2);
  if (typeof input2.sku !== "string" || !input2.sku)
    return json({ error: "Select an available product" }, 400);
  if (!agentName) return json({ error: AGENT_ERROR }, 400);
  const owned = (await ctx.dir.accountsOf(uid)).filter(
    (a) => a.role === "owner"
  );
  if (owned.length >= MAX_OWNED)
    return json(
      { error: `You own ${MAX_OWNED} accounts, the most allowed` },
      409
    );
  return json(
    await orders.create({
      accountId: null,
      accountName: name,
      uid,
      sku: input2.sku,
      agentName,
      requestId: input2.request_id
    }),
    201
  );
}
__name(firstBox, "firstBox");
var AGENT_ERROR = "Name the agent with 1 to 40 letters, digits, spaces or dashes";
var AGENT_NAMES = [
  "Aspen",
  "Banjo",
  "Cove",
  "Ember",
  "Fern",
  "Harbour",
  "Juniper",
  "Kestrel",
  "Lark",
  "Marlo",
  "Nova",
  "Quill",
  "Reef",
  "Sage",
  "Tasman",
  "Wren"
];
function defaultAgentName(requestId) {
  return AGENT_NAMES[parseInt(requestId.slice(0, 8), 16) % AGENT_NAMES.length];
}
__name(defaultAgentName, "defaultAgentName");
function agent(input2) {
  if (input2.agent_name === void 0)
    return defaultAgentName(input2.request_id);
  const name = typeof input2.agent_name === "string" ? input2.agent_name.trim() : "";
  return AGENT.test(name) ? name : null;
}
__name(agent, "agent");
async function orderRoute(request, ctx, orders, accountId, orderId) {
  if (!ACCOUNT_ID3.test(accountId)) throw new HttpError(404, "not found");
  const dir = ctx.dir;
  if (orderId !== void 0) {
    if (request.method !== "GET")
      return json({ error: "method not allowed" }, 405);
    await authorize(dir, ctx.identity, accountId, "account.read");
    if (!ORDER_ID.test(orderId)) return json({ error: "Order not found" }, 404);
    return json(await orders.status(accountId, orderId));
  }
  if (request.method !== "GET" && request.method !== "POST")
    return json({ error: "method not allowed" }, 405);
  await authorize(dir, ctx.identity, accountId, "boxes.buy");
  if (request.method === "GET")
    return json({ products: await orders.products(accountId) });
  const input2 = await body(request);
  if (typeof input2.request_id !== "string" || !ORDER_ID.test(input2.request_id))
    return json({ error: "A purchase request ID is required" }, 400);
  if (Object.keys(input2).some(
    (k) => !["sku", "agent_name", "request_id"].includes(k)
  ))
    return json({ error: "Only a product and an agent name are accepted" }, 400);
  if (typeof input2.sku !== "string" || !input2.sku)
    return json({ error: "Select an available product" }, 400);
  const agentName = agent(input2);
  if (!agentName) return json({ error: AGENT_ERROR }, 400);
  const made = await orders.create({
    accountId,
    uid: ctx.identity.uid,
    sku: input2.sku,
    agentName,
    requestId: input2.request_id
  });
  await audit(ctx, accountId, "order.create", made.order_id);
  return json(made, 201);
}
__name(orderRoute, "orderRoute");
var handleAccounts = /* @__PURE__ */ __name((request, ctx) => accountsRoute((c) => ordersFrom(c.checkout ?? {}))(request, ctx), "handleAccounts");

// worker/routes/activity.ts
var PATH = /^\/api\/accounts\/([a-z0-9]{6})\/activity$/;
var STAFF_ACTIONS = /* @__PURE__ */ new Set(["grant.set", "grant.remove", "order.adopt"]);
var BOX_TARGET = /^([bc][0-9a-hjkmnp-tv-z]{5})(?:\/|$)/;
var handleActivity = /* @__PURE__ */ __name(async (request, ctx) => {
  const m = PATH.exec(ctx.url.pathname);
  if (!m) return null;
  const id = m[1];
  if (!ACCOUNT_ID.test(id) || !ctx.dir) return json({ error: "not found" }, 404);
  const role = await authorize(ctx.dir, ctx.identity, id, "members.invite");
  if (request.method !== "GET")
    return json({ error: "method not allowed" }, 405);
  if (!ctx.db) return json({ activity: [] });
  const rows2 = (await ctx.db.prepare(
    "SELECT actor_uid, action, target, at FROM account_audit WHERE account_id = ? ORDER BY at DESC, id DESC LIMIT 50"
  ).bind(id).all()).results;
  const hidden = /* @__PURE__ */ new Set();
  if (role !== "owner") {
    for (const box of new Set(rows2.map((r) => r.target.match(BOX_TARGET)?.[1])))
      if (box && await blockedFrom(ctx.dir, id, box, ctx.identity.uid))
        hidden.add(box);
  }
  const names = /* @__PURE__ */ new Map();
  for (const p of await ctx.dir.members(id)) names.set(p.uid, p.name);
  const staff = /* @__PURE__ */ new Map();
  if (ctx.staffAccount && ctx.staffAccount !== id)
    for (const p of await ctx.dir.members(ctx.staffAccount))
      staff.set(p.uid, p.name.split(" ")[0]);
  return json({
    activity: rows2.filter((r) => !hidden.has(r.target.match(BOX_TARGET)?.[1] ?? "")).map((r) => {
      const byStaff = r.action.startsWith("staff.") || STAFF_ACTIONS.has(r.action) || staff.has(r.actor_uid) && !names.has(r.actor_uid);
      const who = byStaff ? `Arc Forge support${staff.get(r.actor_uid) ? ` (${staff.get(r.actor_uid)})` : ""}` : names.get(r.actor_uid) ?? "A former member";
      const target = r.target.replace(
        /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g,
        (uid) => names.get(uid) ?? uid
      );
      return {
        at: r.at,
        action: r.action.replace(/^staff\./, ""),
        target,
        by: who,
        staff: byStaff
      };
    })
  });
}, "handleActivity");

// worker/staff.ts
var SUPPORT_GROUP = "staff/support";
var STEP_UP_PREFIX = "/api/staff/high/";
var STEP_UP_SECONDS = 15 * 60;
var SKEW_SECONDS = 60;
function stepUpFresh(identity, now = Date.now()) {
  const t = identity.authTime;
  if (!t || !identity.amr?.includes("hwk")) return false;
  const age = now / 1e3 - t;
  return age >= -SKEW_SECONDS && age <= STEP_UP_SECONDS + SKEW_SECONDS;
}
__name(stepUpFresh, "stepUpFresh");
var MATRIX2 = {
  "staff.read": { roles: ["admin", "support"], stepUp: false },
  "staff.invite": { roles: ["admin", "support"], stepUp: false },
  "staff.access.ask": { roles: ["admin", "support"], stepUp: false },
  "staff.roles": { roles: ["admin"], stepUp: true },
  "staff.grants.read": { roles: ["admin"], stepUp: false },
  "staff.support.manage": { roles: ["admin"], stepUp: true },
  "staff.remove": { roles: ["admin"], stepUp: true },
  "staff.accounts.create": { roles: ["admin"], stepUp: true },
  "staff.boxes.build": { roles: ["admin"], stepUp: true },
  "staff.grants": { roles: ["admin"], stepUp: true }
};
function staffAllowed(role, action) {
  return MATRIX2[action].roles.includes(role);
}
__name(staffAllowed, "staffAllowed");
function needsStepUp(action) {
  return MATRIX2[action].stepUp;
}
__name(needsStepUp, "needsStepUp");
async function staffRoleOf(dir, staffAccount, uid) {
  if (!uid) return null;
  const role = await dir.roleOf(staffAccount, uid);
  if (role === "owner") return "admin";
  if (!role) return null;
  return await dir.inGroup(staffAccount, uid, SUPPORT_GROUP) ? "support" : null;
}
__name(staffRoleOf, "staffRoleOf");
async function authorizeStaff(dir, staffAccount, identity, action) {
  if (!dir || !staffAccount) throw new HttpError(404, "not found");
  const role = await staffRoleOf(dir, staffAccount, identity.uid);
  if (!role) throw new HttpError(404, "not found");
  if (!staffAllowed(role, action)) throw new HttpError(403, "forbidden");
  if (needsStepUp(action) && !identity.stepUp)
    throw new HttpError(403, "step-up needed");
  return role;
}
__name(authorizeStaff, "authorizeStaff");

// worker/routes/adoptions.ts
var ORIGIN = "staff-adoption";
var AGENT2 = /^[A-Za-z0-9][A-Za-z0-9 -]{0,39}$/;
var SKU = /^[a-z][a-z0-9-]{0,39}$/;
var EMAIL2 = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
var ACCOUNT_ID4 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var FIELDS = [
  "subscription_id",
  "email",
  "account_name",
  "account_id",
  "agent_name",
  "sku"
];
var LIST = "/api/staff/adoptions";
var ADOPT = "/api/staff/high/adoptions";
var handleAdoptions = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  if (path !== LIST && path !== ADOPT) return null;
  if (!ctx.dir || !ctx.staffAccount || !ctx.db || !ctx.checkout)
    return json({ error: "not found" }, 404);
  if (path === LIST) {
    await authorizeStaff(ctx.dir, ctx.staffAccount, ctx.identity, "staff.read");
    if (request.method !== "GET")
      return json({ error: "method not allowed" }, 405);
    const rows2 = await ctx.db.prepare(
      `SELECT o.id AS order_id, o.account_id, o.sku, o.agent_name,
                o.created_by IS NOT NULL AS owner_joined, o.paid_at,
                e.subscription_id, r.state, r.box_id
           FROM checkout_orders o
           JOIN stripe_events e ON e.event_id = 'adopt_' || o.id
           LEFT JOIN runner_orders r ON r.order_id = o.id
          WHERE o.origin = ? ORDER BY o.created_at`
    ).bind(ORIGIN).all();
    return json({ adoptions: rows2.results });
  }
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    "staff.boxes.build"
  );
  if (request.method !== "POST")
    return json({ error: "method not allowed" }, 405);
  let input2;
  try {
    input2 = await request.json();
  } catch {
    throw new HttpError(400, "Send JSON");
  }
  if (!input2 || typeof input2 !== "object" || Object.keys(input2).some((k) => !FIELDS.includes(k)))
    throw new HttpError(400, "Only " + FIELDS.join(", "));
  const email = typeof input2.email === "string" ? input2.email.trim().toLowerCase() : "";
  const name = accountName2(input2.account_name);
  const agent2 = typeof input2.agent_name === "string" ? input2.agent_name.trim() : "";
  const sku = typeof input2.sku === "string" ? input2.sku : "";
  const subId = typeof input2.subscription_id === "string" ? input2.subscription_id : "";
  const existing = typeof input2.account_id === "string" ? input2.account_id : null;
  if (existing !== null) {
    if (!ACCOUNT_ID4.test(existing) || "email" in input2 || "account_name" in input2)
      throw new HttpError(400, "Give an account ID, or an email and a name");
  } else {
    if (!EMAIL2.test(email) || email.length > 254)
      throw new HttpError(400, "Give one email address");
    if (!name) throw new HttpError(400, "Give an account name");
  }
  if (!AGENT2.test(agent2))
    throw new HttpError(
      400,
      "Name the agent with 1 to 40 letters, digits, spaces or dashes"
    );
  if (!SKU.test(sku)) throw new HttpError(400, "Give a product");
  let sub;
  try {
    sub = await readSubscription(ctx.checkout, subId);
  } catch (e) {
    if (e instanceof Rejection) return json({ error: e.message }, e.status);
    throw e;
  }
  if (!sub.active) return json({ error: "The subscription is not active" }, 409);
  if (sub.items !== 1 || sub.quantity !== 1)
    return json({ error: "The subscription must hold one price, once" }, 409);
  const taken = await ctx.db.prepare(
    "SELECT order_id FROM stripe_events WHERE subscription_id = ? LIMIT 1"
  ).bind(sub.id).first();
  if (taken || sub.orderId)
    return json({ error: "The subscription already belongs to an order" }, 409);
  let account2;
  let buyer = null;
  if (existing !== null) {
    const owner2 = (await ctx.dir.members(existing)).find(
      (m) => m.role === "owner"
    );
    if (!owner2) return json({ error: "The account has no Owner yet" }, 409);
    account2 = { id: existing };
    buyer = owner2.uid;
  } else account2 = await ctx.dir.createAccountFor(email, name);
  const orderId = crypto.randomUUID();
  const now = Date.now();
  await ctx.db.batch([
    ctx.db.prepare(
      "INSERT INTO checkout_orders (id, capability_hash, sku, price_id, created_at, origin, account_id, created_by, agent_name, account_name, paid_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    ).bind(
      orderId,
      ORIGIN,
      sku,
      sub.priceId,
      now,
      ORIGIN,
      account2.id,
      buyer,
      agent2,
      existing === null ? name : null,
      sub.paid ? now : null
    ),
    ctx.db.prepare(
      "INSERT INTO stripe_events (event_id, order_id, subscription_id, received_at) VALUES (?, ?, ?, ?)"
    ).bind("adopt_" + orderId, orderId, sub.id, now)
  ]);
  await audit(ctx, account2.id, "order.adopt", orderId + " " + sub.id);
  return json(
    {
      order_id: orderId,
      account_id: account2.id,
      stripe: {
        subscription: { id: sub.id, metadata: { order_id: orderId } },
        price: { id: sub.priceId, metadata: { sku } }
      }
    },
    201
  );
}, "handleAdoptions");
async function claimAdoptedOrders(db, uid, accounts, dir) {
  if (!db) return;
  const owned = accounts.filter((a) => a.role === "owner");
  for (const a of owned) {
    const open2 = await db.prepare(
      `SELECT o.id AS order_id, r.box_id FROM checkout_orders o
           LEFT JOIN runner_orders r ON r.order_id = o.id
          WHERE o.account_id = ? AND o.origin = ? AND o.created_by IS NULL`
    ).bind(a.id, ORIGIN).all();
    if (!open2.results.length) continue;
    try {
      for (const o of open2.results)
        if (dir && o.box_id)
          await dir.setBoxUser(a.id, o.box_id, uid, "administer");
    } catch {
      continue;
    }
    await db.prepare(
      "UPDATE checkout_orders SET created_by = ? WHERE account_id = ? AND origin = ? AND created_by IS NULL"
    ).bind(uid, a.id, ORIGIN).run();
  }
}
__name(claimAdoptedOrders, "claimAdoptedOrders");

// worker/routes/backups.ts
var BOX = "([bc][0-9a-hjkmnp-tv-z]{5})";
var POINT_KEY = /^\d{8}T\d{6}Z-[0-9a-f]{8}\.tar\.gz$/;
var POINT = "(\\d{8}T\\d{6}Z-[0-9a-f]{8}\\.tar\\.gz)";
var UUID2 = "([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})";
var LIST2 = /^\/api\/backups$/;
var SCHEDULE = new RegExp(`^/api/backups/${BOX}$`);
var NOW = new RegExp(`^/api/backups/${BOX}/now$`);
var RESTORE = new RegExp(`^/api/backups/${BOX}/restore$`);
var ONE = new RegExp(`^/api/backups/${BOX}/${POINT}$`);
var EXPORT = new RegExp(`^/api/claws/${BOX}/export$`);
var DOWNLOAD = new RegExp(`^/api/claws/${BOX}/export/${UUID2}$`);
var UPDATE = new RegExp(`^/api/claws/${BOX}/update$`);
var IMPORT = new RegExp(`^/api/claws/${BOX}/import$`);
var IMPORT_PART = new RegExp(
  `^/api/claws/${BOX}/import/${UUID2}/(\\d{1,5})$`
);
var IMPORT_DONE = new RegExp(`^/api/claws/${BOX}/import/${UUID2}/done$`);
var IMPORT_MAX_BYTES = 5 * 1024 ** 3;
var IMPORT_PART_BYTES = 32 * 1024 * 1024;
var MAX_PARTS = Math.ceil(IMPORT_MAX_BYTES / IMPORT_PART_BYTES);
var UPLOAD_LIFE_MS = 24 * 60 * 60 * 1e3;
var EXPORT_LIFE_MS = 24 * 60 * 60 * 1e3;
var BadRequest = class extends Error {
  static {
    __name(this, "BadRequest");
  }
};
async function body2(request) {
  let value;
  try {
    value = await request.json();
  } catch {
    value = null;
  }
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new BadRequest("send a JSON object");
  return value;
}
__name(body2, "body");
function only(value, keys) {
  if (Object.keys(value).some((k) => !keys.includes(k)))
    throw new BadRequest("unknown field");
}
__name(only, "only");
async function managedBox(ctx, boxId) {
  const record = parseClaws(await ctx.claws.get("claws")).find(
    (r) => r.name === boxId && r.account
  );
  if (!record || !ctx.dir) throw new HttpError(404, "not found");
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    record.account,
    record.name,
    "boxes.backups.manage"
  );
  return record;
}
__name(managedBox, "managedBox");
async function openRequest(db, boxId) {
  await db.prepare(
    `UPDATE backup_requests SET state = 'failed', updated_at = ?1
        WHERE box_id = ?2 AND state = 'uploading' AND updated_at < ?3`
  ).bind(Date.now(), boxId, Date.now() - UPLOAD_LIFE_MS).run();
  return db.prepare(
    `SELECT id, kind, state FROM backup_requests
        WHERE box_id = ? AND state IN ('uploading', 'queued', 'running') LIMIT 1`
  ).bind(boxId).first();
}
__name(openRequest, "openRequest");
async function ask(ctx, db, record, kind, point = null, start2) {
  const open2 = await openRequest(db, record.name);
  if (open2)
    return json(
      {
        error: "Another job (a backup or an update) is still running on this box. Try again when it ends."
      },
      409
    );
  const id = crypto.randomUUID();
  const now = Date.now();
  const extra = start2 ? await start2(id) : {};
  await db.prepare(
    `INSERT INTO backup_requests
         (id, account_id, box_id, kind, point, state, requested_by, requested_at, updated_at, object)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).bind(
    id,
    record.account,
    record.name,
    kind,
    point,
    start2 ? "uploading" : "queued",
    ctx.identity.uid ?? "",
    now,
    now,
    start2 ? importObject(record.name, id) : null
  ).run();
  await audit(
    ctx,
    record.account,
    kind === "update" ? "box.update" : `backup.${kind}`,
    point ? `${record.name}/${point}` : record.name
  );
  if (start2) return json({ request: id, state: "uploading", ...extra }, 201);
  return json({ request: id, state: "queued" }, 202);
}
__name(ask, "ask");
var importObject = /* @__PURE__ */ __name((box, id) => `imports/${box}/${id}.tar.gz`, "importObject");
function startImport(ctx, db, record, value) {
  only(value, ["bytes"]);
  const { bytes } = value;
  if (typeof bytes !== "number" || !Number.isInteger(bytes) || bytes < 1)
    throw new BadRequest('send {"bytes": the archive size}');
  if (bytes > IMPORT_MAX_BYTES)
    return Promise.resolve(
      json({ error: "The archive is larger than 5 GB." }, 413)
    );
  const exports = ctx.exports;
  if (!exports) throw new HttpError(404, "not found");
  return ask(ctx, db, record, "import", null, async (id) => {
    const upload = await exports.createMultipartUpload(
      importObject(record.name, id),
      { httpMetadata: { contentType: "application/gzip" } }
    );
    return { upload: upload.uploadId, part_bytes: IMPORT_PART_BYTES };
  });
}
__name(startImport, "startImport");
async function uploading(db, box, id) {
  const row = await db.prepare(
    `SELECT state, object FROM backup_requests
        WHERE id = ? AND box_id = ? AND kind = 'import'`
  ).bind(id, box).first();
  if (!row) throw new HttpError(404, "not found");
  if (row.state !== "uploading") throw new BadRequest("this upload is finished");
  return row.object;
}
__name(uploading, "uploading");
async function putImportPart(ctx, db, record, id, n, request) {
  const exports = ctx.exports;
  if (!exports) throw new HttpError(404, "not found");
  const uploadId = ctx.url.searchParams.get("upload") ?? "";
  const length = Number(request.headers.get("content-length") ?? "NaN");
  if (n < 1 || n > MAX_PARTS) throw new BadRequest(`part is 1 to ${MAX_PARTS}`);
  if (!uploadId || uploadId.length > 1024)
    throw new BadRequest("name the upload");
  if (!Number.isInteger(length) || length < 1 || length > IMPORT_PART_BYTES)
    throw new BadRequest("a part is 1 byte to 32 MiB");
  const key = await uploading(db, record.name, id);
  const bytes = await request.arrayBuffer();
  if (bytes.byteLength !== length) throw new BadRequest("send the whole part");
  const part = await exports.resumeMultipartUpload(key, uploadId).uploadPart(n, bytes);
  return json({ part: part.partNumber, etag: part.etag });
}
__name(putImportPart, "putImportPart");
async function finishImport(ctx, db, record, id, value) {
  const exports = ctx.exports;
  if (!exports) throw new HttpError(404, "not found");
  only(value, ["upload", "parts"]);
  const { upload, parts } = value;
  if (typeof upload !== "string" || !upload || upload.length > 1024)
    throw new BadRequest("name the upload");
  if (!Array.isArray(parts) || parts.length < 1 || parts.length > MAX_PARTS)
    throw new BadRequest("parts is a list of {part, etag}");
  const list2 = parts.map((p, i) => {
    const { part, etag } = p ?? {};
    if (part !== i + 1 || typeof etag !== "string" || etag.length > 256)
      throw new BadRequest("parts is a list of {part, etag}, in order");
    return { partNumber: part, etag };
  });
  const key = await uploading(db, record.name, id);
  const done2 = await exports.resumeMultipartUpload(key, upload).complete(list2);
  if (done2.size > IMPORT_MAX_BYTES) {
    await exports.delete(key);
    await db.prepare(
      `UPDATE backup_requests SET state = 'failed', updated_at = ? WHERE id = ?`
    ).bind(Date.now(), id).run();
    return json({ error: "The archive is larger than 5 GB." }, 413);
  }
  await db.prepare(
    `UPDATE backup_requests SET state = 'queued', updated_at = ?
        WHERE id = ? AND state = 'uploading'`
  ).bind(Date.now(), id).run();
  await audit(ctx, record.account, "backup.import", `${record.name}/${id}`);
  return json({ request: id, state: "queued" }, 202);
}
__name(finishImport, "finishImport");
function report(text3) {
  if (!text3) return null;
  try {
    const value = JSON.parse(text3);
    return typeof value === "object" && value && !Array.isArray(value) ? value : null;
  } catch {
    return null;
  }
}
__name(report, "report");
function points(text3) {
  if (!text3) return [];
  try {
    const list2 = JSON.parse(text3);
    return Array.isArray(list2) ? list2 : [];
  } catch {
    return [];
  }
}
__name(points, "points");
async function list(ctx, db) {
  if (!ctx.dir || !ctx.identity.uid) return json({ error: "not found" }, 404);
  const managed = new Set(
    (await ctx.dir.accountsOf(ctx.identity.uid)).filter((a) => a.role === "owner" || a.role === "admin").map((a) => a.id)
  );
  const mine = parseClaws(await ctx.claws.get("claws")).filter(
    (r) => r.account && managed.has(r.account)
  );
  const blocked = await Promise.all(
    mine.map((r) => blockedFrom(ctx.dir, r.account, r.name, ctx.identity.uid))
  );
  const boxes = mine.filter((_, i) => !blocked[i]).sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name));
  const out = [];
  for (const r of boxes) {
    const seen = await db.prepare("SELECT state, points FROM box_backups WHERE box_id = ?").bind(r.name).first();
    const recent = await db.prepare(
      `SELECT id, kind, point, state, updated_at, object, report FROM backup_requests
          WHERE box_id = ? ORDER BY requested_at DESC LIMIT 20`
    ).bind(r.name).all();
    const rows2 = recent.results;
    const open2 = rows2.find(
      (q) => q.state === "uploading" || q.state === "queued" || q.state === "running"
    );
    const imported = rows2.find((q) => q.kind === "import");
    const restore = rows2.find((q) => q.kind === "restore");
    const exported = rows2.find((q) => q.kind === "export");
    const updated = rows2.find((q) => q.kind === "update");
    out.push({
      claw: r.name,
      label: r.label || r.name,
      // Every plan has backups, on by default (Samuel, 11 November 2026).
      state: seen?.state ?? "on",
      every: "6 h",
      keeps: "7 daily, 4 weekly, 12 monthly",
      points: points(seen?.points),
      importAvailable: Boolean(ctx.exports),
      ...open2 ? { job: { kind: open2.kind, state: open2.state } } : {},
      ...restore && restore.point ? {
        restore: {
          state: restore.state === "done" ? "done" : restore.state === "failed" ? "failed" : "running",
          point: restore.point,
          at: new Date(restore.updated_at).toISOString()
        }
      } : {},
      ...exported ? {
        export: {
          id: exported.id,
          state: exported.state === "done" && Date.now() - exported.updated_at > EXPORT_LIFE_MS ? "expired" : exported.state,
          at: new Date(exported.updated_at).toISOString()
        }
      } : {},
      ...updated ? {
        update: {
          state: updated.state,
          at: new Date(updated.updated_at).toISOString()
        }
      } : {},
      ...imported ? {
        import: {
          id: imported.id,
          state: imported.state,
          at: new Date(imported.updated_at).toISOString(),
          ...imported.report ? { report: report(imported.report) } : {}
        }
      } : {}
    });
  }
  return json(out);
}
__name(list, "list");
async function download(ctx, db, record, requestId) {
  const row = await db.prepare(
    `SELECT state, updated_at, object FROM backup_requests
        WHERE id = ? AND box_id = ? AND kind = 'export'`
  ).bind(requestId, record.name).first();
  if (!row || row.state !== "done" || !row.object || Date.now() - row.updated_at > EXPORT_LIFE_MS || !ctx.exports)
    throw new HttpError(404, "not found");
  const file = await ctx.exports.get(row.object);
  if (!file) throw new HttpError(404, "not found");
  await audit(
    ctx,
    record.account,
    "backup.download",
    `${record.name}/${requestId}`
  );
  return new Response(file.body, {
    headers: {
      "content-type": "application/gzip",
      "content-disposition": `attachment; filename="${record.name}-openclaw-backup.tar.gz"`,
      "cache-control": "no-store",
      "x-content-type-options": "nosniff"
    }
  });
}
__name(download, "download");
var notYet = /* @__PURE__ */ __name(() => json(
  {
    error: "Deleting backups is not available yet. Old backups are removed on schedule: 7 daily, 4 weekly, 12 monthly."
  },
  501
), "notYet");
var handleBackups = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  const m = {
    list: LIST2.exec(path),
    schedule: SCHEDULE.exec(path),
    now: NOW.exec(path),
    restore: RESTORE.exec(path),
    one: ONE.exec(path),
    exp: EXPORT.exec(path),
    dl: DOWNLOAD.exec(path),
    update: UPDATE.exec(path),
    imp: IMPORT.exec(path),
    part: IMPORT_PART.exec(path),
    impDone: IMPORT_DONE.exec(path)
  };
  if (!Object.values(m).some(Boolean)) return null;
  if (!ctx.db || !ctx.dir) return json({ error: "not connected" }, 404);
  const db = ctx.db;
  const method = request.method;
  try {
    if (m.list) {
      if (method !== "GET") return json({ error: "method not allowed" }, 405);
      return await list(ctx, db);
    }
    if (m.dl) {
      if (method !== "GET") return json({ error: "method not allowed" }, 405);
      return await download(ctx, db, await managedBox(ctx, m.dl[1]), m.dl[2]);
    }
    if (m.schedule) {
      const record = await managedBox(ctx, m.schedule[1]);
      if (method === "DELETE") return notYet();
      if (method !== "POST") return json({ error: "method not allowed" }, 405);
      const value = await body2(request);
      only(value, ["on"]);
      if (typeof value.on !== "boolean")
        throw new BadRequest('send {"on": true | false}');
      return await ask(ctx, db, record, value.on ? "on" : "off");
    }
    if (m.one) {
      if (method !== "DELETE") return json({ error: "method not allowed" }, 405);
      await managedBox(ctx, m.one[1]);
      return notYet();
    }
    if (m.part) {
      if (method !== "PUT") return json({ error: "method not allowed" }, 405);
      const record = await managedBox(ctx, m.part[1]);
      return await putImportPart(
        ctx,
        db,
        record,
        m.part[2],
        Number(m.part[3]),
        request
      );
    }
    if (method !== "POST") return json({ error: "method not allowed" }, 405);
    if (m.imp) {
      const record = await managedBox(ctx, m.imp[1]);
      return await startImport(ctx, db, record, await body2(request));
    }
    if (m.impDone) {
      const record = await managedBox(ctx, m.impDone[1]);
      return await finishImport(
        ctx,
        db,
        record,
        m.impDone[2],
        await body2(request)
      );
    }
    if (m.now) return await ask(ctx, db, await managedBox(ctx, m.now[1]), "now");
    if (m.exp)
      return await ask(ctx, db, await managedBox(ctx, m.exp[1]), "export");
    if (m.update)
      return await ask(ctx, db, await managedBox(ctx, m.update[1]), "update");
    await managedBox(ctx, m.restore[1]);
    return json(
      {
        error: "Restore is not in the console yet. Contact Arc Forge support and name the backup time; we restore it for you."
      },
      501
    );
  } catch (e) {
    if (e instanceof BadRequest) return json({ error: e.message }, 400);
    throw e;
  }
}, "handleBackups");

// worker/routes/billing.ts
var ACCOUNT_ID5 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var CONFIGURATION = /^bpc_[A-Za-z0-9]{1,64}$/;
function portalFrom(env) {
  const live = keyMode(env.STRIPE_SECRET_KEY);
  if (live === null || !CONFIGURATION.test(env.PORTAL_CONFIGURATION || "") || !env.CHECKOUT_ORIGIN)
    return null;
  const stripe = new stripe_esm_worker_default(env.STRIPE_SECRET_KEY, {
    httpClient: stripe_esm_worker_default.createFetchHttpClient(),
    maxNetworkRetries: 0,
    timeout: 1e4
  });
  return {
    async customerOf(sessionId) {
      const session = await stripe.checkout.sessions.retrieve(sessionId);
      if (session.livemode !== live) return null;
      return typeof session.customer === "string" ? session.customer : session.customer?.id ?? null;
    },
    async open(customer, returnUrl) {
      const portal = await stripe.billingPortal.sessions.create({
        customer,
        configuration: env.PORTAL_CONFIGURATION,
        return_url: returnUrl
      });
      return portal.url;
    }
  };
}
__name(portalFrom, "portalFrom");
function billingRoute(portal) {
  const route2 = /* @__PURE__ */ __name(async (request, ctx) => {
    const m = /^\/api\/accounts\/([^/]+)\/billing\/portal$/.exec(
      ctx.url.pathname
    );
    if (!m) return null;
    const accountId = m[1];
    if (!ACCOUNT_ID5.test(accountId)) throw new HttpError(404, "not found");
    if (request.method !== "POST")
      return json({ error: "method not allowed" }, 405);
    if (!ctx.dir || !ctx.db) return json({ error: "not connected" }, 404);
    await authorize(ctx.dir, ctx.identity, accountId, "billing.manage");
    const port = portal(ctx);
    if (!port) return json({ error: "Billing is not connected yet" }, 503);
    let input2;
    try {
      input2 = await request.json();
    } catch {
      input2 = {};
    }
    const keys = input2 && typeof input2 === "object" ? Object.keys(input2) : [];
    const wanted = input2?.order_id;
    if (!input2 || typeof input2 !== "object" || Array.isArray(input2) || keys.some((k) => k !== "order_id") || wanted !== void 0 && typeof wanted !== "string")
      return json({ error: "Only a box is accepted" }, 400);
    const orders = (await ctx.db.prepare(
      "SELECT id, sku, agent_name, session_id FROM checkout_orders WHERE account_id = ? AND paid_at IS NOT NULL AND session_id IS NOT NULL ORDER BY paid_at"
    ).bind(accountId).all()).results;
    if (!orders.length) return json({ error: "No paid box yet" }, 404);
    const order = wanted !== void 0 ? orders.find((o) => o.id === wanted) : orders.length === 1 ? orders[0] : void 0;
    if (!order) {
      if (wanted !== void 0) throw new HttpError(404, "not found");
      return json(
        {
          error: "Pick a box",
          boxes: orders.map((o) => ({
            order_id: o.id,
            sku: o.sku,
            name: o.agent_name
          }))
        },
        409
      );
    }
    const customer = await port.customerOf(order.session_id);
    if (!customer) return json({ error: "Billing is not connected yet" }, 503);
    const env = ctx.checkout ?? {};
    const url = await port.open(customer, env.CHECKOUT_ORIGIN + "/billing");
    if (new URL(url).origin !== "https://billing.stripe.com")
      return json({ error: "Billing is not connected yet" }, 503);
    await audit(ctx, accountId, "billing.portal", order.id);
    return json({ url });
  }, "route");
  return route2;
}
__name(billingRoute, "billingRoute");
var handleBilling = /* @__PURE__ */ __name((request, ctx) => billingRoute((c) => portalFrom(c.checkout ?? {}))(
  request,
  ctx
), "handleBilling");

// worker/routes/boxes.ts
var ACCOUNT = "(c[0-9a-hjkmnp-tv-z]{5})";
var BOX2 = "([bc][0-9a-hjkmnp-tv-z]{5})";
var UID2 = "([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})";
var LIST3 = new RegExp(`^/api/accounts/${ACCOUNT}/boxes$`);
var USER = new RegExp(
  `^/api/accounts/${ACCOUNT}/boxes/${BOX2}/(users|blocked)/${UID2}$`
);
var LEVELS = ["operate", "administer"];
async function accountBoxes(ctx, accountId) {
  const records = parseClaws(await ctx.claws.get("claws"));
  return records.filter((r) => r.account === accountId).sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name));
}
__name(accountBoxes, "accountBoxes");
async function boxesOn(dir, uid, records) {
  const accounts = new Set((await dir.accountsOf(uid)).map((a) => a.id));
  const mine = records.filter((r) => r.account && accounts.has(r.account));
  const lists = await Promise.all(
    mine.map((r) => dir.boxUsers(r.account, r.name))
  );
  const on = mine.filter((_, i) => lists[i].some((u) => u.uid === uid));
  const blocked = await Promise.all(
    on.map((r) => dir.inGroup(r.account, uid, blockedPath(r.name)))
  );
  return on.filter((_, i) => !blocked[i]);
}
__name(boxesOn, "boxesOn");
function view(r, users, blocked) {
  return {
    id: r.name,
    label: r.label || r.name,
    url: `https://${r.hostname}/`,
    ...r.status ? { status: r.status } : {},
    ...users ? { users } : {},
    ...blocked ? { blocked } : {}
  };
}
__name(view, "view");
async function readLevel(request) {
  let body6;
  try {
    body6 = await request.json();
  } catch {
    throw new BadRequest2('send {"level": "operate" | "administer"}');
  }
  const level = body6?.level;
  if (typeof body6 !== "object" || body6 === null || Object.keys(body6).some((k) => k !== "level") || !LEVELS.includes(level))
    throw new BadRequest2('send {"level": "operate" | "administer"}');
  return level;
}
__name(readLevel, "readLevel");
var BadRequest2 = class extends Error {
  static {
    __name(this, "BadRequest");
  }
};
async function queueUsers(ctx, accountId, boxId) {
  await ctx.queue?.send({
    schema_version: 1,
    source: "console",
    kind: "box.users",
    account_id: accountId,
    box_id: boxId,
    request_id: crypto.randomUUID()
  });
}
__name(queueUsers, "queueUsers");
var handleBoxes = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  const list2 = LIST3.exec(path);
  const user = list2 ? null : USER.exec(path);
  if (!list2 && !user) return null;
  if (!ctx.dir) return json({ error: "not connected" }, 404);
  const dir = ctx.dir;
  try {
    if (list2) {
      if (request.method !== "GET")
        return json({ error: "method not allowed" }, 405);
      const accountId2 = list2[1];
      const role = await authorize(dir, ctx.identity, accountId2, "boxes.read");
      const records = await accountBoxes(ctx, accountId2);
      const [lists, blocked] = await Promise.all([
        Promise.all(records.map((r) => dir.boxUsers(accountId2, r.name))),
        Promise.all(
          records.map((r) => dir.groupMemberIds(accountId2, blockedPath(r.name)))
        )
      ]);
      const me = ctx.identity.uid;
      const open2 = records.map((r, i) => ({ r, users: lists[i], blocked: blocked[i] })).filter((b) => role === "owner" || !b.blocked.includes(me));
      if (role === "owner" || role === "admin")
        return json({
          boxes: open2.map((b) => view(b.r, b.users, b.blocked))
        });
      return json({
        boxes: open2.filter((b) => b.users.some((u) => u.uid === me)).map((b) => view(b.r))
      });
    }
    const [, accountId, boxId, list22, uid] = user;
    if (request.method !== "PUT" && request.method !== "DELETE")
      return json({ error: "method not allowed" }, 405);
    const caller = await authorizeBox(
      dir,
      ctx.identity,
      accountId,
      boxId,
      "boxes.users.manage"
    );
    if (!(await accountBoxes(ctx, accountId)).some((r) => r.name === boxId))
      throw new HttpError(404, "not found");
    const blockedGroup = blockedPath(boxId);
    if (list22 === "blocked") {
      const on = request.method === "PUT";
      const target = await dir.roleOf(accountId, uid);
      if (!target) throw new HttpError(404, "not found");
      if (!mayBlock(caller, target, uid === ctx.identity.uid))
        throw new HttpError(403, "forbidden");
      if (on) await dir.setBoxUser(accountId, boxId, uid, null);
      await dir.setInGroup(accountId, uid, blockedGroup, on);
      await audit(
        ctx,
        accountId,
        on ? "box.block" : "box.unblock",
        `${boxId}/${uid}`
      );
      await queueUsers(ctx, accountId, boxId);
      return json({ box: boxId, uid, blocked: on, applied: false });
    }
    const level = request.method === "PUT" ? await readLevel(request) : null;
    if (level && await dir.inGroup(accountId, uid, blockedGroup))
      throw new ConflictError(
        "This person is on the box no-access list. Unblock them first."
      );
    await dir.setBoxUser(accountId, boxId, uid, level);
    await audit(
      ctx,
      accountId,
      level ? `box.user.${level}` : "box.user.remove",
      `${boxId}/${uid}`
    );
    await queueUsers(ctx, accountId, boxId);
    return json({ box: boxId, uid, level, applied: false });
  } catch (e) {
    if (e instanceof BadRequest2) return json({ error: e.message }, 400);
    throw e;
  }
}, "handleBoxes");

// worker/routes/credits.ts
var ACCOUNT_ID6 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
function topUpsFrom(env) {
  return {
    packs: /* @__PURE__ */ __name(async () => packs(env).map(({ sku, label, price_cents }) => ({
      sku,
      label,
      price_cents
    })), "packs"),
    create: /* @__PURE__ */ __name((input2) => createTopUp(env, input2), "create")
  };
}
__name(topUpsFrom, "topUpsFrom");
function creditsRoute(topUps) {
  const route2 = /* @__PURE__ */ __name(async (request, ctx) => {
    const m = ctx.url.pathname.match(/^\/api\/accounts\/([^/]+)\/topups$/);
    if (!m) return null;
    if (!ctx.dir || !ctx.identity.uid)
      return json({ error: "not connected" }, 404);
    const accountId = m[1];
    if (!ACCOUNT_ID6.test(accountId)) throw new HttpError(404, "not found");
    if (request.method !== "GET" && request.method !== "POST")
      return json({ error: "method not allowed" }, 405);
    await authorize(ctx.dir, ctx.identity, accountId, "boxes.buy");
    try {
      const port = topUps(ctx);
      if (request.method === "GET") return json({ packs: await port.packs() });
      let input2 = null;
      try {
        input2 = await request.json();
      } catch {
        input2 = null;
      }
      if (!input2 || typeof input2 !== "object" || Array.isArray(input2) || Object.keys(input2).some((k) => k !== "sku") || typeof input2.sku !== "string")
        return json({ error: "Only a credit pack is accepted" }, 400);
      const made = await port.create({
        accountId,
        uid: ctx.identity.uid,
        sku: input2.sku
      });
      await audit(ctx, accountId, "topup.create", made.topup_id);
      return json(made, 201);
    } catch (e) {
      if (e instanceof Rejection) return json({ error: e.message }, e.status);
      throw e;
    }
  }, "route");
  return route2;
}
__name(creditsRoute, "creditsRoute");
var handleCredits = /* @__PURE__ */ __name((request, ctx) => creditsRoute((c) => topUpsFrom(c.checkout ?? {}))(
  request,
  ctx
), "handleCredits");

// worker/routes/grants.ts
var ACCOUNT_ID7 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var NAME2 = /^[a-z][a-z0-9-]{0,39}$/;
var handleGrants = /* @__PURE__ */ __name(async (request, ctx) => {
  const match = /^\/api\/staff\/(high\/)?accounts\/([^/]+)\/grants(?:\/([^/]+))?$/.exec(
    ctx.url.pathname
  );
  if (!match) return null;
  const [, high, accountId, sku] = match;
  if (!ctx.dir || !ctx.staffAccount || !ctx.db)
    return json({ error: "not found" }, 404);
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    high ? "staff.grants" : "staff.grants.read"
  );
  if (!ACCOUNT_ID7.test(accountId)) throw new HttpError(404, "not found");
  if (!high) {
    if (sku !== void 0 || request.method !== "GET")
      return json({ error: "method not allowed" }, 405);
    const rows2 = await ctx.db.prepare(
      "SELECT sku, promotion, granted_by, granted_at FROM account_grants WHERE account_id = ? ORDER BY sku"
    ).bind(accountId).all();
    return json({ grants: rows2.results });
  }
  if (sku === void 0 || !NAME2.test(sku))
    throw new HttpError(404, "not found");
  if (request.method === "DELETE") {
    await ctx.db.prepare("DELETE FROM account_grants WHERE account_id = ? AND sku = ?").bind(accountId, sku).run();
    await audit(ctx, accountId, "grant.remove", sku);
    return json({ ok: true });
  }
  if (request.method !== "PUT")
    return json({ error: "method not allowed" }, 405);
  let input2;
  try {
    input2 = await request.json();
  } catch {
    input2 = null;
  }
  const promotion = input2 && typeof input2 === "object" ? input2.promotion : null;
  if (typeof promotion !== "string" || !NAME2.test(promotion) || Object.keys(input2).length !== 1)
    throw new HttpError(400, "Give one promotion name");
  const known = coupons(ctx.checkout ?? {})[promotion];
  if (!known || !known.products.includes(sku))
    throw new HttpError(400, "That promotion does not cover this product");
  await ctx.db.prepare(
    "INSERT INTO account_grants (account_id, sku, promotion, granted_by, granted_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(account_id, sku) DO UPDATE SET promotion = excluded.promotion, granted_by = excluded.granted_by, granted_at = excluded.granted_at"
  ).bind(accountId, sku, promotion, ctx.identity.uid ?? "", Date.now()).run();
  await audit(ctx, accountId, "grant.set", sku + " " + promotion);
  return json({ ok: true });
}, "handleGrants");

// worker/routes/local-gateways.ts
var route = /^\/api\/accounts\/([a-zA-Z0-9_-]+)\/local-gateways(?:\/([0-9a-f-]{36}))?$/;
function decode2(value, size) {
  if (!/^[A-Za-z0-9_-]+$/.test(value)) throw new Error("invalid encoding");
  const bytes = Uint8Array.from(
    atob(value.replaceAll("-", "+").replaceAll("_", "/")),
    (char) => char.charCodeAt(0)
  );
  if (bytes.length !== size || btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "") !== value)
    throw new Error("invalid encoding");
  return bytes;
}
__name(decode2, "decode");
var handleLocalGateways = /* @__PURE__ */ __name(async (request, ctx) => {
  const match = route.exec(ctx.url.pathname);
  if (!match) return null;
  const [, account2, id] = match;
  const { db, dir, identity } = ctx;
  if (!db || !dir || !identity.uid) return json({ error: "not found" }, 404);
  if (request.method === "GET" && !id) {
    await authorize(dir, identity, account2, "boxes.read");
    const { results } = await db.prepare(
      "SELECT id, name, paired_at FROM local_gateways WHERE account_id = ? AND revoked_at IS NULL ORDER BY paired_at DESC"
    ).bind(account2).all();
    return json(results);
  }
  if (request.method === "POST" && !id) {
    await authorize(dir, identity, account2, "local-gateways.manage");
    const now = Date.now();
    const pairing = crypto.randomUUID();
    await db.prepare(
      "DELETE FROM local_gateway_pairings WHERE expires_at <= ? AND id NOT IN (SELECT id FROM local_gateways)"
    ).bind(now).run();
    await db.prepare(
      "INSERT INTO local_gateway_pairings (id, account_id, owner_id, expires_at) VALUES (?, ?, ?, ?)"
    ).bind(pairing, account2, identity.uid, now + 5 * 6e4).run();
    return json({ pairing, account: account2 }, 201);
  }
  if (request.method === "PUT" && id) {
    await authorize(dir, identity, account2, "local-gateways.manage");
    let key;
    let name;
    try {
      const proof = await request.json();
      if (proof.version !== 1 || typeof proof.key !== "string" || typeof proof.signature !== "string" || typeof proof.name !== "string" || !/^[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,63}$/.test(proof.name))
        return json({ error: "Invalid pairing response." }, 400);
      key = proof.key;
      name = proof.name;
      const publicKey = await crypto.subtle.importKey(
        "raw",
        decode2(key, 32),
        "Ed25519",
        false,
        ["verify"]
      );
      const challenge = new TextEncoder().encode(
        JSON.stringify(["arcforge-local-v1", account2, id, name])
      );
      if (!await crypto.subtle.verify(
        "Ed25519",
        publicKey,
        decode2(proof.signature, 64),
        challenge
      ))
        return json({ error: "Invalid pairing response." }, 400);
    } catch {
      return json({ error: "Invalid pairing response." }, 400);
    }
    const now = Date.now();
    const result = await db.prepare(
      `INSERT OR IGNORE INTO local_gateways
        (id, account_id, name, connector_key, paired_at)
       SELECT id, account_id, ?, ?, ? FROM local_gateway_pairings
       WHERE id = ? AND account_id = ? AND owner_id = ? AND expires_at > ?`
    ).bind(name, key, now, id, account2, identity.uid, now).run();
    if (!result.meta.changes)
      return json(
        {
          error: "Pairing expired or already used, or this connector is already paired."
        },
        409
      );
    return json({ id, name, paired_at: now }, 201);
  }
  if (request.method === "DELETE" && id) {
    await authorize(dir, identity, account2, "local-gateways.manage");
    const result = await db.prepare(
      "UPDATE local_gateways SET revoked_at = ? WHERE id = ? AND account_id = ? AND revoked_at IS NULL"
    ).bind(Date.now(), id, account2).run();
    if (!result.meta.changes) return json({ error: "not found" }, 404);
    return json({ disconnected: true });
  }
  return json({ error: "method not allowed" }, 405);
}, "handleLocalGateways");

// worker/routes/me-account.ts
var CLIENT_ID = "console-account";
var DONE_PATH = "/api/me/account/done";
var PAGE = "/settings/security";
var TOKEN_COOKIE = "__Host-af-account";
var FLOW_COOKIE = "__Host-af-account-flow";
var FLOW_SECONDS = 600;
var ADD = {
  name: "UPDATE_PROFILE",
  password: "UPDATE_PASSWORD",
  "code-app": "CONFIGURE_TOTP",
  "recovery-codes": "CONFIGURE_RECOVERY_AUTHN_CODES",
  passkey: "webauthn-register-passwordless",
  "security-key": "webauthn-register"
};
var STATUS = /* @__PURE__ */ new Set(["success", "cancelled", "error"]);
var ID = /^[0-9a-zA-Z-]{1,64}$/;
var ALIAS = /^[a-z0-9-]{1,32}$/;
var enc = new TextEncoder();
var dec = new TextDecoder();
function b64url(bytes) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
__name(b64url, "b64url");
function fromB64url(s) {
  const b = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(b, (c) => c.charCodeAt(0));
}
__name(fromB64url, "fromB64url");
async function cookieKey(source) {
  const base = await crypto.subtle.importKey(
    "raw",
    enc.encode(source),
    "HKDF",
    false,
    ["deriveKey"]
  );
  return crypto.subtle.deriveKey(
    {
      name: "HKDF",
      hash: "SHA-256",
      salt: enc.encode("arcforge-console"),
      info: enc.encode("me-account-cookie-v1")
    },
    base,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"]
  );
}
__name(cookieKey, "cookieKey");
async function seal(key, value) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(
    await crypto.subtle.encrypt(
      { name: "AES-GCM", iv },
      key,
      enc.encode(JSON.stringify(value))
    )
  );
  const out = new Uint8Array(iv.length + ct.length);
  out.set(iv);
  out.set(ct, iv.length);
  return b64url(out);
}
__name(seal, "seal");
async function open(key, sealed, now) {
  if (!sealed) return null;
  try {
    const raw = fromB64url(sealed);
    const pt = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: raw.slice(0, 12) },
      key,
      raw.slice(12)
    );
    const v = JSON.parse(dec.decode(pt));
    return typeof v.exp === "number" && v.exp > now ? v : null;
  } catch {
    return null;
  }
}
__name(open, "open");
function cookieOf(request, name) {
  for (const part of (request.headers.get("cookie") ?? "").split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return v.join("=");
  }
  return void 0;
}
__name(cookieOf, "cookieOf");
function setCookie(name, value, seconds) {
  return `${name}=${value}; Path=/; Max-Age=${seconds}; HttpOnly; Secure; SameSite=Lax`;
}
__name(setCookie, "setCookie");
async function challengeOf(verifier) {
  return b64url(
    new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(verifier)))
  );
}
__name(challengeOf, "challengeOf");
function issuerUrl(issuer, path) {
  return `${issuer.replace(/\/+$/, "")}${path}`;
}
__name(issuerUrl, "issuerUrl");
async function start(ctx, key, now, opts) {
  const { issuer } = ctx.meAccount;
  const flow = {
    state: b64url(crypto.getRandomValues(new Uint8Array(24))),
    verifier: b64url(crypto.getRandomValues(new Uint8Array(32))),
    silent: opts.silent,
    action: opts.action,
    exp: now + FLOW_SECONDS * 1e3
  };
  const q = new URLSearchParams({
    client_id: CLIENT_ID,
    redirect_uri: `${ctx.url.origin}${DONE_PATH}`,
    response_type: "code",
    scope: "openid",
    state: flow.state,
    code_challenge: await challengeOf(flow.verifier),
    code_challenge_method: "S256"
  });
  if (opts.silent) q.set("prompt", "none");
  if (opts.action) q.set("kc_action", opts.action);
  return new Response(null, {
    status: 302,
    headers: {
      location: `${issuerUrl(issuer, "/protocol/openid-connect/auth")}?${q}`,
      "set-cookie": setCookie(FLOW_COOKIE, await seal(key, flow), FLOW_SECONDS),
      "cache-control": "no-store"
    }
  });
}
__name(start, "start");
function subOf(token) {
  try {
    const body6 = JSON.parse(dec.decode(fromB64url(token.split(".")[1])));
    return typeof body6.sub === "string" ? body6.sub : null;
  } catch {
    return null;
  }
}
__name(subOf, "subOf");
function back(done2, cookies) {
  const headers2 = new Headers({
    location: done2 ? `${PAGE}?done=${done2}` : PAGE,
    "cache-control": "no-store"
  });
  for (const c of cookies) headers2.append("set-cookie", c);
  return new Response(null, { status: 302, headers: headers2 });
}
__name(back, "back");
async function done(request, ctx, key, now) {
  const p = ctx.url.searchParams;
  const flow = await open(key, cookieOf(request, FLOW_COOKIE), now);
  const clearFlow = setCookie(FLOW_COOKIE, "", 0);
  const status2 = p.get("kc_action_status");
  const shown = status2 ? STATUS.has(status2) ? status2 : "error" : null;
  if (!flow || p.get("state") !== flow.state) return back("error", [clearFlow]);
  if (p.get("error") === "login_required" && flow.silent)
    return start(ctx, key, now, { silent: false, action: flow.action });
  const code = p.get("code");
  if (!code) return back(shown ?? "error", [clearFlow]);
  const res = await fetch(
    issuerUrl(ctx.meAccount.issuer, "/protocol/openid-connect/token"),
    {
      method: "POST",
      body: new URLSearchParams({
        grant_type: "authorization_code",
        client_id: CLIENT_ID,
        code,
        redirect_uri: `${ctx.url.origin}${DONE_PATH}`,
        code_verifier: flow.verifier
      })
    }
  );
  if (!res.ok) return back("error", [clearFlow]);
  const body6 = await res.json();
  const token = body6.access_token ?? "";
  const sub = subOf(token);
  if (!sub || sub !== ctx.identity.uid) return back("error", [clearFlow]);
  const seconds = Math.max(0, Math.min(300, (body6.expires_in ?? 0) - 10));
  const held2 = { token, sub, exp: now + seconds * 1e3 };
  return back(shown, [
    clearFlow,
    setCookie(TOKEN_COOKIE, await seal(key, held2), seconds)
  ]);
}
__name(done, "done");
var NeedSignIn = class extends Error {
  static {
    __name(this, "NeedSignIn");
  }
};
async function held(request, ctx, key, now) {
  const h = await open(key, cookieOf(request, TOKEN_COOKIE), now);
  if (!h || h.sub !== ctx.identity.uid) throw new NeedSignIn();
  return h.token;
}
__name(held, "held");
async function account(ctx, token, method, path) {
  const res = await fetch(issuerUrl(ctx.meAccount.issuer, `/account${path}`), {
    method,
    headers: {
      authorization: `Bearer ${token}`,
      accept: "application/json"
    }
  });
  if (res.status === 401) throw new NeedSignIn();
  if (!res.ok)
    throw new KeycloakError(res.status === 404 ? 502 : res.status, "account");
  return res;
}
__name(account, "account");
async function overview(ctx, token) {
  const [profile, creds, devices, linked] = await Promise.all([
    account(ctx, token, "GET", "").then((r) => r.json()),
    account(ctx, token, "GET", "/credentials").then(
      (r) => r.json()
    ),
    account(ctx, token, "GET", "/sessions/devices").then(
      (r) => r.json()
    ),
    account(ctx, token, "GET", "/linked-accounts").then(
      (r) => r.json()
    )
  ]);
  return {
    profile: {
      email: profile.email ?? "",
      firstName: profile.firstName ?? "",
      lastName: profile.lastName ?? ""
    },
    // Only id, type, label and date: never the credential data.
    methods: creds.flatMap(
      (g) => (g.userCredentialMetadatas ?? []).map((m) => ({
        id: m.credential.id,
        type: m.credential.type,
        label: m.credential.userLabel ?? "",
        created: m.credential.createdDate ?? null
      }))
    ),
    sessions: devices.flatMap(
      (d) => (d.sessions ?? []).map((s) => ({
        id: s.id,
        device: [d.browser, d.os].filter(Boolean).join(" on "),
        ip: s.ipAddress ?? "",
        started: s.started ?? null,
        lastAccess: s.lastAccess ?? null,
        current: !!s.current
      }))
    ),
    linked: linked.map((l) => ({
      alias: l.providerAlias,
      name: l.displayName ?? l.providerAlias,
      connected: !!l.connected,
      username: l.linkedUsername ?? ""
    }))
  };
}
__name(overview, "overview");
var BASE = "/api/me/account";
var handleMeAccount = /* @__PURE__ */ __name(async (request, ctx) => {
  const { url } = ctx;
  if (url.pathname !== BASE && !url.pathname.startsWith(`${BASE}/`)) return null;
  if (!ctx.meAccount || !ctx.identity.uid) throw new HttpError(404, "not found");
  const key = await cookieKey(ctx.meAccount.keySource);
  const now = Date.now();
  const path = url.pathname.slice(BASE.length);
  if (request.method === "GET" && path === "/done")
    return done(request, ctx, key, now);
  if (request.method === "GET" && path === "/connect")
    return start(ctx, key, now, { silent: true });
  if (request.method === "GET" && path === "/action") {
    const p = url.searchParams;
    const add = p.get("add");
    const remove = p.get("remove");
    const link = p.get("link");
    const given = [add, remove, link].filter((v) => v !== null);
    let action;
    if (given.length === 1) {
      if (add) action = ADD[add];
      else if (remove && ID.test(remove)) action = `delete_credential:${remove}`;
      else if (link && ALIAS.test(link)) action = `idp_link:${link}`;
    }
    if (!action) throw new HttpError(400, "unknown action");
    return start(ctx, key, now, { silent: true, action });
  }
  try {
    const token = await held(request, ctx, key, now);
    if (request.method === "GET" && path === "")
      return json(await overview(ctx, token));
    if (request.method === "POST" && path === "/sign-out") {
      const { id } = await request.json().catch(() => ({}));
      if (typeof id !== "string" || !ID.test(id))
        throw new HttpError(400, "which device?");
      await account(ctx, token, "DELETE", `/sessions/${id}`);
      return json({ ok: true });
    }
    if (request.method === "POST" && path === "/unlink") {
      const { alias } = await request.json().catch(() => ({}));
      if (typeof alias !== "string" || !ALIAS.test(alias))
        throw new HttpError(400, "which provider?");
      await account(ctx, token, "DELETE", `/linked-accounts/${alias}`);
      return json({ ok: true });
    }
  } catch (e) {
    if (e instanceof NeedSignIn)
      return json({ error: "sign in again", connect: `${BASE}/connect` }, 401);
    throw e;
  }
  throw new HttpError(404, "not found");
}, "handleMeAccount");

// worker/routes/staff-accounts.ts
var SEARCH = "/api/staff/accounts";
var CARD = /^\/api\/staff\/accounts\/(c[0-9a-hjkmnp-tv-z]{5})$/;
var ACCOUNT_ID8 = /^c[0-9a-hjkmnp-tv-z]{5}$/;
var BOX_ID2 = /^[bc][0-9a-hjkmnp-tv-z]{5}$/;
var EMAIL3 = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
var UID3 = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
var handleStaffAccounts = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  const card = CARD.exec(path);
  if (path !== SEARCH && !card) return null;
  await authorizeStaff(ctx.dir, ctx.staffAccount, ctx.identity, "staff.read");
  const dir = ctx.dir;
  if (request.method !== "GET")
    return json({ error: "method not allowed" }, 405);
  if (!card) {
    const q = (ctx.url.searchParams.get("q") ?? "").trim();
    if (q.length < 2 || q.length > 254)
      throw new HttpError(400, "Give 2 to 254 letters to look for");
    const id = q.toLowerCase();
    const found = /* @__PURE__ */ new Map();
    let complete = true;
    if (ACCOUNT_ID8.test(id) || BOX_ID2.test(id)) {
      const box = parseClaws(await ctx.claws.get("claws")).find(
        (r) => r.name === id && r.account
      );
      for (const accountId2 of [id, box?.account]) {
        if (!accountId2 || found.has(accountId2)) continue;
        const account3 = await dir.account(accountId2);
        if (account3) found.set(account3.id, account3);
      }
    } else if (UID3.test(id)) {
      for (const a of await dir.membershipsOf(id)) found.set(a.id, a);
    } else if (EMAIL3.test(q)) {
      const result = await dir.accountsWithEmail(id);
      for (const a of result.accounts) found.set(a.id, a);
      complete = result.complete;
    } else {
      for (const a of await dir.accountsNamed(q)) found.set(a.id, a);
    }
    return json({ accounts: [...found.values()], complete });
  }
  const accountId = card[1];
  const account2 = await dir.account(accountId);
  if (!account2) throw new HttpError(404, "no such account");
  const [members, invitations, records] = await Promise.all([
    dir.members(accountId),
    dir.invitations(accountId),
    ctx.claws.get("claws")
  ]);
  const boxes = parseClaws(records).filter((r) => r.account === accountId).map((r) => ({
    id: r.name,
    label: r.label,
    hostname: r.hostname,
    status: r.status ?? null,
    version: r.version ?? null
  }));
  let orders = [];
  let activity = [];
  if (ctx.db) {
    const [o, a] = await ctx.db.batch([
      ctx.db.prepare(
        `SELECT id, sku, agent_name, origin, created_at, paid_at
             FROM checkout_orders WHERE account_id = ?
            ORDER BY created_at DESC LIMIT 20`
      ).bind(accountId),
      ctx.db.prepare(
        `SELECT actor_uid, action, target, at FROM account_audit
            WHERE account_id = ? ORDER BY at DESC, id DESC LIMIT 20`
      ).bind(accountId)
    ]);
    orders = o.results;
    activity = a.results;
  }
  return json({ account: account2, members, invitations, boxes, orders, activity });
}, "handleStaffAccounts");

// worker/routes/staff-people.ts
var UID4 = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
var ACC = "c[0-9a-hjkmnp-tv-z]{5}";
var PATHS = {
  invites: new RegExp(`^/api/staff/accounts/(${ACC})/invites$`),
  resend: new RegExp(`^/api/staff/accounts/(${ACC})/invites/(${UID4})/resend$`),
  role: new RegExp(`^/api/staff/high/accounts/(${ACC})/members/(${UID4})/role$`),
  support: /^\/api\/staff\/support$/,
  supporter: new RegExp(`^/api/staff/high/support/(${UID4})$`)
};
var EMAIL4 = /^[^\s@]{1,64}@[^\s@]{1,255}\.[^\s@]{2,63}$/;
var ROLES = ["owner", "admin", "member"];
async function body3(request) {
  try {
    const b = await request.json();
    if (b && typeof b === "object" && !Array.isArray(b))
      return b;
  } catch {
  }
  throw new HttpError(400, "body must be a JSON object");
}
__name(body3, "body");
var handleStaffPeople = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  const match = Object.entries(PATHS).map(([name2, re]) => [name2, path.match(re)]).find(([, m2]) => m2);
  if (!match) return null;
  const [name, m] = match;
  const key = `${request.method} ${name}`;
  const staff = /* @__PURE__ */ __name((action) => authorizeStaff(ctx.dir, ctx.staffAccount, ctx.identity, action), "staff");
  const customer = /* @__PURE__ */ __name((id) => {
    if (id === ctx.staffAccount)
      throw new ConflictError("Change the Arc Forge team on its own page");
    return id;
  }, "customer");
  switch (key) {
    case "POST invites": {
      await staff("staff.invite");
      const id = customer(m[1]);
      const email = String((await body3(request)).email ?? "").trim().toLowerCase();
      if (!EMAIL4.test(email)) throw new HttpError(400, "enter a valid email");
      await ctx.dir.invite(id, email);
      await audit(ctx, id, "staff.member.invite", email);
      return json({ ok: true }, 202);
    }
    case "POST resend": {
      await staff("staff.invite");
      const id = customer(m[1]);
      await ctx.dir.resendInvite(id, m[2]);
      await audit(ctx, id, "staff.member.invite.resend", m[2]);
      return json({ ok: true }, 202);
    }
    case "PUT role": {
      await staff("staff.roles");
      const id = customer(m[1]);
      const role = (await body3(request)).role;
      if (!ROLES.includes(role))
        throw new HttpError(400, "unknown role");
      await ctx.dir.setRole(id, m[2], role);
      await audit(ctx, id, "staff.role.set", `${m[2]} ${role}`);
      return json({ ok: true });
    }
    case "GET support": {
      await staff("staff.read");
      const all = ctx.staffAccount;
      const [members, support] = await Promise.all([
        ctx.dir.members(all),
        ctx.dir.groupMemberIds(all, SUPPORT_GROUP)
      ]);
      const on = new Set(support);
      return json({
        staff: members.map((p) => ({
          uid: p.uid,
          name: p.name,
          email: p.email,
          admin: p.role === "owner",
          support: on.has(p.uid)
        }))
      });
    }
    case "PUT supporter":
    case "DELETE supporter": {
      await staff("staff.support.manage");
      const all = ctx.staffAccount;
      const uid = m[1];
      const role = await ctx.dir.roleOf(all, uid);
      if (!role) throw new HttpError(404, "not on the staff roster");
      if (role === "owner")
        throw new ConflictError("A staff admin is not also Support");
      const on = request.method === "PUT";
      await ctx.dir.setInGroup(all, uid, SUPPORT_GROUP, on);
      await audit(
        ctx,
        all,
        on ? "staff.support.add" : "staff.support.remove",
        uid
      );
      return json({ ok: true });
    }
    default:
      return json({ error: "method not allowed" }, 405);
  }
}, "handleStaffPeople");

// worker/routes/step-up.ts
var BACK = /^\/[a-z0-9/-]{0,80}$/;
var handleStepUp = /* @__PURE__ */ __name(async (request, ctx) => {
  if (ctx.url.pathname !== "/api/staff/high/ready") return null;
  if (request.method !== "GET") return json({ error: "not found" }, 404);
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    "staff.boxes.build"
  );
  const to = ctx.url.searchParams.get("to") ?? "";
  return new Response(null, {
    status: 302,
    headers: {
      location: BACK.test(to) && !to.startsWith("//") ? to : "/staff",
      "cache-control": "no-store"
    }
  });
}, "handleStepUp");

// worker/routes/support.ts
var PATH2 = /^\/api\/claws\/([bc][0-9a-hjkmnp-tv-z]{5})\/support$/;
var WEEK = 7 * 24 * 60 * 60 * 1e3;
var handleSupport = /* @__PURE__ */ __name(async (request, ctx) => {
  const match = PATH2.exec(ctx.url.pathname);
  if (!match) return null;
  if (!ctx.dir || !ctx.db) return json({ error: "not connected" }, 404);
  const record = parseClaws(await ctx.claws.get("claws")).find(
    (r) => r.name === match[1] && r.account
  );
  if (!record?.account) throw new HttpError(404, "not found");
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    record.account,
    record.name,
    "boxes.support.manage"
  );
  const db = ctx.db;
  if (request.method === "GET") {
    const grant2 = await ctx.dir.supportGrant(record.account, record.name);
    const events = await db.prepare(
      "SELECT actor_uid, action, at FROM account_audit WHERE account_id = ? AND target = ? AND action IN ('support.grant', 'support.end') ORDER BY at DESC, id DESC LIMIT 10"
    ).bind(record.account, record.name).all();
    const job = await db.prepare(
      "SELECT id, state, requested_at, updated_at FROM backup_requests WHERE account_id = ? AND box_id = ? AND kind = 'support' ORDER BY requested_at DESC, id DESC LIMIT 1"
    ).bind(record.account, record.name).first();
    return json({
      grant: grant2,
      job,
      events: events.results,
      host_status: "unverified"
    });
  }
  if (request.method !== "PUT" && request.method !== "DELETE")
    return json({ error: "method not allowed" }, 405);
  let until = null;
  let reason = "";
  const now = Date.now();
  if (request.method === "PUT") {
    let value;
    try {
      value = await request.json();
    } catch {
      throw new HttpError(400, "send {until, reason}");
    }
    const v = value;
    if (!v || Array.isArray(v) || typeof v !== "object" || Object.keys(v).some((k) => !["until", "reason"].includes(k)) || typeof v.until !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v.until) || !Number.isFinite(Date.parse(v.until)) || Date.parse(v.until) <= now || Date.parse(v.until) > now + WEEK || typeof v.reason !== "string" || !v.reason.trim() || v.reason.length > 200) {
      throw new HttpError(
        400,
        "Set an end within 7 days and a reason (1\u2013200 characters)."
      );
    }
    until = new Date(v.until).toISOString();
    reason = v.reason.trim();
  }
  const grant = {
    until,
    reason,
    granted_by: ctx.identity.uid,
    at: new Date(now).toISOString()
  };
  await ctx.dir.setSupportGrant(record.account, record.name, grant);
  const id = crypto.randomUUID();
  await db.batch([
    db.prepare(
      "INSERT INTO backup_requests (id, account_id, box_id, kind, state, requested_by, requested_at, updated_at) VALUES (?, ?, ?, 'support', 'queued', ?, ?, ?)"
    ).bind(id, record.account, record.name, ctx.identity.uid, now, now),
    db.prepare(
      "INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?)"
    ).bind(
      record.account,
      ctx.identity.uid,
      until ? "support.grant" : "support.end",
      record.name,
      now
    )
  ]);
  return json(
    { grant, request: id, state: "queued", host_status: "unverified" },
    202
  );
}, "handleSupport");

// worker/routes/team.ts
var UID5 = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
var PATHS2 = {
  team: new RegExp("^/api/accounts/([a-z0-9]{6})/team$"),
  invites: new RegExp("^/api/accounts/([a-z0-9]{6})/invites$"),
  invite: new RegExp(`^/api/accounts/([a-z0-9]{6})/invites/(${UID5})$`),
  resend: new RegExp(`^/api/accounts/([a-z0-9]{6})/invites/(${UID5})/resend$`),
  role: new RegExp(`^/api/accounts/([a-z0-9]{6})/members/(${UID5})/role$`),
  member: new RegExp(`^/api/accounts/([a-z0-9]{6})/members/(${UID5})$`),
  signin: new RegExp("^/api/accounts/([a-z0-9]{6})/signin-rule$")
};
var EMAIL5 = /^[^\s@]{1,64}@[^\s@]{1,255}\.[^\s@]{2,63}$/;
var ROLES2 = ["owner", "admin", "member"];
async function body4(request) {
  try {
    const b = await request.json();
    if (b && typeof b === "object" && !Array.isArray(b))
      return b;
  } catch {
  }
  throw new HttpError(400, "body must be a JSON object");
}
__name(body4, "body");
async function boxesOf(ctx, accountId) {
  const all = parseClaws(await ctx.claws.get("claws"));
  return all.filter((b) => b.account === accountId).map((b) => ({ id: b.name, label: b.label }));
}
__name(boxesOf, "boxesOf");
async function team(ctx, id) {
  const dir = ctx.dir;
  const role = await authorize(dir, ctx.identity, id, "members.read");
  const members = await dir.members(id);
  const signinRule = await dir.signinRule(id);
  if (role === "member") {
    return json({
      role,
      signinRule,
      members: members.map((m) => ({ uid: m.uid, name: m.name, role: m.role })),
      boxes: [],
      seatsIncluded: null
    });
  }
  const all = await boxesOf(ctx, id);
  const blockedOf = /* @__PURE__ */ new Map();
  for (const b of all)
    blockedOf.set(b.id, await dir.groupMemberIds(id, blockedPath(b.id)));
  const boxes = all.filter(
    (b) => role === "owner" || !blockedOf.get(b.id).includes(ctx.identity.uid)
  );
  const onBox = /* @__PURE__ */ new Map();
  const noAccess = /* @__PURE__ */ new Map();
  for (const b of boxes) {
    for (const u of await dir.boxUsers(id, b.id))
      onBox.set(u.uid, [...onBox.get(u.uid) ?? [], b.id]);
    for (const uid of blockedOf.get(b.id))
      noAccess.set(uid, [...noAccess.get(uid) ?? [], b.id]);
  }
  const invites = await dir.invitations(id);
  return json({
    role,
    signinRule,
    members: [
      ...members.map((m) => ({
        ...m,
        boxes: onBox.get(m.uid) ?? [],
        blockedFrom: noAccess.get(m.uid) ?? []
      })),
      ...invites.map((i) => ({
        inviteId: i.id,
        uid: null,
        email: i.email,
        name: i.email,
        role: "member",
        boxes: [],
        invited: true,
        sentAt: i.sentAt
      }))
    ],
    boxes,
    seatsIncluded: null
  });
}
__name(team, "team");
function staffRoster(ctx, id) {
  if (ctx.staffAccount && id === ctx.staffAccount)
    throw new ConflictError("Staff join and leave by the staff roster");
}
__name(staffRoster, "staffRoster");
var handleTeam = /* @__PURE__ */ __name(async (request, ctx) => {
  const path = ctx.url.pathname;
  if (!path.startsWith("/api/accounts/")) return null;
  const match = Object.entries(PATHS2).map(([name2, re]) => [name2, path.match(re)]).find(([, m2]) => m2);
  if (!match) return null;
  const [name, m] = match;
  const id = m[1];
  if (!ACCOUNT_ID.test(id) || !ctx.dir) return json({ error: "not found" }, 404);
  const dir = ctx.dir;
  const me = ctx.identity;
  const key = `${request.method} ${name}`;
  switch (key) {
    case "GET team":
      return team(ctx, id);
    case "POST invites": {
      await authorize(dir, me, id, "members.invite");
      staffRoster(ctx, id);
      const email = String((await body4(request)).email ?? "").trim().toLowerCase();
      if (!EMAIL5.test(email)) throw new HttpError(400, "enter a valid email");
      await dir.invite(id, email);
      await audit(ctx, id, "member.invite", email);
      return json({ ok: true }, 202);
    }
    case "DELETE invite": {
      await authorize(dir, me, id, "members.invite");
      await dir.cancelInvite(id, m[2]);
      await audit(ctx, id, "member.invite.cancel", m[2]);
      return json({ ok: true });
    }
    case "POST resend": {
      await authorize(dir, me, id, "members.invite");
      await dir.resendInvite(id, m[2]);
      await audit(ctx, id, "member.invite.resend", m[2]);
      return json({ ok: true }, 202);
    }
    case "PUT role": {
      await authorize(dir, me, id, "owners.manage");
      const role = (await body4(request)).role;
      if (!ROLES2.includes(role))
        throw new HttpError(400, "unknown role");
      await dir.setRole(id, m[2], role);
      await audit(ctx, id, "role.set", `${m[2]} ${role}`);
      return json({ ok: true });
    }
    case "DELETE member": {
      const caller = await authorize(dir, me, id, "members.remove");
      staffRoster(ctx, id);
      const target = await dir.roleOf(id, m[2]);
      if (!target) throw new HttpError(404, "not found");
      if (!mayRemove(caller, target)) throw new HttpError(403, "forbidden");
      await dir.removeMember(id, m[2]);
      await audit(ctx, id, "member.remove", m[2]);
      return json({ ok: true });
    }
    case "PUT signin": {
      await authorize(dir, me, id, "signin.manage");
      const rule = (await body4(request)).rule;
      if (!SIGNIN_RULES.includes(rule))
        throw new HttpError(400, "unknown rule");
      await dir.setSigninRule(id, rule);
      await audit(ctx, id, "signin.rule.set", String(rule));
      return json({ ok: true });
    }
    default:
      return json({ error: "method not allowed" }, 405);
  }
}, "handleTeam");

// worker/runner.ts
var UUID3 = "([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})";
var BOX_ID3 = /^[bc][0-9a-hjkmnp-tv-z]{5}$/;
var SUPPORT_RECEIPT = new RegExp(
  `^/api/runner/support-receipt-1534(?:/${UUID3})?$`
);
var ORDER = new RegExp(`^/api/runner/orders/${UUID3}$`);
var BACKUP = new RegExp(`^/api/runner/backups/${UUID3}$`);
var UPLOAD = new RegExp(`^/api/runner/backups/${UUID3}/upload$`);
var PART = new RegExp(`^/api/runner/backups/${UUID3}/upload/(\\d{1,5})$`);
var UPLOAD_DONE = new RegExp(`^/api/runner/backups/${UUID3}/upload/done$`);
var IMPORT_GET = new RegExp(`^/api/runner/backups/${UUID3}/import$`);
var MAX_REPORT2 = 8 * 1024;
var PART_BYTES = 32 * 1024 * 1024;
var MAX_PARTS2 = 1e4;
var BOX_BACKUPS = /^\/api\/runner\/boxes\/([bc][0-9a-hjkmnp-tv-z]{5})\/backups$/;
var EXPORT_OBJECT = /^exports\/[bc][0-9a-hjkmnp-tv-z]{5}\/[0-9a-f-]{36}\.tar\.gz$/;
var POINT_KINDS = ["scheduled", "manual", "before-restore"];
var MAX_POINTS = 200;
var STATES = ["building", "built", "halted"];
var MAX_BODY = 1024;
var MAX_LIST_BODY = 32 * 1024;
var PAGE2 = 20;
var RECEIPT_START = Date.parse("2026-11-19T00:00:00Z");
var RECEIPT_END = Date.parse("2026-11-19T11:59:08Z");
async function supportReceipt(db, requestId) {
  const { results } = await db.prepare(
    `WITH candidates AS (
        SELECT id AS request_id, account_id, box_id, kind, state,
               requested_by, requested_at, updated_at
        FROM backup_requests
        WHERE account_id = 'c235hc' AND box_id = 'c235hc' AND kind = 'support'
          AND requested_at >= ?1 AND requested_at < ?2
          AND (?3 IS NULL OR id = ?3)
        LIMIT 2
      )
      SELECT c.request_id, c.box_id, c.kind, c.state, c.requested_at, c.updated_at,
             COUNT(a.id) = 1 AND MAX(a.action) = 'support.grant' AS grant_matches
      FROM candidates c
      LEFT JOIN account_audit a
        ON a.account_id = c.account_id AND a.target = c.box_id
        AND a.actor_uid = c.requested_by AND a.at = c.requested_at
        AND a.action IN ('support.grant', 'support.end')
      GROUP BY c.request_id`
  ).bind(RECEIPT_START, RECEIPT_END, requestId).all();
  if (results.length === 0) return json({ lookup: "not_found" });
  if (results.length > 1) return json({ lookup: "ambiguous" });
  const { grant_matches, ...request } = results[0];
  if (grant_matches !== 1 || !new RegExp(`^${UUID3}$`).test(request.request_id))
    return json({ lookup: "unconfirmed_grant" });
  return json({ lookup: requestId === null ? "candidate" : "matched", request });
}
__name(supportReceipt, "supportReceipt");
var BadRequest3 = class extends Error {
  static {
    __name(this, "BadRequest");
  }
};
async function body5(request, max = MAX_BODY) {
  const type = request.headers.get("content-type") ?? "";
  const length = Number(request.headers.get("content-length") ?? "NaN");
  if (!type.startsWith("application/json")) throw new BadRequest3("send JSON");
  if (!Number.isFinite(length) || length > max)
    throw new BadRequest3("too large");
  let value;
  try {
    value = JSON.parse(await request.text());
  } catch {
    throw new BadRequest3("send JSON");
  }
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new BadRequest3("send a JSON object");
  return value;
}
__name(body5, "body");
function only2(value, keys) {
  if (Object.keys(value).some((k) => !keys.includes(k)))
    throw new BadRequest3("unknown field");
}
__name(only2, "only");
async function handleRunner(request, env, deps = {}) {
  if (!env.RUNNER_ACCESS_AUD || !env.RUNNER_CLIENT_ID || !env.CHECKOUT_DB)
    return json({ error: "not found" }, 404);
  try {
    await (deps.verify ?? verifyService)(request, {
      teamDomain: env.ACCESS_TEAM_DOMAIN,
      audience: env.RUNNER_ACCESS_AUD,
      clientId: env.RUNNER_CLIENT_ID
    });
  } catch (e) {
    if (e instanceof AccessError) return json({ error: "forbidden" }, 403);
    throw e;
  }
  const db = env.CHECKOUT_DB;
  const url = new URL(request.url);
  const path = url.pathname;
  try {
    const receipt = SUPPORT_RECEIPT.exec(path);
    if (receipt) {
      if (request.method !== "GET")
        return json({ error: "method not allowed" }, 405);
      if (url.search) return json({ error: "query not allowed" }, 400);
      return await supportReceipt(db, receipt[1] ?? null);
    }
    if (path === "/api/runner/orders") {
      if (request.method !== "GET")
        return json({ error: "method not allowed" }, 405);
      return json({ orders: await openOrders(db) });
    }
    const order = ORDER.exec(path);
    if (order) {
      if (request.method !== "POST")
        return json({ error: "method not allowed" }, 405);
      return await reportOrder(db, order[1], await body5(request));
    }
    if (path === "/api/runner/backups") {
      if (request.method !== "GET")
        return json({ error: "method not allowed" }, 405);
      return json({ requests: await openBackups(db) });
    }
    const imp = IMPORT_GET.exec(path);
    if (imp) {
      if (request.method !== "GET")
        return json({ error: "method not allowed" }, 405);
      return await importArchive(db, env.BOX_EXPORTS, imp[1]);
    }
    const backup = BACKUP.exec(path);
    if (backup) {
      if (request.method !== "POST")
        return json({ error: "method not allowed" }, 405);
      return await reportBackup(
        db,
        env.BOX_EXPORTS,
        backup[1],
        await body5(request)
      );
    }
    const upload = UPLOAD.exec(path);
    if (upload) {
      if (request.method !== "POST")
        return json({ error: "method not allowed" }, 405);
      return await startUpload(db, env.BOX_EXPORTS, upload[1]);
    }
    const done2 = UPLOAD_DONE.exec(path);
    if (done2) {
      if (request.method !== "POST")
        return json({ error: "method not allowed" }, 405);
      return await finishUpload(
        db,
        env.BOX_EXPORTS,
        done2[1],
        await body5(request, MAX_LIST_BODY * 16)
      );
    }
    const part = PART.exec(path);
    if (part) {
      if (request.method !== "PUT")
        return json({ error: "method not allowed" }, 405);
      return await putPart(
        db,
        env.BOX_EXPORTS,
        part[1],
        Number(part[2]),
        request
      );
    }
    const box = BOX_BACKUPS.exec(path);
    if (box) {
      if (request.method !== "POST")
        return json({ error: "method not allowed" }, 405);
      return await reportBox(db, box[1], await body5(request, MAX_LIST_BODY));
    }
    return json({ error: "not found" }, 404);
  } catch (e) {
    if (e instanceof BadRequest3) return json({ error: e.message }, 400);
    throw e;
  }
}
__name(handleRunner, "handleRunner");
async function openOrders(db) {
  const rows2 = await db.prepare(
    `SELECT o.id AS order_id, o.account_id, o.created_by AS buyer_uid,
              o.sku, o.agent_name, o.paid_at,
              (SELECT e.subscription_id FROM stripe_events e
                 WHERE e.order_id = o.id ORDER BY e.received_at LIMIT 1)
                AS subscription_id,
              r.state, r.stage, r.box_id
         FROM checkout_orders o LEFT JOIN runner_orders r ON r.order_id = o.id
        WHERE o.paid_at IS NOT NULL AND o.account_id IS NOT NULL
          AND (o.created_by IS NOT NULL OR o.origin = 'staff-adoption')
          AND o.agent_name IS NOT NULL
          AND (r.state IS NULL OR r.state != 'built')
        ORDER BY r.state = 'halted', o.paid_at, o.id LIMIT ?`
  ).bind(PAGE2).all();
  return rows2.results.map((r) => ({
    order_id: r.order_id,
    account_id: r.account_id,
    buyer_uid: r.buyer_uid ?? null,
    sku: r.sku,
    agent_name: r.agent_name,
    paid_at: r.paid_at,
    subscription_id: r.subscription_id ?? null,
    runner: r.state === null || r.state === void 0 ? null : { state: r.state, stage: r.stage, box_id: r.box_id ?? null }
  }));
}
__name(openOrders, "openOrders");
async function reportOrder(db, orderId, value) {
  only2(value, ["state", "stage", "box_id"]);
  const { state, stage } = value;
  const boxId = value.box_id ?? null;
  if (!STATES.includes(state))
    throw new BadRequest3("state is building, built or halted");
  if (typeof stage !== "number" || !Number.isInteger(stage) || stage < 0 || stage > 9)
    throw new BadRequest3("stage is a whole number from 0 to 9");
  if (boxId !== null && (typeof boxId !== "string" || !BOX_ID3.test(boxId)))
    throw new BadRequest3("invalid box id");
  if (state === "built" && (boxId === null || stage !== 9))
    throw new BadRequest3("a built order names its box at stage 9");
  const paid = await db.prepare(
    `SELECT id FROM checkout_orders WHERE id = ? AND paid_at IS NOT NULL
         AND account_id IS NOT NULL AND created_by IS NOT NULL
         AND agent_name IS NOT NULL`
  ).bind(orderId).first();
  if (!paid) return json({ error: "not found" }, 404);
  const now = Date.now();
  const done2 = await db.prepare(
    `INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at)
       VALUES (?1, ?2, ?3, ?4, ?5)
       ON CONFLICT(order_id) DO UPDATE SET
         state = ?2, stage = ?3, box_id = COALESCE(?4, box_id), updated_at = ?5
       WHERE (runner_orders.state != 'built'
              OR (?2 = 'built' AND runner_orders.box_id = ?4))
         AND (runner_orders.box_id IS NULL OR ?4 IS NULL OR runner_orders.box_id = ?4)`
  ).bind(orderId, state, stage, boxId, now).run();
  if (!done2.meta.changes)
    return json({ error: "the order is built, or names another box" }, 409);
  return json({ order_id: orderId, state, stage, box_id: boxId });
}
__name(reportOrder, "reportOrder");
async function openBackups(db) {
  const rows2 = await db.prepare(
    `SELECT id, account_id, box_id, kind, point, state, requested_at
         FROM backup_requests WHERE state IN ('queued', 'running')
        ORDER BY requested_at, id LIMIT ?`
  ).bind(PAGE2).all();
  return rows2.results.map((r) => ({
    id: r.id,
    account_id: r.account_id,
    box_id: r.box_id,
    kind: r.kind,
    point: r.point ?? null,
    state: r.state,
    requested_at: r.requested_at
  }));
}
__name(openBackups, "openBackups");
async function reportBackup(db, exports, id, value) {
  only2(value, ["state", "object", "report"]);
  const { state } = value;
  const object = value.object ?? null;
  const report2 = value.report ?? null;
  if (state !== "running" && state !== "done" && state !== "failed")
    throw new BadRequest3("state is running, done or failed");
  const row = await db.prepare(
    "SELECT box_id, kind, state, object, report FROM backup_requests WHERE id = ?"
  ).bind(id).first();
  if (!row) return json({ error: "not found" }, 404);
  let reportText = null;
  if (report2 !== null) {
    reportText = JSON.stringify(report2);
    if (row.kind !== "import" || state === "running" || typeof report2 !== "object" || Array.isArray(report2) || reportText.length > MAX_REPORT2)
      throw new BadRequest3("report is the finished import job's report");
  }
  if (row.kind === "import") {
    if (object !== null) throw new BadRequest3("an import names no object");
    const finished2 = row.state === "done" || row.state === "failed";
    if (finished2) {
      if (row.state === state) return json({ id, state });
      return json({ error: "the ask is finished" }, 409);
    }
    if (row.state !== "queued" && row.state !== "running")
      return json({ error: "the upload is not finished" }, 409);
    await db.prepare(
      "UPDATE backup_requests SET state = ?, report = ?, updated_at = ? WHERE id = ?"
    ).bind(state, reportText, Date.now(), id).run();
    if (state !== "running" && row.object) await exports?.delete(row.object);
    return json({ id, state });
  }
  if (object !== null) {
    if (row.kind !== "export" || state !== "done" || typeof object !== "string" || !EXPORT_OBJECT.test(object) || !object.startsWith(`exports/${row.box_id}/${id}`))
      throw new BadRequest3(
        "object is the export archive of this ask, when done"
      );
  } else if (row.kind === "export" && state === "done")
    throw new BadRequest3("a done export names its archive");
  const finished = row.state === "done" || row.state === "failed";
  if (!finished && typeof object === "string" && !await exports?.head(object))
    throw new BadRequest3("the archive is not in the export bucket");
  if (finished) {
    if (row.state === state && row.object === object) return json({ id, state });
    return json({ error: "the ask is finished" }, 409);
  }
  await db.prepare(
    "UPDATE backup_requests SET state = ?, object = ?, updated_at = ? WHERE id = ?"
  ).bind(state, object, Date.now(), id).run();
  return json({ id, state });
}
__name(reportBackup, "reportBackup");
async function importArchive(db, exports, id) {
  if (!exports) return json({ error: "not found" }, 404);
  const row = await db.prepare(
    "SELECT box_id, kind, state, object FROM backup_requests WHERE id = ?"
  ).bind(id).first();
  if (!row || row.kind !== "import") return json({ error: "not found" }, 404);
  if (row.state !== "running")
    return json({ error: "report the import running first" }, 409);
  if (row.object !== `imports/${row.box_id}/${id}.tar.gz`)
    return json({ error: "not found" }, 404);
  const file = await exports.get(row.object);
  if (!file) return json({ error: "not found" }, 404);
  return new Response(file.body, {
    headers: {
      "content-type": "application/gzip",
      "content-length": String(file.size),
      "cache-control": "no-store"
    }
  });
}
__name(importArchive, "importArchive");
async function reportBox(db, boxId, value) {
  only2(value, ["state", "points"]);
  if (value.state !== "on" && value.state !== "off")
    throw new BadRequest3("state is on or off");
  const list2 = value.points;
  if (!Array.isArray(list2) || list2.length > MAX_POINTS)
    throw new BadRequest3(`points is a list of at most ${MAX_POINTS}`);
  const points2 = list2.map((p) => {
    if (typeof p !== "object" || p === null || Array.isArray(p))
      throw new BadRequest3("a point is {id, at, kind}");
    const { id, at: at2, kind } = p;
    if (Object.keys(p).some((k) => !["id", "at", "kind"].includes(k)) || typeof id !== "string" || !POINT_KEY.test(id) || typeof at2 !== "string" || Number.isNaN(Date.parse(at2)) || !POINT_KINDS.includes(kind))
      throw new BadRequest3("a point is {id, at, kind}");
    return { id, at: at2, kind };
  });
  await db.prepare(
    `INSERT INTO box_backups (box_id, state, points, reported_at) VALUES (?1, ?2, ?3, ?4)
       ON CONFLICT(box_id) DO UPDATE SET state = ?2, points = ?3, reported_at = ?4`
  ).bind(boxId, value.state, JSON.stringify(points2), Date.now()).run();
  return json({ box_id: boxId, state: value.state, points: points2.length });
}
__name(reportBox, "reportBox");
async function exportAsk(db, id) {
  const row = await db.prepare("SELECT box_id, kind, state FROM backup_requests WHERE id = ?").bind(id).first();
  if (!row || row.kind !== "export") throw new BadRequest3("not an export ask");
  if (row.state !== "running")
    throw new BadRequest3("report the export running first");
  return `exports/${row.box_id}/${id}.tar.gz`;
}
__name(exportAsk, "exportAsk");
async function startUpload(db, exports, id) {
  if (!exports) return json({ error: "not found" }, 404);
  const key = await exportAsk(db, id);
  const upload = await exports.createMultipartUpload(key, {
    httpMetadata: { contentType: "application/gzip" }
  });
  return json({ upload: upload.uploadId, part_bytes: PART_BYTES });
}
__name(startUpload, "startUpload");
async function putPart(db, exports, id, n, request) {
  if (!exports) return json({ error: "not found" }, 404);
  const uploadId = new URL(request.url).searchParams.get("upload") ?? "";
  const length = Number(request.headers.get("content-length") ?? "NaN");
  if (n < 1 || n > MAX_PARTS2) throw new BadRequest3("part is 1 to 10000");
  if (!uploadId || uploadId.length > 1024)
    throw new BadRequest3("name the upload");
  if (!Number.isInteger(length) || length < 1 || length > PART_BYTES)
    throw new BadRequest3("a part is 1 byte to 32 MiB");
  const key = await exportAsk(db, id);
  const bytes = await request.arrayBuffer();
  if (bytes.byteLength !== length) throw new BadRequest3("send the whole part");
  const part = await exports.resumeMultipartUpload(key, uploadId).uploadPart(n, bytes);
  return json({ part: part.partNumber, etag: part.etag });
}
__name(putPart, "putPart");
async function finishUpload(db, exports, id, value) {
  if (!exports) return json({ error: "not found" }, 404);
  only2(value, ["upload", "parts"]);
  const { upload, parts } = value;
  if (typeof upload !== "string" || !upload || upload.length > 1024)
    throw new BadRequest3("name the upload");
  if (!Array.isArray(parts) || parts.length < 1 || parts.length > MAX_PARTS2)
    throw new BadRequest3("parts is a list of {part, etag}");
  const list2 = parts.map((p, i) => {
    const { part, etag } = p ?? {};
    if (part !== i + 1 || typeof etag !== "string" || etag.length > 256)
      throw new BadRequest3("parts is a list of {part, etag}, in order");
    return { partNumber: part, etag };
  });
  const key = await exportAsk(db, id);
  await exports.resumeMultipartUpload(key, upload).complete(list2);
  return json({ object: key });
}
__name(finishUpload, "finishUpload");

// worker/support-desk.ts
var SUPPORT_DESK_PAGE = "/desk-panel";
function deskOrigin(env) {
  const value = env.CHATWOOT_URL ?? "";
  return /^https:\/\/[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(value) ? value : null;
}
__name(deskOrigin, "deskOrigin");
async function supportChat(env, uid) {
  const url = deskOrigin(env);
  const token = env.CHATWOOT_WEBSITE_TOKEN ?? "";
  const key = env.CHATWOOT_IDENTITY_KEY ?? "";
  if (!url || !/^[A-Za-z0-9]{8,64}$/.test(token) || !key || !uid) return null;
  return {
    url,
    websiteToken: token,
    identifier: uid,
    identifierHash: await hmac2(key, uid)
  };
}
__name(supportChat, "supportChat");
async function hmac2(key, text3) {
  const enc2 = new TextEncoder();
  const k = await crypto.subtle.importKey(
    "raw",
    enc2.encode(key),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig2 = await crypto.subtle.sign("HMAC", k, enc2.encode(text3));
  return [...new Uint8Array(sig2)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
__name(hmac2, "hmac");
function withDesk(csp, origin) {
  if (!origin) return csp;
  return csp.replace("script-src 'self'", `script-src 'self' ${origin}/packs/js/sdk.js`).replace("frame-src ", `frame-src ${origin} `);
}
__name(withDesk, "withDesk");
function framedByDesk(csp, origin) {
  return csp.replace("frame-ancestors 'none'", `frame-ancestors ${origin}`);
}
__name(framedByDesk, "framedByDesk");

// worker/index.ts
var routes = [
  handleStepUp,
  handleAccounts,
  handleCredits,
  handleBilling,
  handleGrants,
  handleAdoptions,
  handleStaffAccounts,
  handleStaffPeople,
  handleActivity,
  handleCancelFeedback,
  handleTeam,
  handleBoxes,
  handleSupport,
  handleBackups,
  handleMeAccount,
  handleLocalGateways
];
var MAX_BODY2 = 8 * 1024;
var MAX_IMPORT_DONE_BODY = 32 * 1024;
var IMPORT_DONE_PATH = /^\/api\/claws\/[bc][0-9a-hjkmnp-tv-z]{5}\/import\/[0-9a-f-]{36}\/done$/;
function writeRefused(request, env) {
  if (request.method === "GET" || request.method === "HEAD") return null;
  if (!["POST", "PUT", "DELETE"].includes(request.method))
    return json({ error: "method not allowed" }, 405);
  const origin = request.headers.get("origin");
  if (!env.CONSOLE_ORIGIN || origin !== env.CONSOLE_ORIGIN)
    return json({ error: "forbidden" }, 403);
  const type = request.headers.get("content-type") ?? "";
  const length = Number(request.headers.get("content-length") ?? "0");
  const path = new URL(request.url).pathname;
  if (request.method === "PUT" && IMPORT_PART.test(path)) {
    if (type !== "application/octet-stream")
      return json({ error: "unsupported media type" }, 415);
    if (!Number.isFinite(length) || length > IMPORT_PART_BYTES)
      return json({ error: "too large" }, 413);
    return null;
  }
  if (request.method !== "DELETE" && !type.startsWith("application/json"))
    return json({ error: "unsupported media type" }, 415);
  const max = IMPORT_DONE_PATH.test(path) ? MAX_IMPORT_DONE_BODY : MAX_BODY2;
  if (!Number.isFinite(length) || length > max)
    return json({ error: "too large" }, 413);
  return null;
}
__name(writeRefused, "writeRefused");
async function handleApi(request, env, deps = {}) {
  const url = new URL(request.url);
  const report2 = url.pathname === "/api/errors";
  const refused = report2 ? null : writeRefused(request, env);
  if (refused) return refused;
  const stepUp = url.pathname.startsWith(STEP_UP_PREFIX);
  if (stepUp && !env.STEP_UP_AUD) return json({ error: "not found" }, 404);
  let identity;
  try {
    identity = await (deps.verify ?? verifyAccess)(request, {
      teamDomain: env.ACCESS_TEAM_DOMAIN,
      audience: stepUp ? env.STEP_UP_AUD : env.ACCESS_AUD
    });
  } catch (e) {
    if (e instanceof AccessError) return json({ error: "not signed in" }, 401);
    throw e;
  }
  identity.stepUp = stepUp && stepUpFresh(identity);
  if (report2) return handleErrorReport(request, env, deps.fetcher);
  const dir = deps.directory === void 0 ? directoryFrom(env) : deps.directory;
  const ctx = {
    url,
    identity,
    dir,
    db: env.CHECKOUT_DB,
    claws: env.CLAWS,
    exports: env.BOX_EXPORTS,
    queue: env.PROVISIONING_QUEUE,
    checkout: env,
    staffAccount: env.STAFF_ACCOUNT_ID || void 0,
    meAccount: env.KEYCLOAK_ISSUER && env.KEYCLOAK_CLIENT_SECRET ? { issuer: env.KEYCLOAK_ISSUER, keySource: env.KEYCLOAK_CLIENT_SECRET } : void 0
  };
  try {
    for (const route2 of routes) {
      const res = await route2(request, ctx);
      if (res) return res;
    }
    if (request.method !== "GET") return json({ error: "not found" }, 404);
    return await builtIn(url, env, ctx);
  } catch (e) {
    if (e instanceof HttpError) return json({ error: e.message }, e.status);
    if (e instanceof ConflictError) return json({ error: e.message }, 409);
    if (e instanceof KeycloakError)
      return json(
        { error: e.status === 404 ? "not found" : "accounts unavailable" },
        e.status === 404 ? 404 : 502
      );
    throw e;
  }
}
__name(handleApi, "handleApi");
async function builtIn(url, env, ctx) {
  const { identity, dir } = ctx;
  switch (url.pathname) {
    case "/api/me": {
      const accounts = dir && identity.uid ? await dir.accountsOf(identity.uid) : [];
      if (identity.uid)
        await claimAdoptedOrders(env.CHECKOUT_DB, identity.uid, accounts, dir);
      const staff = !!ctx.staffAccount && accounts.some((a) => a.id === ctx.staffAccount);
      const staffRole = staff && dir && ctx.staffAccount ? await staffRoleOf(dir, ctx.staffAccount, identity.uid) : null;
      if (staff)
        accounts.sort(
          (a, b) => Number(b.id === ctx.staffAccount) - Number(a.id === ctx.staffAccount)
        );
      return json({
        email: identity.email,
        name: identity.name,
        uid: identity.uid,
        // Whether this sign-in used a second step. Null when the sign-in
        // did not say how it was made.
        secondStep: identity.amr?.length ? identity.amr.some((m) => m === "otp" || m === "hwk") : null,
        accountsUrl: env.ACCOUNTS_URL || null,
        staff,
        staffRole,
        accounts,
        // The support desk's address (staff open tickets there), and the
        // chat widget's settings for a customer (support-desk.ts). Staff
        // get no widget: they answer in the desk.
        supportDesk: deskOrigin(env),
        supportChat: staff ? null : await supportChat(env, identity.uid)
      });
    }
    case "/api/me/claws": {
      const records = parseClaws(await env.CLAWS.get("claws"));
      const on = dir && identity.uid ? await boxesOn(dir, identity.uid, records) : [];
      return json({
        claws: await withAppearances(
          env.CHECKOUT_DB,
          clawsFor(identity.email, records, on),
          records
        )
      });
    }
    default:
      return json({ error: "not found" }, 404);
  }
}
__name(builtIn, "builtIn");
var security = {
  "content-security-policy": [
    "default-src 'self'",
    "script-src 'self' https://js.stripe.com https://checkout.stripe.com",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: https://stripe.com https://checkout.stripe.com",
    "frame-src https://js.stripe.com https://hooks.stripe.com https://checkout.stripe.com",
    "connect-src 'self' https://api.stripe.com https://checkout.stripe.com https://js.stripe.com",
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'"
  ].join("; "),
  "x-frame-options": "DENY",
  "referrer-policy": "no-referrer",
  "x-content-type-options": "nosniff"
};
var index_default = {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    let res;
    try {
      res = url.pathname.startsWith("/api/runner/") ? await handleRunner(request, env) : url.pathname.startsWith("/api/") ? await handleApi(request, env) : url.pathname.startsWith("/checkout/") || url.pathname === "/webhooks/stripe" ? await handleCheckout(
        request,
        env,
        directoryFrom(env) ?? void 0
      ) : await env.ASSETS.fetch(request);
    } catch (e) {
      const sent = reportWorkerError(e, url.pathname, env);
      if (ctx) ctx.waitUntil(sent);
      else await sent;
      res = json({ error: "internal error" }, 500);
    }
    const out = new Response(res.body, res);
    for (const [k, v] of Object.entries(security)) out.headers.set(k, v);
    const buy = url.pathname === "/buy" || url.pathname === "/buy/" || url.pathname === "/buy/status";
    let csp = security["content-security-policy"];
    if (buy)
      csp = csp.replace(
        "script-src 'self' https://js.stripe.com https://checkout.stripe.com",
        "script-src 'self' https://js.stripe.com https://checkout.stripe.com https://challenges.cloudflare.com"
      ).replace("frame-src ", "frame-src https://challenges.cloudflare.com ").replace(
        "connect-src ",
        "connect-src https://challenges.cloudflare.com "
      );
    const desk = deskOrigin(env);
    csp = withDesk(csp, desk);
    if (desk && url.pathname === SUPPORT_DESK_PAGE) {
      csp = framedByDesk(csp, desk);
      out.headers.delete("x-frame-options");
    }
    out.headers.set("content-security-policy", csp);
    if (buy) {
      out.headers.set("cache-control", "no-store");
    }
    if (!url.pathname.startsWith("/assets/") && !url.pathname.startsWith("/fonts/"))
      out.headers.set("cache-control", "no-store");
    return out;
  },
  async scheduled(_event, env) {
    if (env.CHECKOUT_DB) await flushCheckoutOutbox(env);
  }
};
export {
  index_default as default,
  handleApi
};
//# sourceMappingURL=index.js.map
