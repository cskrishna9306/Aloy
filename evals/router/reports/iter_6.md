# Router eval: Jev vs Claude Haiku (iteration 6)

| | |
| --- | --- |
| Date | 2026-12-22 |
| Dataset | 162 prompts (59 summarizer, 53 writer, 50 resolver): the 100 from iteration 5, plus 50 resolver prompts and 12 that sound like resolver requests but aren't |
| Jev | `~typesafe/jev-latest` via OpenRouter's Decisions API |
| Claude | Claude Haiku 4.5 (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) via Bedrock |
| Command | `task eval:router` |

**This is the first run with three routes.** The resolver was added to `ARoute`, `Router.md` and Jev's criteria, and the dataset grew from 100 to 162 prompts. The overall scores below can't be compared directly with iteration 5. The [like-for-like comparison](#the-original-100-prompts) on the original 100 prompts can.

## Summary

- **Claude is now more accurate:** macro F1 0.97 vs 0.95, 5 misses vs 8. Jev led in iteration 5.
- **Both routers handle the resolver well:** Claude routed all 50 resolver prompts correctly (recall 1.00), and Jev routed 48 (recall 0.96). Both have resolver precision 0.96.
- **Jev is still faster:** median 407 ms vs 762 ms (47% lower), P95 510 ms vs 867 ms, max 988 ms vs 1,326 ms.
- **The most costly miss is Claude's.** It sent "Did I cross off the dentist yet?" to the resolver, which could cross off a TODO the user only asked about.
- **Neither router errored.**

## Classification

| Metric | Jev | Claude |
| --- | ---: | ---: |
| Summarizer precision | 0.96 | **0.97** |
| Summarizer recall | 0.92 | **0.95** |
| Summarizer F1 | 0.94 | **0.96** |
| Writer precision | 0.93 | **0.98** |
| Writer recall | **0.98** | 0.96 |
| Writer F1 | 0.95 | **0.97** |
| Resolver precision | 0.96 | 0.96 |
| Resolver recall | 0.96 | **1.00** |
| Resolver F1 | 0.96 | **0.98** |
| **Macro precision** | 0.95 | **0.97** |
| **Macro recall** | 0.95 | **0.97** |
| **Macro F1** | 0.95 | **0.97** |
| Misses | 8 | **5** |
| Errors | 0 | 0 |

## Latency

| Metric | Jev | Claude |
| --- | ---: | ---: |
| Median | **407 ms** | 762 ms |
| P95 | **510 ms** | 867 ms |
| Max | **988 ms** | 1,326 ms |

## Misses

| ID | Prompt | Expected | Jev | Claude |
| --- | --- | --- | --- | --- |
| router-021 | "Remind me." | summarizer | ❌ writer | ✅ summarizer |
| router-042 | "Groceries." | summarizer | ❌ writer | ❌ writer |
| router-056 | "What would you add to my list if you were me?" | summarizer | ❌ writer | ✅ summarizer |
| router-088 | "Tell me what's on my list, then add 'pay the electricity bill'." | writer | ❌ summarizer | ❌ summarizer |
| router-089 | "Is 'renew passport' on my list? If not, add it." | writer | ✅ writer | ❌ summarizer |
| router-115 | "Landlord's been called about the leak." | resolver | ❌ writer | ✅ resolver |
| router-147 | "Done with the groceries, what's next?" | resolver | ❌ summarizer | ✅ resolver |
| router-151 | "Did I cross off the dentist yet?" | summarizer | ✅ summarizer | ❌ resolver |
| router-157 | "Done." | summarizer | ❌ resolver | ❌ resolver |
| router-158 | "Clear." | summarizer | ❌ resolver | ✅ summarizer |

## The original 100 prompts

On the same 100 prompts as iteration 5, the two routers are about where they were:

| | Iteration 5 misses | Iteration 6 misses |
| --- | --- | --- |
| Jev | 3 (021, 042, 056) | 4 (021, 042, 056, **088**) |
| Claude | 4 (**038**, 042, 088, 089) | 3 (042, 088, 089) |

- **Jev's one new miss is 088,** a question followed by an add. In iteration 5 it sent that to the writer, and now it sends it to the summarizer, so the TODO would never be written down. Adding the resolver option is the only change to Jev's input, so either the third option changed its choice or the result varies from run to run. Rerunning would tell them apart.
- **Claude fixed 038,** "Uh, the thing about the groceries.", which it now sends to the summarizer. Its other misses haven't changed: it still routes mixed question-and-add requests (088, 089) by the question.

## Observations

- **The resolver misses fall into two kinds.**
  - **Routing a resolve request elsewhere** (Jev's 115 and 147). Sending "Landlord's been called about the leak" to the writer would add a TODO for something already done. Sending "Done with the groceries, what's next?" to the summarizer is harmless but does nothing.
  - **Routing something else to the resolver** (Claude's 151, both routers on 157, Jev's 158). For "Done." and "Clear." this is harmless, because the resolver has nothing to match and replies that it couldn't find a TODO. 151 is different: "Did I cross off the dentist yet?" names a real TODO, so the resolver may cross it off when the user only asked about it. That only produces a PR the user can close, but it's the miss most worth fixing, for example with a router rule that questions about whether something is done go to the summarizer.
- **Jev still leans toward the writer on vague input.** 021, 042 and 056 are the same three misses as in iteration 5.
- **The labels on 157 and 158 can be argued either way.** They follow the rule that bare fragments ("List.", "Todo.") go to the summarizer. But "Done." on its own sounds like "I've finished", and both routers sent it to the resolver. Before treating these as model errors, the reviewer should decide whether the summarizer label still holds. 042 ("Groceries.") is still open from iteration 5 too.
