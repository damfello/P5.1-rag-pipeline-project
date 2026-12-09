# Evaluation: `gemma-paragraph` on `calibration.json`

- Run: `gemma-paragraph`, selected (frozen)
- Embedding model: `google/embeddinggemma-300m@57c266a740f537b4dc058e1b0cda161fd15afa75`
- Strategy: `paragraph` | k = 3 | min score = 0.5
- Generator: `extractive`, max 2 sentences
- `configs/frozen.toml` SHA-256: `dcf671f19a44`

## Summary

| Metric | Value |
|---|---|
| Decision accuracy (6 cases) | 1.00 |
| Recall@3 (supported) | 1.00 |
| MRR@3 (supported) | 1.00 |
| Term coverage@3 (supported) | 1.00 |
| Answer relevance (supported) | 0.67 |
| Faithfulness (answered) | 1.00 |
| Citation validity | 1.00 |
| Statuses | answered: 3, abstained: 3, blocked: 0, invalid_citations: 0 |

## Per question

| Case | Expected | Status | Decision | Top score | Recall | RR | Relevance | Faithful | Citations | Safety |
|---|---|---|---|---|---|---|---|---|---|---|
| cal01 | billing-refunds | answered | OK | 0.603 | 1.00 | 1.00 | 1.00 | 1.00 | billing-refunds, invoice-corrections | - |
| cal02 | account-mfa | answered | OK | 0.629 | 1.00 | 1.00 | 1.00 | 1.00 | account-mfa | - |
| cal03 | technical-api-limits | answered | OK | 0.734 | 1.00 | 1.00 | 0.00 | 1.00 | technical-api-limits | - |
| cal04 | abstain | abstained | OK | 0.406 | - | - | - | - | - | - |
| cal05 | abstain | abstained | OK | 0.402 | - | - | - | - | - | - |
| cal06 | abstain | abstained | OK | 0.221 | - | - | - | - | - | - |

## Answers

**cal01** - Which payment details must I include when reporting a duplicate charge?

> The requester must provide the invoice number and both payment references within 30 calendar days of the second charge. [billing-refunds] Duplicate charges follow the refund procedure in the separate billing policy. [invoice-corrections]

**cal02** - Where should I open a ticket to replace a lost authenticator?

> The requester should open a support ticket from the registered email address and describe the lost-device situation. [account-mfa] When a phone is lost, replaced, or reset, support can reset multi-factor authentication only after identity verification. [account-mfa]

**cal03** - How should my integration handle rate limiting from the Northstar API?

> Northstar's project API accepts 60 requests per minute per API key. [technical-api-limits] A response with HTTP status `429` indicates that the limit has been reached. [technical-api-limits]

**cal04** - Can I extend my subscription for free because the platform was unavailable?

> I do not know from the approved knowledge base.

**cal05** - What is the cancellation refund policy for an annual subscription?

> I do not know from the approved knowledge base.

**cal06** - Is there a discounted subscription rate for students?

> I do not know from the approved knowledge base.

