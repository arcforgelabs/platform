// Build-time provider for both the pinned replay and release candidates.
// Reuse ClawRouter's bearer grants, policy checks, reservations and usage ledger.
export const provider = "bedrock-au";
export const profile = "au.anthropic.claude-haiku-5-5";
export const model = provider + "/" + profile;
export const endpoint = "https://bedrock-runtime.ap-southeast-2.amazonaws.com/anthropic/v1/messages";

// Sydney standard regional inference, SKUs EGJXGD7A2DRKPJQS and BD4FY7BEFKHCMJRE.
export const pricing = {
  effectiveAt: "2026-12-22T18:22:39Z",
  checkedAt: "2026-12-23T00:00:00Z",
  source: "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrockFoundationModels/current/ap-southeast-2/index.json",
  inputMicrosPerMillion: 110000, outputMicrosPerMillion: 550000,
  cachedInputMicrosPerMillion: null, cacheWriteInputMicrosPerMillion: null,
  cacheWrite5mInputMicrosPerMillion: null, cacheWrite1hInputMicrosPerMillion: null,
  maxInputTokens: 65536, maxRequestInputTokens: null,
  defaultMaxOutputTokens: 1536, inputTokenOverhead: 1024, longContext: null,
};

export function ratedUsage(inputTokens, outputTokens, costMicros) {
  if (![inputTokens, outputTokens, costMicros].every(Number.isSafeInteger) ||
      inputTokens < 1 || inputTokens > pricing.maxInputTokens ||
      outputTokens < 0 || outputTokens > pricing.defaultMaxOutputTokens)
    throw Error("Invalid Bedrock usage");
  const usdNanos = (inputTokens * pricing.inputMicrosPerMillion +
    outputTokens * pricing.outputMicrosPerMillion) / 1000;
  if (Math.ceil(usdNanos / 1000) !== costMicros)
    throw Error("ClawRouter price mismatch");
  return { model, inputTokens, outputTokens, costMicros, usdNanos };
}
