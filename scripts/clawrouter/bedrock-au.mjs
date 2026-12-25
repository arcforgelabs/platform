// Build-time provider for both the pinned replay and release candidates.
// Reuse ClawRouter's bearer grants, policy checks, reservations and usage ledger.
import { tokenRates } from "./token-rates.mjs";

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

export const ratedUsage = tokenRates({ model, pricing });
