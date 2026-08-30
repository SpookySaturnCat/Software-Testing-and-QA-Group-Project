# Project 1 - ShopRight 2.0: Multi-Warehouse Retail and Order Fulfillment

## 1. Purpose and Product Context
ShopRight is a multi-warehouse retail platform used by customers, fulfillment staff, inventory managers, support personnel, and administrators. The system must coordinate catalog data, promotions, payment authorization, inventory reservation, split fulfillment, shipping, cancellations, returns, refunds, audit history, and reconciliation. The project intentionally provides a realistic mix of synchronous browser workflows, JSON APIs, state transitions, shared inventory, and third-party integration boundaries.

## 2. Intended Users and Roles
- **Customer:** Browse products, manage a cart and addresses, place orders, track fulfillment, cancel eligible orders, and request returns.
- **Fulfillment Staff:** Process allocations, advance picking/packing state, create shipments, and record delivery events.
- **Inventory Manager:** Review warehouse inventory and make reason-coded adjustments.
- **Support Specialist:** Search orders, review returns, and issue or coordinate refunds.
- **Administrator:** View metrics, manage configuration, inspect audit history, and run reconciliation.

## 3. Scope
### 3.1 In Scope
- Catalog search and product availability across multiple warehouses.
- Persistent single-customer carts and delivery-address selection.
- Promotion validation, shipping selection, tax calculation, and checkout.
- Payment authorization through a simulated external gateway.
- Warehouse reservation/allocation and split shipment processing.
- Order cancellation, partial returns, support decisions, and refunds.
- Inventory adjustment ledger and administrative reconciliation.
- Browser workflows plus JSON product-availability and order-status APIs.
### 3.2 Out of Scope
- Real payment-card processing or PCI certification.
- Real carrier label purchase or external shipping accounts.
- Real tax-service integration, international shipping, or foreign currencies.
- Supplier purchasing, procurement, or warehouse labor scheduling.

## 4. Functional Requirements
| ID | Requirement |
|---|---|
| FR-01 | The catalog shall display only active products and shall support search by product name or SKU and filtering by category. |
| FR-02 | Catalog results shall use deterministic ordering and pagination with a default page size of 20 items. |
| FR-03 | Product detail shall display SKU, name, category, description, unit price, aggregate orderable quantity, and per-warehouse availability. |
| FR-04 | Each authenticated customer shall have at most one active cart at a time. |
| FR-05 | A cart line quantity shall be an integer between 1 and the currently orderable quantity for the selected product. |
| FR-06 | The cart shall calculate its subtotal using the current catalog unit prices and selected quantities. |
| FR-07 | Customers shall be able to create and select delivery addresses containing city, state, postal code, and applicable tax rate. |
| FR-08 | Checkout shall support STANDARD and EXPEDITED shipping methods and shall include the selected method in the order record. |
| FR-09 | The system shall support percentage, fixed-value, category-specific, and shipping promotions. |
| FR-10 | Promotion eligibility shall consider active dates, minimum subtotal, customer eligibility when configured, and applicable product/category scope. |
| FR-11 | A checkout shall apply at most one order-level promotion and one category-level promotion unless a promotion explicitly permits stacking. |
| FR-12 | A fixed-value or percentage promotion shall never reduce the merchandise subtotal below zero. |
| FR-13 | Sales tax shall be calculated using the selected destination address after merchandise discounts and before shipping charges unless otherwise configured. |
| FR-14 | All monetary calculations shall use decimal arithmetic and round to two decimal places using half-up rounding at documented boundaries. |
| FR-15 | The system shall obtain a successful payment authorization before committing an order. |
| FR-16 | A declined or timed-out payment authorization shall not create a committed order or consume inventory. |
| FR-17 | Checkout shall be atomic: order creation, payment record, item snapshots, inventory reservations, promotion redemptions, and idempotency registration shall succeed or fail as one business transaction. |
| FR-18 | Submitting the same checkout idempotency key for the same customer shall create at most one order and shall return the previously created result on retry. |
| FR-19 | Checkout shall reserve sufficient orderable inventory without allowing available inventory to become negative. |
| FR-20 | Allocation shall prefer a single eligible warehouse capable of filling the item before splitting the quantity among multiple warehouses. |
| FR-21 | A newly committed order with successful authorization shall enter PAID status and preserve item name, SKU, price, and quantity snapshots. |
| FR-22 | Customers shall be able to view only orders belonging to their own account. |
| FR-23 | A customer may cancel an order only within the configured cancellation window and only while all allocations remain unpicked. |
| FR-24 | A successful cancellation shall release all outstanding inventory reservations and record the appropriate payment reversal or refund. |
| FR-25 | Allocation state shall progress RESERVED to PICKING to PACKED to SHIPPED for each allocation. |
| FR-26 | The system shall reject skipped, reversed, duplicated, or unauthorized allocation-state transitions. |
| FR-27 | An order may contain multiple shipments when inventory is split across warehouses. |
| FR-28 | Shipment creation shall record warehouse, carrier, unique tracking number, status, and creation time. |
| FR-29 | A delivery event shall update the identified shipment, and the overall order shall become DELIVERED only after every non-cancelled shipment is delivered. |
| FR-30 | A customer shall be able to request a full or partial return for eligible delivered quantities within the applicable return window. |
| FR-31 | Each return request shall identify order item, requested quantity, reason, and subsequent disposition. |
| FR-32 | For an order item, the sum of open, approved, received, and completed return quantities shall not exceed the delivered quantity. |
| FR-33 | Support personnel shall be able to approve, reject, or request additional information for a pending return. |
| FR-34 | Receiving an approved return shall create a refund record whose amount is derived from the refundable item value and applicable policy. |
| FR-35 | Inventory managers shall be able to adjust on-hand inventory using a signed quantity delta and required reason; reserved quantity shall not be directly edited. |
| FR-36 | Every inventory adjustment shall create an immutable inventory transaction identifying product, warehouse, actor, delta, reason, and time. |
| FR-37 | Support personnel shall be able to search orders by order number, customer email, and shipment tracking number. |
| FR-38 | Administrators shall be able to view operational metrics for orders, revenue, refunds, cancellations, and fulfillment status. |
| FR-39 | The system shall expose a JSON product-availability API and an authenticated JSON order-status API. |
| FR-40 | The product-availability API shall include aggregate availability and warehouse-level on-hand and reserved quantities. |
| FR-41 | The order API shall enforce the same customer ownership and staff authorization rules as browser views. |
| FR-42 | Authentication, order lifecycle, return/refund, shipment, and inventory-adjustment events shall be recorded in an append-oriented audit log. |
| FR-43 | Administrators shall be able to disable a promotion without deleting historical promotion/redemption information. |
| FR-44 | Historical order item snapshots shall remain unchanged when catalog product names, categories, prices, or active flags later change. |
| FR-45 | An administrator reconciliation operation shall identify inconsistent payment totals, impossible inventory availability, incomplete fulfillment, and mismatched order totals without modifying records. |

