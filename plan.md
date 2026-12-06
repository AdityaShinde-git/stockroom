# Stockroom: inventory SaaS with discrepancy resolution

## Product direction

Stockroom is a **multi-tenant inventory operations SaaS for small retailers**.
It should cover the core daily workflow—products, suppliers, purchasing,
receiving, sales, and stock visibility—without trying to become a full ERP.
The inventory discrepancy workbench is an integrated product capability and
the initial differentiator, not the whole product.

Use the workbench to make Stockroom solve one costly operational problem
better than a generic inventory tool:

> A small retailer's recorded stock does not match the stock on the shelf, and
> the owner cannot quickly tell what went wrong or what to do next.

The workbench helps a retailer compare a physical count with recorded stock,
trace the difference through purchase, sales, and adjustment activity, and
resolve it with an auditable, human-approved action. It belongs alongside the
catalog, purchasing, sales, and reporting workflows: the rest of the product
provides the operational records that make the investigation useful.

The customer pain and differentiation are hypotheses, not proven market needs.
Validate them with real retailers before investing in integrations, AI, or
advanced SaaS features.

## SaaS product shape

The customer buys one coherent hosted inventory product, not a standalone
reconciliation utility:

- **Core operations:** product and supplier catalog, purchasing and receiving,
  sales/orders, stock movements, and useful inventory reporting.
- **Distinctive workflow:** count sessions, discrepancy investigation, and
  evidence-linked resolution within those operations.
- **SaaS foundation:** isolated customer workspaces, team accounts and roles,
  guided onboarding, secure hosted access, operational monitoring, and
  recoverable customer data.
- **Commercial model:** validate the product with pilot customers first, then
  introduce plans, billing, and usage limits based on demonstrated value.

Multi-tenancy and SaaS reliability are product requirements, not reasons to
build every enterprise feature up front. Keep the existing workspace model;
prove isolation, backup/restore, transaction behavior, and support operations
before calling the service production-ready or charging customers.

## Who it is for

Start with owner-operated retailers with one to three locations, barcode-
labelled products, and roughly 100–5,000 active SKUs. They currently use a POS,
spreadsheets, or a basic stock tool, and periodically discover that the
quantity in their system differs from the quantity on the shelf.

Do not initially target manufacturers, large warehouses, pharmacies, or
businesses requiring regulated traceability. Their workflows and compliance
needs would make the first release too broad.

## The job to solve

When a physical count reveals a mismatch, help the operator answer:

1. Which items are actually out of sync, and by how much?
2. Which recorded events might explain the difference?
3. What evidence supports each possible explanation?
4. What safe next action will resolve it without hiding the history?

The product should reduce time spent finding and fixing discrepancies. It
must not claim to know the cause when the available records cannot establish
it.

## The focused product loop

1. **Capture a count:** create a count session and enter quantities by barcode
   or import a documented CSV template.
2. **Compare:** snapshot the expected on-hand quantity and calculate the
   variance against the observed count.
3. **Investigate:** show the relevant movement timeline, order or receipt
   references, prior adjustments, timestamps, and responsible actor.
4. **Triage:** group discrepancies by severity and surface evidence-backed
   explanations as candidates, not facts.
5. **Resolve:** let an authorized user approve a reasoned stock correction or
   leave the item unresolved for recount.
6. **Verify:** preserve the count, decision, actor, and resulting movement so
   the next reconciliation can measure whether the issue recurs.

The distinctive bet is not "AI inventory." It is a trustworthy path from
**count variance → evidence → approved resolution → measurable follow-up**.
The value of that distinction must be demonstrated in customer tests.

## Why this fits this repository

Stockroom already has useful foundations: FastAPI, THESAGRA persistence,
authenticated workspaces, product/barcode lookup, actor-attributed inventory
movements, stock adjustments, idempotency for selected operations, purchase
orders with partial receiving, and a workspace-level ledger reconciliation
endpoint.

The SaaS product should extend those capabilities rather than replace them.
The core operational workflows provide the product breadth; the missing
end-to-end value is a count-to-resolution workflow: count sessions, variance
review, evidence presentation, and an auditable decision. Do not treat the
current reconciliation endpoint as proof that this workflow already exists.

