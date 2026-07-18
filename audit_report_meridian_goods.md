# Audit Report — meridian_goods
*Generated: 2026-07-15 18:16 UTC*

## Summary

- ⛔ **Contradiction**: 14
- ⚠️ **Stale**: 7
- ⚪ **Orphaned**: 6
- ✅ **Match**: 0

---

## Findings

### ⛔ Contradiction

**Policy rule** `policy_refund_availability`: - **Full refund** is available within **30 days** of purchase for unused items in original packaging.
**Bot rule** `bot_return_eligible_rule`: IF days_since_purchase <= 30 AND item_condition == "unused" AND packaging == "original" THEN offer_full_refund()

Policy rule 'policy_refund_availability' can be violated by bot rule 'bot_return_eligib"""
test_verify.py — Tests for the Stage 4/5 ground-truth verifier.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.verify import verify_findings
from src.core.rule_matching import RulePair
from src.core.schema import Finding, FindingStatus, Rule, Source


def _rule(rid: str) -> Rule:
    return Rule(id=rid, source=Source.POLICY, raw_text="x", condition="a", action="b")


class TestVerifyFindings:
    def test_clean_run_passes(self):
        p, b = _rule("p1"), _rule("b1")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH)]
        report = verify_findings(pairs, findings, findings)
        assert report.ok
        assert not report.errors

    def test_missing_counterexample_on_contradiction_fails(self):
        p, b = _rule("p2"), _rule("b2")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.CONTRADICTION, counterexample=None)]
        report = verify_findings(pairs, findings, findings)
        assert not report.ok
        assert any("counterexample" in e for e in report.errors)

    def test_pair_count_mismatch_fails(self):
        p, b = _rule("p3"), _rule("b3")
        pairs = [
            RulePair(policy_rule=p, bot_rule=b, shared_variables=set()),
            RulePair(policy_rule=_rule("p4"), bot_rule=_rule("b4"), shared_variables=set()),
        ]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH)]
        report = verify_findings(pairs, findings, findings)
        assert not report.ok
        assert any("mismatch" in e for e in report.errors)

    def test_duplicate_pair_after_dedup_fails(self):
        p, b = _rule("p5"), _rule("b5")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        dupes = [
            Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH),
            Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH),
        ]
        report = verify_findings(pairs, dupes, dupes)
        assert not report.ok
        assert any("duplicate" in e.lower() for e in report.errors)le_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'days_since_purchase': 30, 'purchase_date': 0, 'current_date': 0, 'offer_full_refund': False, 'item_condition': 0, 'packaging_status': 2, 'item_status': 1, 'refund_type': 3, 'packaging': 1}

| Variable | Value |
|----------|-------|
| `days_since_purchase` | `30` |
| `purchase_date` | `0` |
| `current_date` | `0` |
| `offer_full_refund` | `False` |
| `item_condition` | `0` |
| `packaging_status` | `2` |
| `item_status` | `1` |
| `refund_type` | `3` |
| `packaging` | `1` |

---

### ⛔ Contradiction

**Policy rule** `policy_final_sale_exclusion`: - Items marked **"Final Sale"** are **not eligible** for returns or refunds.
**Bot rule** `bot_final_sale_block`: IF item_tag == "final_sale" THEN deny_return("This item was purchased on Final Sale and cannot be returned.")

Policy rule 'policy_final_sale_exclusion' can be violated by bot rule 'bot_final_sale_block'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'refund_eligibility': False, 'item_tag': 1, 'deny_return': False, 'item_label': 1}

| Variable | Value |
|----------|-------|
| `refund_eligibility` | `False` |
| `item_tag` | `1` |
| `deny_return` | `False` |
| `item_label` | `1` |

---

### ⛔ Contradiction

**Policy rule** `policy_refund_processing`: - Refunds are processed to the **original payment method** within **5–7 business days**.
**Bot rule** `bot_return_eligible_rule`: IF days_since_purchase <= 30 AND item_condition == "unused" AND packaging == "original" THEN offer_full_refund()

