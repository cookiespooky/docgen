---
description: "SAMPLE. An invoice for a service. The parties, the subject and the sum come from the contract or the agreement it rests on; nothing is invented. Make your own templates from your real documents with the doc-template skill, in your language."
---
# Invoice {{number}} — {{date}}

| | |
| --- | --- |
| **From** | {{seller.name}}, {{seller.address}} |
| **Tax ID** | {{seller.tax_id}} |
| **Bank** | {{seller.bank}}, account {{seller.account}}, {{seller.bank_code}} |
| **Bill to** | {{client.name}}, {{client.address}} |
| **Reference** | {{basis}} |

| # | Description | Qty | Price, {{currency}} | Amount, {{currency}} |
| --- | --- | --- | --- | --- |
| 1 | {{subject}} | 1 | {{amount}} | {{amount}} |

<p class="right"><b>Total: {{amount}} {{currency}}</b><br>{{tax_note}}</p>

Payment is due by {{due_date}}. Please quote «Invoice {{number}}» with the payment.

<br>

{{seller.name}} _______________
