# Assistant evaluation

`python -m job_radar.cli ai-eval` (needs local AI on and Ollama running)

- **`questions.json`** (tracked): fixed questions with objective checks. Run it before and after a
  change to a prompt, a model or the retrieval, and keep the results (`eval/results/*.json`,
  not tracked). `--compare eval/results/<earlier>.json` lists questions that changed.
- **`pairs.json`** (yours, not tracked: it quotes your CV): requirement / CV-line pairs labelled
  `direct`, `transferable` or `missing`. `ai-eval --make-sheet` writes a starting file from the jobs
  you have analysed (labels empty: fill them in yourself, from jobs you care about). The command
  then reports how the embedding model and the two cut-offs agree with your labels and how many
  "direct" calls were false. Fit cut-offs on one set and check them on another (`set` names a
  group); pairs with an empty label are ignored.

Format of `pairs.json`:

```json
{"pairs": [{"requirement": "...", "cv_line": "...", "label": "direct", "set": "first"}]}
```