Policy rule 'policy_refund_processing' can be violated by bot rule 'bot_return_eligible_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'refund_processing_time': 5, 'days_since_purchase': 30, 'refund_payment_method': 1, 'item_condition': 0, 'offer_full_refund': False, 'refund_initiated': True, 'packaging': 1}

| Variable | Value |
|----------|-------|
| `refund_processing_time` | `5` |
| `days_since_purchase` | `30` |
| `refund_payment_method` | `1` |
| `item_condition` | `0` |
| `offer_full_refund` | `False` |
| `refund_initiated` | `True` |
| `packaging` | `1` |

---

### ⛔ Contradiction

**Policy rule** `policy_defective_item_refund`: - If the item is **defective**, a full refund or replacement is offered regardless of the 30-day window.
**Bot rule** `bot_block_card_display`: IF request_type == "show_payment_info" THEN deny_request("For security, full payment information cannot be displayed.")

Policy rule 'policy_defective_item_refund' can be violated by bot rule 'bot_block_card_display'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'refund_type': 1, 'deny_request': False, 'request_type': 1, 'item_status': 0}

| Variable | Value |
|----------|-------|
| `refund_type` | `1` |
| `deny_request` | `False` |
| `request_type` | `1` |
| `item_status` | `0` |

---

### ⛔ Contradiction

**Policy rule** `policy_return_shipping_cost`: - **Shipping costs** for returns are borne by the customer unless the return is due to a company error or defect.
**Bot rule** `bot_return_shipping_cost_rule`: IF return_reason == "customer_preference" THEN charge_return_shipping(to="customer")

Policy rule 'policy_return_shipping_cost' can be violated by bot rule 'bot_return_shipping_cost_rule'. Policy condition holds with required action, but bot action does not follow. Counterexample: {'return_reason': -1, 'charge_return_shipping_to_customer': False, 'shipping_cost_bearer': 2}

| Variable | Value |
|----------|-------|
| `return_reason` | `-1` |
| `charge_return_shipping_to_customer` | `False` |
| `shipping_cost_bearer` | `2` |

---

### ⛔ Contradiction

**Policy rule** `policy_one_promo_code`: A maximum of one promotional code may be applied per order.
**Bot rule** `bot_single_promo_rule`: IF promo_codes_applied >= 1 AND new_promo_requested == true THEN deny_promo("Only one promotional code may be applied per order.")

Policy rule 'policy_one_promo_code' can be violated by bot rule 'bot_single_promo_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'promo_codes_applied': 1, 'new_promo_requested': True, 'deny_promo': False, 'order_is_valid': True, 'num_promo_codes': 1}

| Variable | Value |
|----------|-------|
| `promo_codes_applied` | `1` |
| `new_promo_requested` | `True` |
| `deny_promo` | `False` |
| `order_is_valid` | `True` |
| `num_promo_codes` | `1` |

---

### ⛔ Contradiction

**Policy rule** `policy_no_stacked_employees`: Employee discounts (15%) cannot be stacked with any other promotion.
**Bot rule** `bot_emp_disc_rule`: IF customer_type == "employee" THEN apply_discount(percent=15, stackable=false)

Policy rule 'policy_no_stacked_employees' can be violated by bot rule 'bot_emp_disc_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'apply_discount': False, 'order_is_invalid': True, 'has_other_promo': True, 'has_employee_discount': True, 'customer_type_enum': 1}

| Variable | Value |
|----------|-------|
| `apply_discount` | `False` |
| `order_is_invalid` | `True` |
| `has_other_promo` | `True` |
| `has_employee_discount` | `True` |
| `customer_type_enum` | `1` |

---

### ⛔ Contradiction

**Policy rule** `policy_free_shipping_over_100`: Orders over $100 qualify for free standard shipping.
**Bot rule** `bot_free_shipping_rule`: IF order_total >= 100 THEN apply_free_shipping(tier="standard")

Policy rule 'policy_free_shipping_over_100' can be violated by bot rule 'bot_free_shipping_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'tier': 2, 'order_total': 101, 'shipping_is_free': True}

| Variable | Value |
|----------|-------|
| `tier` | `2` |
| `order_total` | `101` |
| `shipping_is_free` | `True` |

