# Router eval: Jev vs Claude Haiku (iteration 5)

| | |
| --- | --- |
| Date | 2026-12-16 |
| Dataset | 100 prompts (51 summarizer, 49 logger), 80 of them deliberately ambiguous |
| Jev | `~typesafe/jev-latest` via OpenRouter's Decisions API |
| Claude | Claude Haiku 4.5 (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) via Bedrock |
| Command | `task eval:router` |

## Summary

- **Jev is slightly more accurate:** macro F1 0.97 vs 0.96, 3 misses vs 4.
- **Jev is faster:** median 529 ms vs 790 ms (33% lower), P95 648 ms vs 924 ms, max 743 ms vs 1,502 ms.
- **The two routers make different kinds of mistakes:**
  - Every Jev miss sends a vague request to the logger.
  - Claude misses in both directions, and both of its logger misses are mixed requests: it routes on the question and ignores the "add".
- **Neither router errored.**

## Classification

| Metric | Jev | Claude |
| --- | ---: | ---: |
| Summarizer precision | **1.00** | 0.96 |
| Summarizer recall | 0.94 | **0.96** |
| Summarizer F1 | **0.97** | 0.96 |
| Logger precision | 0.94 | **0.96** |
| Logger recall | **1.00** | 0.96 |
| Logger F1 | **0.97** | 0.96 |
| **Macro precision** | **0.97** | 0.96 |
| **Macro recall** | **0.97** | 0.96 |
| **Macro F1** | **0.97** | 0.96 |
| Misses | **3** | 4 |
| Errors | 0 | 0 |

## Latency

| Metric | Jev | Claude |
| --- | ---: | ---: |
| Median | **529 ms** | 790 ms |
| P95 | **648 ms** | 924 ms |
| Max | **743 ms** | 1,502 ms |

## Misses

| ID | Prompt | Expected | Jev | Claude |
| --- | --- | --- | --- | --- |
| router-021 | "Remind me." | summarizer | ❌ logger | ✅ summarizer |
| router-038 | "Uh, the thing about the groceries." | summarizer | ✅ summarizer | ❌ logger |
| router-042 | "Groceries." | summarizer | ❌ logger | ❌ logger |
| router-056 | "What would you add to my list if you were me?" | summarizer | ❌ logger | ✅ summarizer |
| router-088 | "Tell me what's on my list, then add 'pay the electricity bill'." | logger | ✅ logger | ❌ summarizer |
| router-089 | "Is 'renew passport' on my list? If not, add it." | logger | ✅ logger | ❌ summarizer |

## Observations

- **Jev leans toward the logger on vague input.** All three of its misses go against the rule that ambiguous input defaults to the summarizer: a bare "Remind me.", a single noun, and a request for advice that mentions "add". It never missed a real logger request.
- **Claude routes mixed requests by the question.** Both mixed prompts that combine a question with an add went to the summarizer, so the TODO would never be written down. For the user, that is the costlier mistake: a missed log is lost silently, while a wrong summary is obvious and harmless.
- **The labels on 038 and 042 can be argued either way.** Both "groceries" fragments are ambiguous, and the routers disagree with each other on one of them. Before treating them as model errors, the reviewer should decide whether the summarizer label still holds.