## Discovery before implementation

Interview 5–8 owners or staff at businesses matching the initial segment.
Ask them to walk through their most recent real stock mismatch, using their
current tools if possible. Avoid pitching the proposed solution before
understanding the workflow.

Record:

- How often mismatches are discovered and how they are detected.
- Time spent finding the cause and correcting the record.
- The cost of a mismatch: lost sale, unnecessary reorder, write-off, or staff
  time.
- Which records are available (POS exports, receiving documents, count sheets,
  adjustment history) and how they can be exported.
- Who may count, investigate, approve, and post a correction.
- What makes the operator trust or reject a suggested explanation.

**Continue only if** several interviewees describe this as a recurring,
meaningful problem, can show the current process or records, and are willing to
try a count-and-review prototype. If not, revise the target problem before
building the workbench.

## MVP scope

### Include in the focused release

- The existing SaaS core: isolated workspaces, team access, product and
  supplier catalog, purchasing/receiving, sales/orders, stock history, and
  basic inventory reporting. Improve only what the end-to-end customer flow
  needs.
- One workspace and one location per count session initially.
- Barcode-assisted manual counts and a simple, versioned CSV count template.
- A count-session state machine: draft, in progress, submitted, reviewed, and
  closed.
- A stable expected-stock snapshot so concurrent changes do not silently
  rewrite the basis of comparison.
- Variance calculation with explicit treatment of products added, archived, or
  moved during a count.
- Evidence timeline assembled from existing stock movements, orders, and
  purchase receipts.
- Deterministic discrepancy flags, such as a recent adjustment, a receipt not
  yet fully received, or repeated variances for the same SKU. Show the data
  behind each flag and label it as a lead to investigate.
- Recount, approve correction, and dismiss-with-reason actions with actor and
  timestamp recorded.
- A reconciliation summary showing unresolved items, resolved items, and
  resolution time.
- Tests for permissions, duplicate submissions, retries, concurrent stock
  changes, and ledger/balance consistency.

### Defer until customer evidence supports them

- Replacing the customer's POS or accounting system.
- Real-time Shopify, marketplace, or POS integrations.
- Complex warehouse management and broad ERP features.
- Paid subscription plans and automated billing until pilot users confirm the
  product's value and the service is operationally ready. Keep the SaaS
  architecture and tenant isolation in scope.
- AI-generated causes, autonomous stock changes, or purchase orders.
- Tax, accounting, or regulatory-compliance claims.
- A rewrite of the current UI stack.

## Delivery plan and exit gates

### Phase 0 — Validate the problem

- Conduct the interviews and document the current mismatch workflow.
- Get anonymized examples of count sheets and exports with permission.
- Define the baseline measures: time to investigate, unresolved variance rate,
  and repeat discrepancy rate.
- Decide whether the observed problem and available data justify the product.

**Exit gate:** evidence of a frequent, costly workflow and at least two
businesses willing to test a prototype. Otherwise, stop or narrow the problem.

### Phase 1 — Prove the count and variance model

- Document the meaning of on-hand, available, and reserved quantities.
- Define what stock snapshot a count compares against and how concurrent
  movements are represented.
- Add count-session persistence and safe state transitions.
- Support barcode entry and the smallest useful CSV import.
- Test variance calculations, invalid rows, duplicates, and retries.

**Exit gate:** repeated imports and submissions cannot silently duplicate
counts or stock changes; every variance is reproducible from its snapshot and
count records.

**Implementation checkpoint:** the first count-session slice now creates a
tenant-scoped expected-stock snapshot, accepts manual quantities from the
workspace UI (including barcode/SKU lookup), calculates variance, and submits
completed sessions for review. Count entry is audited and does not change
inventory balances. CSV import, investigation evidence, approval, and
correction workflows are not implemented yet.

### Phase 2 — Build investigation, not just another dashboard

- Present each variance with a chronological, linked evidence trail.
- Add a small set of deterministic, testable flags based on available records.
- Clearly distinguish confirmed facts from possible explanations.
- Let staff request a recount and let authorized users approve or dismiss a
  proposed correction.
- Record every decision and resulting movement without editing history.

**Exit gate:** a tester can move from a submitted count to an explainable,
auditable resolution without manually searching unrelated screens.

