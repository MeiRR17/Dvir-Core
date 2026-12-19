# IEA synthetic evidence extraction comparison

2026-12-19, cycles 022–024. Same Hebrew synthetic fixture and revised prompt, sequential Gateway calls to Ollama, strict validator at b864aa86. Regression suite at 5392675 passed all seven subcases on Mac.

| Model | Elapsed seconds | Input | Output | Total | Strict gate |
|---|---:|---:|---:|---:|---|
| DictaLM Nemotron 12B | 7.131 | 183 | 38 | 221 | FAIL: Markdown fences |
| DictaLM 24B Thinking | 25.289 | 182 | 120 | 302 | PASS |
| Qwen3.5 27B | 25.120 | 177 | 41 | 218 | PASS |

All three extracted S1, 2025-01-02, הקמת ועדה, unknown correctly. The 12B response wrapped the object in Markdown. The other two returned raw JSON. No paid provider used. One fixture, one run per model, no controlled warm-up or repeated measurements; elapsed time includes gateway and possible model loading. No general quality ranking or production acceptance. Next: expand fixtures, repeat runs, validate source provenance and contradictory evidence, then qualify routing.
