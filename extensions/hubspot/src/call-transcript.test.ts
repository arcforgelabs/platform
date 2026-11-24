import { describe, expect, it } from "vitest";
import { callTranscript } from "./operations.js";
import { HubSpotError } from "./client.js";

describe("hs_call_transcript", () => {
  it("names HubSpot's refusal so a scope or plan limit can be told from a missing transcript", async () => {
    const client: any = {
      request: async (_m: string, path: string) => {
        if (path.startsWith("/crm/v3/objects/calls/")) return { properties: { hs_call_transcription_id: "123", hs_call_summary: "Summary" } };
        throw new HubSpotError(403, path, { category: "MISSING_SCOPES", message: "This app hasn't been granted all required scopes" });
      },
    };
    const out = await callTranscript(client, { token: "t" }, { id: "9" });
    expect(out.transcript).toBeNull();
    expect(out.transcriptSource).toContain("HTTP 403: MISSING_SCOPES");
    expect(out.transcriptSource).toContain("hs_call_summary");
  });
});