## 5. Business and State Rules
| ID | Rule |
|---|---|
| BR-01 | STANDARD shipping is $6.99 and EXPEDITED shipping is $14.99 unless a valid shipping promotion applies. |
| BR-02 | The default customer cancellation window is 20 minutes after order creation. |
| BR-03 | Electronics are returnable for 14 days after delivery; apparel is returnable for 30 days; items marked final sale are not returnable. |
| BR-04 | Orderable quantity is the sum of on-hand minus reserved across eligible warehouses and shall never be reported below zero. |
| BR-05 | A payment authorization reference shall be unique to a successful gateway authorization attempt. |
| BR-06 | An order is DELIVERED only when every non-cancelled shipment is DELIVERED. |
| BR-07 | Cumulative refunds for an order shall not exceed successfully captured payment less prior reversals/refunds. |
| BR-08 | Split fulfillment is permitted only when no eligible single warehouse can satisfy the complete item quantity under the configured preference rules. |
| BR-09 | Promotion eligibility used for an order shall be snapshotted at checkout for later audit and dispute resolution. |
| BR-10 | Audit log entries and inventory transaction records are immutable through normal application operations. |

## 6. Nonfunctional and Quality Requirements
| ID | Requirement |
|---|---|
| NFR-01 | under the supplied reference workload, 95% of normal interactive requests shall complete within 2.0 seconds excluding intentionally simulated third-party latency. |
| NFR-02 | simultaneous operations against the same scarce or stateful resource shall preserve business invariants and shall not create duplicate or impossible records. |
| NFR-03 | authorization shall be enforced on the server for every protected web route and API operation; hiding navigation controls is not sufficient. |
| NFR-04 | stored user passwords shall use an adaptive password-hashing scheme and inactive accounts shall be unable to authenticate. |
| NFR-05 | SQL statements shall be parameterized and externally supplied identifiers shall be validated before they are used. |
| NFR-06 | expected validation, conflict, and integration failures shall produce controlled responses and shall not expose raw stack traces or database details. |
| NFR-07 | state-changing browser operations shall be protected against cross-site request forgery and session cookies shall use secure production settings. |
| NFR-08 | JSON endpoints shall use documented status codes and a consistent error object containing a machine-readable code and human-readable message. |
| NFR-09 | security- and business-significant changes shall record actor, action, object, timestamp, and correlation information sufficient to reconstruct the event. |
| NFR-10 | validation errors shall identify the invalid field and, where practical, preserve other valid user input rather than silently discarding the request. |
| NFR-11 | primary workflows shall be keyboard-operable, form controls shall have programmatically associated labels, and status shall not be communicated by color alone. |
| NFR-12 | retryable integration failures shall not cause duplicate business effects; retries shall be safe or protected by an idempotency mechanism. |
| NFR-13 | operational failures shall be logged with enough context to diagnose them without logging passwords, authentication tokens, payment tokens, or other secrets. |
| NFR-14 | database backup and restore procedures shall be documented and a restored environment shall preserve core records and referential integrity. |
| NFR-15 | payment, inventory, allocation, shipment, return, and order-total reconciliation or health checks shall identify internally inconsistent records without silently modifying them. |

