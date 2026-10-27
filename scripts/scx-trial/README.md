# SCX.ai capped API trial

This folder holds a small trial of the SCX.ai application programming interface (API). The API is OpenAI-compatible. Its base address is `https://api.scx.ai/v1`. Work and decisions for this trial are in issue [#176](https://github.com/arcforgelabs/platform/issues/176).

## What the trial measured

The trial ran on 26 October 2026. It measured these items:

- Which models the key can use on this tier. The script records the HTTP status of each model (200 is allowed, 403 is blocked).
- The time to the first token (TTFT), in seconds.
- The speed of the output, in tokens each second.
- The quality of 5 short synthetic prompts and 1 tool call.
- The network path: the address, the location of the servers (Sydney, AWS ap-southeast-2) and the connect time.
- The cost of each call, from the token usage and the price list.

The results are in [`results-2026-10-26.json`](results-2026-10-26.json). The `summary` list gives the result for each model. The `calls` list gives each call.

| Model | Time to first token (median) | Decode speed (median) | Correct |
|---|---|---|---|
| gpt-oss-120b | 0.45 s | 989 tokens/s | 6 of 6 |
| Llama-4-Maverick-17B-128E-Instruct | 0.36 s | 543 tokens/s | 6 of 6 |
| MiniMax-M2.7 | 0.90 s | 196 tokens/s | 6 of 6 |
| Qwen3.8-Max | blocked on this tier | | 0 of 6 |
| Kimi-K3 | blocked on this tier | | 0 of 6 |

The estimated spend was A$0.02. The API has no balance endpoint. Check the balance on the dashboard.

## How to run it

Obey these rules:

- Use synthetic prompts only. Do not send customer data.
- Keep the spend under US$1. The script stops at `SPEND_CAP_AUD` (A$1.40, about US$0.90).
- Do not put the key in a file, a command or a log.

Do these steps:

1. Unlock Bitwarden. Get the key from the item "SCX | test-key".
2. Export the key into the environment variable `SCX_API_KEY`. The script reads the key only from this variable. It does not write the key.

   ```sh
   export SCX_API_KEY="$(bw get password 'SCX | test-key')"
   ```

3. Save the model list. The script reads the prices from the first line of this file.

   ```sh
   curl -s -H "Authorization: Bearer $SCX_API_KEY" https://api.scx.ai/v1/models > models.json
   ```

4. Run the script. Give the model list file and the models to test, separated by commas.

   ```sh
   python3 run_trial.py models.json gpt-oss-120b,MiniMax-M2.7 > results.json
   ```

5. Unset the key when you finish.

   ```sh
   unset SCX_API_KEY
   ```

The script writes the results as JSON to standard output. It writes progress to standard error.
