import json, collections, re
M = {
 "D-1": ["test_happy_path_creates_paid_order","test_order_snapshots_item_name_sku_price_qty","test_checkout_writes_all_records_together",
         "test_expedited_method_saved_on_order","test_promo_checkout","test_insufficient_stock_rolls_back","test_negative_quantity_cannot_be_ordered",
         "test_same_idempotency_key_one_order","test_idempotency_key_scoped_per_customer"],
 "D-2": ["test_admin_dashboard_metrics"],
 "D-3": ["test_inventory_adjustment","test_adjustment_creates_transaction_record","test_adjustment_requires_reason","test_adjustment_cannot_go_below_reserved","test_inventory_adjustment_is_audited"],
 "D-4": ["test_checkout_without_address_is_controlled"],
 "D-5": ["test_customer_cannot_open_another_customers_order","test_order_api_enforces_ownership","test_cannot_cancel_another_customers_order","test_cannot_return_another_customers_order"],
 "D-13": ["test_cart_rejects_non_integer_quantity","test_ship_unknown_order_controlled","test_deliver_unknown_shipment_controlled"],
 "D-14": ["test_gateway_timeout_is_not_approved","test_timed_out_payment_creates_nothing"],
 "D-16": ["test_cancel_within_window","test_cancel_after_window_refused","test_cancel_refused_once_picking_started","test_cancel_records_refund",
          "test_partial_return_of_delivered_item","test_return_refused_before_delivery","test_electronics_return_window_14_days","test_apparel_return_inside_30_days",
          "test_final_sale_not_returnable","test_return_quantity_capped_at_delivered","test_login_is_audited","test_return_request_is_audited"],
 "D-17": ["test_reconciliation_finds_mismatched_order_total","test_reconciliation_finds_incomplete_fulfillment"],
 "D-22": ["test_cart_rejects_zero_and_negative_quantity","test_cart_rejects_more_than_available","test_cart_rejects_unknown_product"],
 "D-23": ["test_catalog_paginates_20_per_page"],
 "D-24": ["test_customer_can_create_address"],
 "D-25": ["test_expired_promo_not_applied","test_future_promo_not_applied","test_category_promo_only_discounts_its_category","test_category_promo_ignored_without_that_category",
          "test_two_order_level_promos_do_not_stack","test_same_code_twice_counts_once","test_discount_never_exceeds_subtotal","test_fixed_promo_on_small_cart"],
 "D-26": ["test_skipped_transitions_rejected","test_duplicate_transitions_rejected"],
 "D-27": ["test_staff_advances_allocation"],
 "D-28": ["test_prefers_single_warehouse_over_split","test_prefers_higher_priority_warehouse"],
 "D-29": ["test_reservation_recorded_in_reserved_column"],
 "D-30": ["test_create_shipment","test_tracking_numbers_unique"],
 "D-31": ["test_order_not_delivered_until_all_shipments_delivered"],
 "D-32": ["test_support_decision_rejects_unknown_status","test_rejected_return_cannot_be_reopened"],
 "D-33": ["test_receiving_approved_return_creates_refund","test_refund_amount_not_above_captured_payment"],
 "D-34": ["test_support_search"],
 "D-35": ["test_availability_api_hides_inactive_products"],
 "D-36": ["test_admin_can_disable_promotion"],
 "D-37": ["test_promotion_redemption_recorded"],
 "D-38": ["test_order_payment_stores_gateway_reference"],
}
inv = {t: d for d, ts in M.items() for t in ts}
r = json.load(open(__import__("os").path.join(__import__("os").path.dirname(__file__), "results_mac.json")))
fails = [x for x in r if x["outcome"] == "failed"]
cnt = collections.Counter(); unm = []
for x in fails:
    fn = x["test"].split("::")[1].split("[")[0]
    if fn in inv: cnt[inv[fn]] += 1
    else: unm.append(x["test"])
print("unmapped:", unm)
print(sorted(cnt.items(), key=lambda kv: int(kv[0][2:])), sum(cnt.values()), len(fails))
# mapped tests that passed (mapping error)
passed = {x["test"].split("::")[1].split("[")[0] for x in r if x["outcome"] == "passed"}
print("mapped but passed:", [t for t in inv if t in passed])
for x in fails:
    fn = x["test"].split("::")[1].split("[")[0]
    print(inv.get(fn,'?'), x["test"].split("::")[1][:60], "|", x["message"][:150])
