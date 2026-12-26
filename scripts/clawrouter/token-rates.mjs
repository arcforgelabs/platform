// Shared token pricing. A provider supplies its model and published rates.
// Input counts include cached tokens. A provider with no cached rate refuses them.
export function tokenRates({ model, pricing }) {
  const cachedRate = pricing.cachedInputMicrosPerMillion;
  return function ratedUsage(inputTokens, outputTokens, costMicros, cachedInputTokens = 0) {
    if (![inputTokens, outputTokens, costMicros, cachedInputTokens].every(Number.isSafeInteger) ||
        inputTokens < 1 || inputTokens > pricing.maxInputTokens ||
        outputTokens < 0 || outputTokens > pricing.defaultMaxOutputTokens ||
        cachedInputTokens < 0 || cachedInputTokens > inputTokens ||
        (cachedInputTokens > 0 && !Number.isSafeInteger(cachedRate)))
      throw Error("Invalid provider usage");
    const usdNanos = ((inputTokens - cachedInputTokens) * pricing.inputMicrosPerMillion +
      cachedInputTokens * (cachedRate ?? 0) + outputTokens * pricing.outputMicrosPerMillion) / 1000;
    if (!Number.isSafeInteger(usdNanos)) throw Error("Provider rate needs finer units");
    if (Math.ceil(usdNanos / 1000) !== costMicros)
      throw Error("ClawRouter price mismatch");
    // Stored ratings are compared as text. Keep the shape stable when nothing was cached.
    return { model, inputTokens, outputTokens, costMicros, usdNanos,
      ...(cachedInputTokens > 0 && { cachedInputTokens }) };
  };
}