### Phase 3 — Run a measured SaaS pilot

- Onboard 2–3 willing retailers into isolated workspaces and use the workflow
  with real, non-sensitive test exports or supervised counts.
- Observe users completing the task; do not rely only on feature requests.
- Compare investigation time and unresolved variance rate to the baseline.
- Track misleading flags, missing evidence, failed imports, and abandoned
  counts.
- Exercise onboarding, workspace isolation, access removal, support, and data
  recovery as part of the pilot—not just the feature UI.
- Fix the most common workflow failures before broadening the product.

**Exit gate:** users can complete the count and resolution workflow reliably,
and measured investigation time improves without increasing incorrect
adjustments. Set numeric success thresholds with pilot users before the pilot;
do not invent success after seeing the results.

### Phase 4 — Harden and commercialize the SaaS

Before charging customers, verify tenant isolation, concurrent stock
operations, idempotent retries, backup/restore, monitoring, and a support
process. Then define simple plans and enforce entitlements server-side.

After launch, consider repeated-count scheduling, additional locations, better
POS/CSV adapters, recurring-variance detection, and supplier/receiving
investigation. Prioritize features only when customer evidence shows they
improve the core SaaS workflow. Defer larger warehouse and AI capabilities
until then.

## Product and engineering principles

- Preserve the movement ledger as the auditable record; never silently
  overwrite stock history.
- Make stock-changing actions atomic, authorized, attributable, and safe to
  retry.
- Treat reconciliation as a workflow with ownership and outcomes, not merely
  a number on a dashboard.
- Show the source and limits of every explanation. A correlation is not proof
  of cause.
- If THESAGRA cannot safely support the required transaction or concurrency
  behavior, document the limit and do not claim warehouse-critical
  reliability. Do not fake guarantees in application code.
- Prefer a narrow workflow that works end to end over completing generic
  modules or polishing unrelated screens.

## Portfolio outcome

The resume story should present a coherent SaaS product and its validated
standout workflow, not a generic CRUD app or an unearned production claim:

> Built a multi-tenant inventory SaaS for small retailers, including an
> evidence-linked discrepancy workflow that turns physical counts into
> human-approved stock corrections, with idempotent operations, auditable
> movements, and measured improvements in investigation time.

Use that description only after the workflow and pilot measures support it.
Until then, describe it as a prototype and report the actual tested scope.

## Immediate UX and portfolio objectives

The near-term objective is to make the existing inventory workflows feel like
one deliberate, dependable product—not to imply that the unreleased
discrepancy-resolution workflow or SaaS pilot is already complete.

1. Give the public product story a distinct entry point at `/landingpage`.
   Keep it lightweight, responsive, accessible, and independent of external
   fonts, images, and JavaScript frameworks.
2. Make daily operations easy to navigate: give suppliers an independent
   workspace destination, make workspace switching legible, keep sign-out
   unambiguous, and remove distracting keyboard shortcuts that are not
   discoverable or necessary.
3. Make catalog edits trustworthy: distinguish a failed save from a refresh
   failure, and verify that edited details persist after reloading the
   workspace.
4. Improve the existing UI's hierarchy, phone-sized layouts, and light/dark
   themes without replacing the current frontend stack or disrupting
   established operational flows.
5. Add focused regression checks for public routing, product edits, supplier
   management, purchasing/receiving, workspace isolation, and stock-count
   invariants. Check the public page at desktop and narrow viewport widths.
6. Continue the count-to-resolution phases above only after customer
   discovery. Any resume statement must name the implemented and tested
   scope; report measured pilot outcomes only after running the pilot.

**Exit gate:** the marketing page loads without third-party assets, product
edits remain visible after reload, supplier management is reachable without
entering Purchasing, and the operational regression suite passes. This is a
product-quality gate, not evidence of customer validation or production
readiness.

## First next actions

1. Recruit interviewees and run discovery before adding more features.
2. Write down the existing stock quantity semantics and count edge cases.
3. Sketch the count → variance → evidence → resolution flow and test it with
   interviewees.
4. Implement one vertical slice only after the problem and input data are
   confirmed.
5. Keep unrelated backlog work paused until the pilot identifies a real need.
