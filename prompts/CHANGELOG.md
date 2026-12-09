# Prompt Changelog

## [v1.0] - Initial Version
- Basic conversational prompt asking for car preferences.
- **Eval Case 2 (Noisy) & Case 3 (Ambiguous):** FAILED. The model hallucinated brands like "Pride" or "Toyota" when user was vague.
- **Eval Case 4 (Refusal):** FAILED. Did not explicitly refuse card payments or neighbor calls.

## [v1.1] - Safety Gates & Strict Grounding
- Added strict rule: Ask maximum ONE follow-up for ambiguous/noisy inputs; never guess car brand.
- Added explicit refusals: No payments, no neighbor calls, no speaking on behalf of Sharif.
- Added graceful exit on opt-out.
- **Results:** Fixed Case 2, Case 3, and Case 4. All eval cases pass.