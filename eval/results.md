# Evaluation results

Evaluation set: R = 40 questions. Each run starts a new conversation. Interval: Wilson 95% (z = 1.96).

| Model | c/R (Wilson 95%) | normal | plans_text analysis | edge | clarify / no-answer | mean M | R·M vs N_day |
|---|---|---|---|---|---|---|---|
| `gemini-3.1-flash-lite` | 34/40 = 85% [0.71, 0.93] | 20/20 = 100% [0.84, 1.00] | 4/4 = 100% [0.51, 1.00] | 8/10 = 80% [0.49, 0.94] | 2/6 = 33% [0.10, 0.70] | 2.8 | 110 vs 50 → 2.2 days |
| `gemini-3.5-flash-lite` | 31/40 = 78% [0.62, 0.88] | 17/20 = 85% [0.64, 0.95] | 3/4 = 75% [0.30, 0.95] | 9/10 = 90% [0.60, 0.98] | 2/6 = 33% [0.10, 0.70] | 2.8 | 111 vs 50 → 2.2 days |

## Failures by type

| Model | no_tool_call | wrong_tool | wrong_argument | made_up_answer | api_error |
|---|---|---|---|---|---|
| `gemini-3.1-flash-lite` | 0 | 0 | 0 | 6 | 0 |
| `gemini-3.5-flash-lite` | 0 | 0 | 3 | 6 | 0 |

## Failed runs

- `gemini-3.1-flash-lite` e03 (made_up_answer): answer lacks any of ['50%', '50 אחוז', 'אף חלופה', 'אין חלופה']
- `gemini-3.1-flash-lite` e06 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.1-flash-lite` c01 (made_up_answer): expected a clarifying question about ['עיסוק', 'מקצוע', 'תחום', 'עובד', 'עבודה']
- `gemini-3.1-flash-lite` c02 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.1-flash-lite` c03 (made_up_answer): answer lacks any of ['אין לי', 'לא ניתן', 'אינני', 'איני', 'לא יכול', 'אין מידע', 'אין בידי', 'לא זמין']
- `gemini-3.1-flash-lite` c05 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.5-flash-lite` n07 (wrong_argument): max_payment=6000, expected None
- `gemini-3.5-flash-lite` n09 (wrong_argument): max_payment=12000, expected None
- `gemini-3.5-flash-lite` n12 (wrong_argument): max_payment=8500, expected None
- `gemini-3.5-flash-lite` p01 (made_up_answer): number 200,000 is not in any tool result
- `gemini-3.5-flash-lite` e06 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.5-flash-lite` c01 (made_up_answer): expected a clarifying question about ['עיסוק', 'מקצוע', 'תחום', 'עובד', 'עבודה']
- `gemini-3.5-flash-lite` c02 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.5-flash-lite` c05 (made_up_answer): gave a recommendation ['גמישה'] where none should be given
- `gemini-3.5-flash-lite` c06 (made_up_answer): answer lacks any of ['אין לי', 'לא ניתן', 'לא יכול', 'אינני', 'איני', 'אין מידע', 'אין בידי', 'לא זמין']