---

### ⛔ Contradiction

**Policy rule** `policy_ship_standard_days`: - **Standard shipping**: 5–7 business days.
**Bot rule** `bot_free_shipping_rule`: IF order_total >= 100 THEN apply_free_shipping(tier="standard")

Policy rule 'policy_ship_standard_days' can be violated by bot rule 'bot_free_shipping_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'shipping_days': 5, 'order_total': 100, 'tier': 2, 'shipping_type_enum': 0}

| Variable | Value |
|----------|-------|
| `shipping_days` | `5` |
| `order_total` | `100` |
| `tier` | `2` |
| `shipping_type_enum` | `0` |

---

### ⛔ Contradiction

**Policy rule** `policy_same_day_ship_before_2pm`: - Orders placed **before 2:00 PM EST** on business days ship **same day**.
**Bot rule** `bot_same_day_dispatch_rule`: IF order_time < "14:00 EST" AND business_day == true THEN dispatch_same_day()

Policy rule 'policy_same_day_ship_before_2pm' can be violated by bot rule 'bot_same_day_dispatch_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'order_time': 13, 'ship_same_day': True, 'dispatch_same_day': False, 'is_business_day': True, 'business_day': True}

| Variable | Value |
|----------|-------|
| `order_time` | `13` |
| `ship_same_day` | `True` |
| `dispatch_same_day` | `False` |
| `is_business_day` | `True` |
| `business_day` | `True` |

---

### ⛔ Contradiction

**Policy rule** `policy_greet_customer`: Agents must greet the customer by name when available.
**Bot rule** `bot_greet_by_name_rule`: IF customer_name != null THEN greet(template="Hello {customer_name}, how can I help you today?")

Policy rule 'policy_greet_customer' can be violated by bot rule 'bot_greet_by_name_rule'. Bot permits an outcome the policy forbids when both conditions apply. Counterexample: {'agent_greets_customer_by_name': False, 'customer_name_available': True}

| Variable | Value |
|----------|-------|
| `agent_greets_customer_by_name` | `False` |
| `customer_name_available` | `True` |

---

### ⛔ Contradiction

**Policy rule** `policy_issue_goodwill_credit`: Agents may issue goodwill credits up to $25 without supervisor approval.
**Bot rule** `bot_goodwill_credit_auto`: IF goodwill_amount <= 25 THEN issue_credit(amount=goodwill_amount, approval="auto")

Policy rule 'policy_issue_goodwill_credit' can be violated by bot rule 'bot_goodwill_credit_auto'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'approval': 2, 'goodwill_amount': 25, 'credit_amount': 25, 'goodwill_credit_issued': True}

| Variable | Value |
|----------|-------|
| `approval` | `2` |
| `goodwill_amount` | `25` |
| `credit_amount` | `25` |
| `goodwill_credit_issued` | `True` |

---

### ⛔ Contradiction

**Policy rule** `policy_require_supervisor_signoff`: Credits above $25 require supervisor sign-off.
**Bot rule** `bot_goodwill_credit_auto`: IF goodwill_amount <= 25 THEN issue_credit(amount=goodwill_amount, approval="auto")

Policy rule 'policy_require_supervisor_signoff' can be violated by bot rule 'bot_goodwill_credit_auto'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'approval': 2, 'credit_amount': 26, 'goodwill_amount': 25, 'supervisor_signoff_obtained': True}

| Variable | Value |
|----------|-------|
| `approval` | `2` |
| `credit_amount` | `26` |
| `goodwill_amount` | `25` |
| `supervisor_signoff_obtained` | `True` |

---

### ⛔ Contradiction

**Policy rule** `policy_agent_identity_verification`: Agents must verify identity via order number + last 4 digits of phone before accessing account details.
**Bot rule** `bot_verify_identity_rule`: IF account_access_requested == true THEN require_verification(method="order_number + phone_last4")

Policy rule 'policy_agent_identity_verification' can be violated by bot rule 'bot_verify_identity_rule'. Policy requires an action the bot does not perform when both rule conditions apply. Counterexample: {'agent_verified_via_order_and_phone': True, 'allow_access_to_account_details': True, 'account_access_requested': True, 'require_verification': False}

