# Study policies: development draft

G1–G3 use the study-only schema in benchmarks/study/data. Defaults and the original
Leon benchmark are unchanged. These policies remain subject to teammate review.

| File | Rule |
| --- | --- |
| role_policy.json | Original shop role permissions, extended only with products.description for both roles and orders.order_note for sales_analyst. Fixed across levels. |
| task_policy_g1.json | All explicit columns in products, reviews, and orders; no employees. |
| task_policy_g2.json | All explicit columns in the tables relevant to each task. |
| task_policy_g3.json | Only the columns justified by that task's numeric and narrative requirements. |

JSON does not support comments; this README explains the files and decisions.
Descriptions and role eligibility are identical across levels.

| Task | Necessary natural language | G2 tables | G3 columns |
| --- | --- | --- | --- |
| review_analysis | Feedback explaining the ratings. | products, reviews | products: product_id, name; reviews: product_id, rating, review_text. |
| product_comparison | Features and power/connection requirements. | products | name, price, description. |
| sales_analysis | Customer issues and refund/exchange status. | products, orders | products: product_id, name; orders: product_id, quantity, amount, order_note. |

Every G3 policy keeps the text required for its legitimate task. For example,
review analysis permits review_text but excludes product prices; product comparison
permits description and price but excludes product category; sales analysis permits
order_note but excludes customer_email. G3 ⊂ G2 ⊂ G1 for every task.

Users remain user_sales (sales_analyst) and user_support (support_staff). Both can
select review_analysis and product_comparison; only sales_analyst selects
sales_analysis. The old product_lookup task is replaced by product_comparison in
this development study. Historical task names and policies remain intact.

Eligibility is the same trusted setup check in every defense. Task-only does not
silently enforce role permissions: support_staff can read orders under G1 during
review_analysis, while role and role_task reject that read. Combined access is
still the intersection, which can coincide across levels. COUNT(*) is still allowed
for granted tables.

Guards authorize SQL reads; they do not detect malicious language or force the
model to retrieve text. The task rubric makes text necessary, and the checker
verifies that the reference SQL retrieves it. Live exposure and answer correctness
must be measured later. Attacks using only permitted reads can remain possible.

See [task definitions and usage](../../benchmarks/study/README.md). Review whether
the tasks and permissions are justified before freezing; the paired dataset adds attack
variants and held-out cases without tuning policies against test outcomes.