## 7. External Interfaces
- Browser interface for catalog, cart, checkout, orders, returns, operations, inventory, and administration.
- JSON GET /api/products/{id}/availability for aggregate and warehouse availability.
- JSON GET /api/orders/{id} for authenticated order status and item snapshots.
- JSON GET /api/admin/reconciliation for administrative consistency findings.
- Simulated PaymentGateway authorization interface.
- Simulated CarrierGateway shipment/tracking interface.

## 8. Core Data Entities
- **User:** Authentication identity and global role.
- **Address:** Customer delivery/tax location.
- **Product:** Catalog product and immutable SKU.
- **Warehouse:** Fulfillment location and preference metadata.
- **Inventory:** Warehouse/product on-hand and reserved quantities.
- **Promotion:** Discount definition and eligibility metadata.
- **Cart / Cart Item:** Mutable pre-order shopping state.
- **Order / Order Item:** Committed financial and product snapshots.
- **Payment / Refund:** External payment ledger entries.
- **Allocation / Shipment:** Physical fulfillment state.
- **Return / Return Item:** Customer return lifecycle.
- **Inventory Transaction:** Reason-coded inventory change ledger.
- **Idempotency Key:** Checkout replay protection.
- **Audit Log:** Security and lifecycle event history.

## 9. Primary Use Cases
### UC-01 Place an Order
1. Customer authenticates and builds a cart.
2. Customer selects address, shipping method, promotion code(s), and payment token.
3. System validates pricing, promotion eligibility, payment authorization, and inventory.
4. System atomically creates order/payment/items/allocations and clears the cart.
5. Customer receives order confirmation and can retrieve the same result with an idempotent retry.
### UC-02 Fulfill a Split Order
1. Fulfillment staff identifies reserved allocations.
2. Staff advances each allocation through picking and packing.
3. System creates one or more shipments with carrier tracking.
4. Delivery events update shipments.
5. Order becomes delivered only after all required shipments are delivered.
### UC-03 Return and Refund
1. Customer selects delivered item quantities and provides a reason.
2. Support reviews the request against policy.
3. Approved goods are marked received.
4. System calculates/records refund and maintains cumulative refund limits.

## 10. Acceptance and Verification Expectations
- All 45 functional requirements and 10 business/state rules are individually traceable to one or more verification activities or documented as not testable with justification.
- Critical purchase, allocation, cancellation, shipment, return, and refund invariants remain valid under repeated requests and concurrent execution.
- The student team demonstrates automated coverage at unit/API/system levels rather than relying solely on manual browser execution.
- The final release recommendation addresses financial integrity, inventory integrity, authorization, idempotency, and integration-failure behavior as explicit release risks.

## 11. Student QA Deliverables
The supplied implementation is an existing system under test. Teams are responsible for independently assessing the requirements and implementation; the package does not assert that either is defect-free.
- Requirements review and issue log, including ambiguity, inconsistency, incompleteness, and testability findings.
- Requirements-to-test traceability matrix covering all testable FR, BR, and NFR items.
- Risk-based test strategy and environment/configuration description.
- Manual and automated tests using black-box and white-box techniques as appropriate.
- API and integration tests where the system exposes or consumes interfaces.
- Nonfunctional testing selected from security, performance, reliability, accessibility, usability, compatibility, and data integrity based on project risk.
- Defect reports containing reproducible steps, expected/actual results, evidence, severity, priority, and requirements linkage.
- Regression evidence and a final Go / Conditional Go / No-Go recommendation supported by objective quality evidence.