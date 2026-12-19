# Local inference smoke test

2026-12-19 — CYCLE-018, isolated macOS lab, OpenClaw 2026.12.16, Node 26.15.1, Ollama 0.32.5.

Configured `models.providers.ollama` with loopback endpoint `http://127.0.0.1:11434`, native `ollama` API, local placeholder credential, and explicit DictaLM model. Dry-run passed; config applied without gateway restart. Discovery returned ten language models. Gateway authentication token remains outside Git.

Command (with isolated state and authenticated gateway environment already configured):

```sh
openclaw infer model run --gateway --model 'ollama/hf.co/dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-GGUF:latest' --prompt 'הסבר במשפט אחד מדוע חשוב לציין מקור לכל טענה במחקר.' --json
```

Observed exit 0, ok=true, transport=gateway, provider=ollama, 88 input tokens, 55 output tokens, 143 total, reported cost=0, elapsed 16.485 seconds. Output: ציון המקור מאפשר לאמת את דיוק הטענה ומחזקת את אמינות המחקר על ידי מתן דרך לעוקב אחר המידע ולבסס את ההסקה והמסקנות באופן תקף ואמין.

Earlier offline invocation correctly refused concurrent state ownership; gateway invocation initially failed unknown model until provider registration. Smoke test is not a research-quality benchmark, tool-enabled agent qualification, or persistent deployment. No merge or paid provider use. Next: structured extraction fixtures, output validation, resource budgets, and restricted orchestration bridge.
