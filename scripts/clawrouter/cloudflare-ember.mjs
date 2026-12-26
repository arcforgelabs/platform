// Muse Ember 1.1 through Cloudflare AI Gateway, paid with Unified Billing credits.
// Offline profile only: no router uses it until the account, token and terms are approved.
import assert from "node:assert/strict";
import { tokenRates } from "./token-rates.mjs";

export const provider = "cloudflare";
export const profile = "meta/muse-ember-1.1";
export const model = provider + "/" + profile;
export const endpoint = (account) => {
  assert.match(account, /^[a-f0-9]{32}$/);
  return "https://api.cloudflare.com/client/v4/accounts/" + account + "/ai/v1/responses";
};

// The input and output limits are ours. They bound the money held for one call.
// Reasoning tokens are part of output tokens. The 5% credit purchase fee is not a token price.
export const pricing = {
  effectiveAt: "2026-12-25", checkedAt: "2026-12-25",
  source: "https://developers.cloudflare.com/ai/models/meta/muse-ember-1.1/",
  inputMicrosPerMillion: 70000, outputMicrosPerMillion: 350000,
  cachedInputMicrosPerMillion: 2000, cacheWriteInputMicrosPerMillion: null,
  cacheWrite5mInputMicrosPerMillion: null, cacheWrite1hInputMicrosPerMillion: null,
  maxInputTokens: 65536, maxRequestInputTokens: null,
  defaultMaxOutputTokens: 4096, inputTokenOverhead: 1024, longContext: null,
};

export const ratedUsage = tokenRates({ model, pricing });

// Zero Data Retention is a gateway setting, so it must be checked on the gateway itself.
// callerId must be an opaque ID, never a name or an email address.
export function requestHeaders({ gateway, callerId, requestId }) {
  assert.match(gateway, /^[a-z0-9_]+(?:-[a-z0-9_]+)*$/);
  assert.match(callerId, /^[a-z0-9_-]{1,64}$/);
  assert.match(requestId, /^(scout|inference)-[a-f0-9-]{36}$/);
  return {
    "cf-aig-gateway-id": gateway,
    "cf-aig-metadata": JSON.stringify({ caller_id: callerId, request_id: requestId }),
    "cf-aig-collect-log-payload": "false",
    "cf-aig-skip-cache": "true",
    "cf-aig-max-attempts": "1",
    "cf-aig-allowed-providers": "meta",
  };
}

// Turn one page of the gateway's log list into the shared supplier record.
// Cloudflare calls its logged cost an estimate. The invoice remains the final cost.
export function supplierRecords(page) {
  assert.equal(page.success, true);
  return page.result.map((log) => {
    assert.equal(log.cached, false);
    return {
      supplierId: log.id,
      model: log.provider === "meta" && [profile, "muse-ember-1.1"].includes(log.model)
        ? model : log.provider + "/" + log.model,
      success: log.success,
      inputTokens: log.tokens_in ?? 0,
      outputTokens: log.tokens_out ?? 0,
      usdNanos: Math.round((log.cost ?? 0) * 1e9),
    };
  });
}
