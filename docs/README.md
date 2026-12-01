# Submission pack

| Document | What it contains |
|---|---|
| [REPORT.md](REPORT.md) | Project report: problem, objectives, design, algorithms, results with figures, testing, limitations, references |
| [ALGORITHMS.md](ALGORITHMS.md) | Every algorithm: the question it answers, method, complexity, correctness argument, tests |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System, request-flow and data-model diagrams; module map; quality gates |
| [RESULTS.md](RESULTS.md) | All result tables, generated from real runs (do not edit by hand) |
| [SLIDES.md](SLIDES.md) | Presentation slides (Markdown; `npx @marp-team/marp-cli docs/SLIDES.md --pptx` makes a PowerPoint) |
| [VIVA.md](VIVA.md) | Likely viva questions with short answers and proofs |

## Regenerating figures and results

```bash
pip install -r docs/requirements.txt
python -m docs.build_figures
```

This reruns every analysis with the planner's default settings and rewrites `img/*.png`,
`RESULTS.md` and `results.json`. Run it after changing the model, so the report's numbers stay true.