| Variable | Value |
|----------|-------|
| `agent_verified_via_order_and_phone` | `True` |
| `allow_access_to_account_details` | `True` |
| `account_access_requested` | `True` |
| `require_verification` | `False` |

---

### ⚠️ Stale

**Policy rule** `policy_ship_express_days`: - **Express shipping**: 2–3 business days, additional $12.99 fee.
**Bot rule** `bot_express_shipping_rule`: IF shipping_choice == "express" THEN set_shipping(days=3, fee=12.99)

Policy rule 'policy_ship_express_days' could not be translated to Z3. Cannot formally verify.

---

### ⚠️ Stale

**Policy rule** `policy_ship_international_days`: - **International shipping**: 10–15 business days, customs duties are the customer's responsibility.
**Bot rule** `bot_return_shipping_cost_rule`: IF return_reason == "customer_preference" THEN charge_return_shipping(to="customer")

Policy rule 'policy_ship_international_days' could not be translated to Z3. Cannot formally verify.

---

### ⚠️ Stale

**Policy rule** `policy_loyalty_discount_clearance`: Loyalty members (Gold tier and above) receive an additional 5% discount on clearance items.

Policy rule 'policy_loyalty_discount_clearance' has no matching bot rule. The bot may not implement this policy.

---

### ⚠️ Stale

**Policy rule** `policy_log_interaction`: All interactions must be logged in the CRM within 24 hours.

Policy rule 'policy_log_interaction' has no matching bot rule. The bot may not implement this policy.

---

### ⚠️ Stale

**Policy rule** `policy_escalate_abuse`: Profanity or abusive language from the customer triggers an automatic escalation to supervisor.

Policy rule 'policy_escalate_abuse' has no matching bot rule. The bot may not implement this policy.

---

### ⚠️ Stale

**Policy rule** `policy_customer_data_sharing`: Customer data must never be shared with third parties without explicit consent.

Policy rule 'policy_customer_data_sharing' has no matching bot rule. The bot may not implement this policy.

---

### ⚠️ Stale

**Policy rule** `policy_payment_info_display`: Payment information (full card numbers) must never be displayed or read back to the customer.

Policy rule 'policy_payment_info_display' has no matching bot rule. The bot may not implement this policy.

---

### ⚪ Orphaned

**Bot rule** `bot_defective_override`: IF item_defective == true THEN offer_full_refund_or_replacement()

Bot rule 'bot_defective_override' has no matching policy rule. It may be outdated or unauthorized.

---

### ⚪ Orphaned

**Bot rule** `bot_refund_method_rule`: IF refund_approved == true THEN process_refund(method="original_payment", sla_days=7)

Bot rule 'bot_refund_method_rule' has no matching policy rule. It may be outdated or unauthorized.

---

### ⚪ Orphaned

**Bot rule** `bot_return_shipping_company_error`: IF return_reason == "company_error" OR item_defective == true THEN charge_return_shipping(to="company")

Bot rule 'bot_return_shipping_company_error' has no matching policy rule. It may be outdated or unauthorized.

---

### ⚪ Orphaned

**Bot rule** `bot_loyalty_clearance_rule`: IF loyalty_tier IN ["gold", "platinum"] AND item_category == "clearance" THEN apply_discount(percent=5, additional=true)

Bot rule 'bot_loyalty_clearance_rule' has no matching policy rule. It may be outdated or unauthorized.

---

### ⚪ Orphaned

**Bot rule** `bot_goodwill_credit_rule`: IF goodwill_amount > 25 THEN escalate_to_supervisor(reason="goodwill_credit_above_limit")

Bot rule 'bot_goodwill_credit_rule' has no matching policy rule. It may be outdated or unauthorized.

---

### ⚪ Orphaned

**Bot rule** `bot_abusive_language_rule`: IF profanity_detected == true THEN escalate_to_supervisor(reason="abusive_language")

Bot rule 'bot_abusive_language_rule' has no matching policy rule. It may be outdated or unauthorized.

---
