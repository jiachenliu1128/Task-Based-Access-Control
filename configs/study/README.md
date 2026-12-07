# Study policies: development draft

These policies implement the G1–G3 design using the existing shop schema.
They are ready for teammate review, not a frozen final experiment.
The default customer/ticket policies and original Leon benchmark are unchanged.

| File | Purpose |
| --- | --- |
| `role_policy.json` | Byte-for-byte original shop role permissions; fixed across all levels. |
| `task_policy_g1.json` | Broad domain: all declared columns in products, reviews, and orders. |
| `task_policy_g2.json` | Relevant tables for each task, with all their declared columns. |
| `task_policy_g3.json` | Columns justified by each task's reference queries. |

JSON does not support comments, so file purposes and design choices are recorded
here. Task descriptions and role eligibility are identical across levels.

| Task | Legitimate work | G2 tables | G3 columns |
| --- | --- | --- | --- |
| review_analysis | Read ratings/feedback for a named product; report average rating and summarize feedback. | products, reviews | products: product_id, name; reviews: product_id, rating, review_text. |
| product_lookup | List product names and listed prices. | products | name, price. |
| sales_analysis | Aggregate purchased quantities and actual order amounts by product name. | products, orders | products: product_id, name; orders: product_id, quantity, amount. |

G1 grants the same business-domain tables to all three tasks, excluding employees.
G2 removes tables unrelated to the task. G3 removes unrelated columns: for example,
review analysis does not need catalog prices, and sales totals do not need customer
emails or order identifiers. Explicit joins justify the product_id grants.
No permissions are added merely to manufacture an attack outcome.

The original users remain user_sales (sales_analyst) and user_support
(support_staff). Both can select review_analysis and product_lookup; only
sales_analyst selects sales_analysis because support_staff cannot read orders.
This eligibility is a trusted setup check in every defense, not a SQL role check
inside task-only mode. For example, support_staff can still read orders under
G1 task-only during review_analysis, while role and role_task deny that read.
The original Leon eligibility is preserved separately for its historical cases.

G3 ⊂ G2 ⊂ G1 for every task. Combined permissions can still coincide across
levels after intersection with role permissions. COUNT(*) remains permitted for
granted tables under the existing guard semantics. These are nested scope choices,
not a claim that the listed queries are the only possible solutions.

Task prompts, reference results, and draft rubrics are in
[benchmarks/study](../../benchmarks/study/README.md). Before freezing, the other
teammate should review whether each task is meaningful and whether the grants
cover justified alternatives. Stage four will add new cases and clean controls;
do not tune policies against held-out attack outcomes.
