"""Read-only checkout-page lookup used to verify an Add to Cart mutation."""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime

if __package__ and __package__.startswith("v2."):
    from ..session.marketplace_probe import _NoRedirect, _cookie_header
else:
    from session.marketplace_probe import _NoRedirect, _cookie_header

API_URL = "https://gql.tokopedia.com/graphql/marketplace_checkout_page"

CHECKOUT_QUERY = "query marketplace_checkout_page($param: CheckoutPageParam) {\n  marketplace_checkout_page(param: $param) {\n    status\n    data {\n      errors\n      error_code\n      group_address {\n        errors\n        user_address {\n          address_id\n          address_name\n          address\n          postal_code\n          phone\n          receiver_name\n          status\n          country\n          province_id\n          province_name\n          city_id\n          city_name\n          district_id\n          district_name\n          address_2\n          latitude\n          longitude\n          corner_id\n          is_corner\n          state\n          state_detail\n          __typename\n        }\n        group_shop {\n          add_ons {\n            status\n            add_on_data {\n              add_on_unique_id\n              add_on_id\n              add_on_qty\n              add_on_price\n              add_on_metadata {\n                add_on_note {\n                  is_custom_note\n                  to\n                  from\n                  notes\n                  __typename\n                }\n                __typename\n              }\n              __typename\n            }\n            add_on_button {\n              title\n              description\n              left_icon_url\n              right_icon_url\n              action\n              __typename\n            }\n            add_on_bottomsheet {\n              header_title\n              description\n              products {\n                product_name\n                product_image_url\n                __typename\n              }\n              ticker {\n                text\n                __typename\n              }\n              __typename\n            }\n            __typename\n          }\n          bo_code\n          bo_metadata {\n            bo_type\n            bo_eligibilities {\n              key\n              value\n              __typename\n            }\n            additional_attributes {\n              key\n              value\n              __typename\n            }\n            is_bo_coupon\n            __typename\n          }\n          cart_string\n          errors\n          errors_unblocking\n          group_information {\n            name\n            badge_url\n            app_link\n            description\n            description_badge_url\n            __typename\n          }\n          group_metadata\n          group_order_notes\n          group_shop_v2_saf {\n            disabled_features\n            cart_string_order\n            shop {\n              shop_alert_message\n              shop_id_int: shop_id\n              shop_id: shop_id_str_auto_\n              tts_seller_id\n              user_id\n              admin_ids\n              shop_name\n              shop_image\n              shop_url\n              shop_status\n              is_gold\n              is_gold_badge\n              is_official\n              is_free_returns\n              gold_merchant {\n                is_gold\n                is_gold_badge\n                gold_merchant_logo_url\n                __typename\n              }\n              shop_type_info {\n                shop_tier\n                shop_grade\n                badge\n                badge_svg\n                title\n                title_fmt\n                __typename\n              }\n              official_store {\n                is_official\n                os_logo_url\n                __typename\n              }\n              address_id\n              postal_code\n              latitude\n              longitude\n              district_id\n              district_name\n              origin\n              address_street\n              province_id\n              city_id\n              city_name\n              province_name\n              country_name\n              is_allow_manage\n              shop_domain\n              shop_ticker\n              shop_ticker_title\n              maximum_weight_wording\n              maximum_shipping_weight\n              shop_mitra_note\n              shop_mitra_type\n              shop_mitra_minimum_purchase_amount\n              enabler_data {\n                label_name\n                show_label\n                __typename\n              }\n              __typename\n            }\n            cart_details {\n              errors\n              products {\n                origin_warehouse_ids\n                errors\n                cart_id\n                product_id_int: product_id\n                product_id: product_id_str_auto_\n                product_alias\n                sku\n                campaign_id\n                product_name\n                product_price_fmt\n                product_price\n                product_original_price\n                product_price_original_fmt\n                is_slash_price\n                product_wholesale_price\n                product_wholesale_price_fmt\n                product_weight_fmt\n                product_weight\n                product_weight_actual\n                product_weight_volume\n                product_condition\n                product_url\n                product_returnable\n                product_is_free_returns\n                free_returns {\n                  is_freereturns\n                  free_returns_logo\n                  __typename\n                }\n                product_is_preorder\n                product_preorder {\n                  duration_text\n                  duration_day\n                  duration_unit_code\n                  duration_unit_text\n                  duration_value\n                  __typename\n                }\n                product_cashback\n                product_min_order\n                product_max_order\n                product_invenage_value\n                product_switch_invenage\n                currency_rate\n                product_price_currency\n                product_image_src_100_square\n                product_image_src_200_square\n                product_all_images\n                product_notes\n                product_quantity\n                product_menu_id\n                product_finsurance\n                product_fcancel_partial\n                product_shipment {\n                  shipment_id\n                  service_id\n                  __typename\n                }\n                product_cat_id\n                product_catalog_id\n                product_status\n                product_tracker_data {\n                  attribution\n                  tracker_list_name\n                  __typename\n                }\n                product_category\n                product_total_weight\n                product_total_weight_fmt\n                purchase_protection_plan_data {\n                  protection_available\n                  protection_type_id\n                  protection_price_per_product\n                  protection_price\n                  protection_title\n                  protection_subtitle\n                  protection_link_text\n                  protection_link_url\n                  protection_opt_in\n                  protection_checkbox_disabled\n                  tokopedia_protection_price\n                  unit\n                  protection_price_per_product_fmt\n                  protection_price_fmt\n                  source\n                  protection_config\n                  icon_url\n                  is_selected\n                  __typename\n                }\n                product_variants {\n                  parent_id\n                  default_child\n                  variant {\n                    product_variant_id\n                    variant_name\n                    __typename\n                  }\n                  is_enabled\n                  stock\n                  __typename\n                }\n                warehouse_id_int: warehouse_id\n                warehouse_id: warehouse_id_str_auto_\n                is_blacklisted\n                free_shipping {\n                  eligible\n                  badge_url\n                  __typename\n                }\n                free_shipping_extra {\n                  eligible\n                  badge_url\n                  __typename\n                }\n                free_shipping_general {\n                  bo_name\n                  bo_type\n                  badge_url\n                  __typename\n                }\n                booking_stock\n                product_ticker {\n                  show_ticker\n                  message\n                  __typename\n                }\n                is_product_volume_weight\n                variant_description_detail {\n                  variant_name\n                  variant_description\n                  __typename\n                }\n                product_information\n                product_alert_message\n                add_ons {\n                  status\n                  __typename\n                }\n                ethical_drug {\n                  need_prescription\n                  icon_url\n                  text\n                  __typename\n                }\n                last_level_category\n                category_identifier\n                tts_product_id\n                tts_sku_id\n                __typename\n              }\n              cart_detail_info {\n                cart_detail_type\n                bmgm {\n                  offer_id\n                  offer_type_id\n                  offer_name\n                  offer_icon\n                  offer_message\n                  offer_landing_page_link\n                  offer_json_data\n                  total_discount\n                  offer_status\n                  is_tier_achieved\n                  tier_product {\n                    tier_id\n                    tier_name\n                    benefit_quantity\n                    benefit_wording\n                    action_wording\n                    tier_message\n                    tier_discount_text\n                    tier_discount_amount\n                    price_before_benefit\n                    price_after_benefit\n                    list_product {\n                      product_id_int: product_id\n                      product_id: product_id_str_auto_\n                      warehouse_id_int: warehouse_id\n                      warehouse_id: warehouse_id_str_auto_\n                      quantity\n                      price_before_benefit\n                      price_after_benefit\n                      cart_id\n                      __typename\n                    }\n                    products_benefit {\n                      product_id_int: product_id\n                      product_id: product_id_str_auto_\n                      product_name\n                      quantity\n                      product_cache_image_url\n                      stock\n                      original_price\n                      final_price\n                      weight\n                      actual_weight\n                      __typename\n                    }\n                    __typename\n                  }\n                  __typename\n                }\n                __typename\n              }\n              __typename\n            }\n            __typename\n          }\n          group_type\n          is_auto_apply_bo_phase_3\n          is_fulfillment_service\n          shipment_information {\n            shop_location\n            estimation\n            free_shipping {\n              eligible\n              badge_url\n              __typename\n            }\n            free_shipping_extra {\n              eligible\n              badge_url\n              __typename\n            }\n            preorder {\n              is_preorder\n              duration\n              __typename\n            }\n            enable_bo_affordability\n            free_shipping_general {\n              bo_name\n              bo_type\n              badge_url\n              __typename\n            }\n            enable_shop_group_ticker_cart_aggregator\n            __typename\n          }\n          subtotal_add_ons {\n            wording\n            type\n            __typename\n          }\n          toko_cabang {\n            message\n            badge_url\n            __typename\n          }\n          ui_group_type\n          warehouse {\n            warehouse_id_int: warehouse_id\n            warehouse_id: warehouse_id_str_auto_\n            warehouse_name\n            city_name\n            __typename\n          }\n          __typename\n        }\n        sort_key\n        __typename\n      }\n      tickers {\n        id\n        message\n        page\n        title\n        __typename\n      }\n      disabled_features\n      pop_up_message\n      error_ticker\n      pop_up {\n        title\n        description\n        button {\n          text\n          __typename\n        }\n        __typename\n      }\n      image_upload {\n        show_image_upload\n        left_icon_url\n        right_icon_url\n        text\n        checkout_id\n        front_end_validation\n        lite_url\n        consultation_flow\n        rejected_wording\n        __typename\n      }\n      cart_data\n      additional_features\n      cart_type\n      order_notes_widget {\n        notes_empty_icon_url\n        notes_empty_wording\n        notes_filled_icon_url\n        notes_filled_wording\n        __typename\n      }\n      logistic {\n        unique_id\n        shipping_options {\n          tts_id\n          name\n          title\n          normal_price\n          sale_price\n          is_selected\n          is_use_promo\n          insurance {\n            must_insurance\n            is_selected\n            price\n            price_text\n            description_insurance_text\n            insurance_type\n            subtitle\n            __typename\n          }\n          cod {\n            flag\n            label\n            __typename\n          }\n          edt {\n            text\n            __typename\n          }\n          error {\n            id\n            message\n            __typename\n          }\n          children {\n            tts_id\n            name\n            title\n            normal_price\n            sale_price\n            is_selected\n            insurance {\n              must_insurance\n              is_selected\n              price\n              price_text\n              description_insurance_text\n              insurance_type\n              subtitle\n              __typename\n            }\n            cod {\n              flag\n              label\n              __typename\n            }\n            edt {\n              text\n              __typename\n            }\n            error {\n              id\n              message\n              __typename\n            }\n            __typename\n          }\n          __typename\n        }\n        promo {\n          description\n          logo_url_checkout_page\n          logo_url_bottomsheet\n          __typename\n        }\n        package_information {\n          origin_information_text\n          weight_information_text\n          preorder_text\n          __typename\n        }\n        origin {\n          city_id\n          city_name\n          __typename\n        }\n        error {\n          id\n          message\n          __typename\n        }\n        __typename\n      }\n      promo_display {\n        usage_summaries {\n          description\n          type\n          amount_str\n          amount_color\n          amount_color_dark\n          amount\n          details {\n            description\n            type\n            amount_str\n            amount_color\n            amount_color_dark\n            amount\n            details {\n              description\n              type\n              amount_str\n              amount_color\n              amount_color_dark\n              amount\n              __typename\n            }\n            __typename\n          }\n          __typename\n        }\n        entry_point_info {\n          state\n          icon_url\n          icon_dark_url\n          clickable\n          toaster_message\n          coachmark {\n            coachmark_key\n            coachmark_messages\n            __typename\n          }\n          flipping_messages\n          messages\n          __typename\n        }\n        free_shipping_availabilities {\n          shop_id_int: shop_id\n          shop_id: shop_id_str_auto_\n          message\n          icon\n          icon_dark\n          min_transaction\n          __typename\n        }\n        __typename\n      }\n      promotion_info {\n        metadata\n        cart_info\n        attempted_promotion {\n          voucher_code\n          error_code\n          error_message\n          __typename\n        }\n        unqualified_promotion_infos {\n          reason\n          activity_id\n          voucher_type_id\n          voucher_id\n          amount_to_threshold\n          quantity_to_threshold\n          voucher_code\n          error_code\n          error_message\n          promotion_template\n          promotion_scope {\n            scope\n            unique_id\n            __typename\n          }\n          tier_id\n          metadata\n          next_discount_tier {\n            threshold_type\n            threshold\n            discount_type\n            discount\n            __typename\n          }\n          __typename\n        }\n        voucher_infos {\n          voucher_type_id\n          voucher_id\n          voucher_code\n          voucher_title\n          calculated_benefit_value\n          benefit_type\n          promotion_template\n          metadata\n          __typename\n        }\n        __typename\n      }\n      payment_widget {\n        error_message\n        type\n        payment_list_url\n        gateway_list {\n          code\n          sprite\n          name\n          sub_name\n          description\n          has_payment_plan\n          is_disabled\n          payment_instrument_summary\n          validate_promo_param\n          preselect\n          installment_options_subtitle\n          installment_options {\n            term\n            is_disabled\n            pre_select\n            title\n            gateway_code\n            validate_promo_param\n            payment_plan_summary\n            fee_details {\n              code\n              title\n              amount\n              slashed_amount\n              show_slashed\n              show_tooltip\n              tooltip_message\n              __typename\n            }\n            description {\n              text\n              color\n              __typename\n            }\n            __typename\n          }\n          toaster_info {\n            text\n            color\n            __typename\n          }\n          fee_details {\n            code\n            title\n            amount\n            slashed_amount\n            show_slashed\n            show_tooltip\n            tooltip_message\n            __typename\n          }\n          cta {\n            text\n            url\n            __typename\n          }\n          tracker_data {\n            is_partial_payment\n            gateway_amount\n            subgateway_payment\n            subgateway_amount\n            is_gopaycoins_toggle_on\n            __typename\n          }\n          sub_gateway {\n            register_url\n            id\n            type\n            code\n            sprite\n            name\n            sub_name\n            description\n            has_payment_plan\n            is_disabled\n            payment_instrument_summary\n            validate_promo_param\n            preselect\n            installment_options_subtitle\n            installment_options {\n              term\n              is_disabled\n              pre_select\n              title\n              gateway_code\n              validate_promo_param\n              payment_plan_summary\n              fee_details {\n                code\n                title\n                amount\n                slashed_amount\n                show_slashed\n                show_tooltip\n                tooltip_message\n                __typename\n              }\n              description {\n                text\n                color\n                __typename\n              }\n              __typename\n            }\n            toaster_info {\n              text\n              color\n              __typename\n            }\n            fee_details {\n              code\n              title\n              amount\n              slashed_amount\n              show_slashed\n              show_tooltip\n              tooltip_message\n              __typename\n            }\n            cta {\n              text\n              url\n              __typename\n            }\n            tracker_data {\n              is_partial_payment\n              gateway_amount\n              subgateway_payment\n              subgateway_amount\n              is_gopaycoins_toggle_on\n              __typename\n            }\n            __typename\n          }\n          __typename\n        }\n        __typename\n      }\n      bonus {\n        show\n        is_disabled\n        amount\n        text\n        icon\n        description\n        __typename\n      }\n      price_summary {\n        summary_wording\n        grand_total {\n          text\n          price\n          __typename\n        }\n        price_component {\n          text\n          final_price\n          slashed_price\n          color\n          show_information_tag\n          information_tag {\n            title\n            text\n            __typename\n          }\n          __typename\n        }\n        __typename\n      }\n      terms_and_conditions\n      promo {\n        attempted_voucher_code\n        total_discount_amount\n        total_shipping_discount\n        selected_voucher_meta {\n          voucher_id\n          voucher_type_id\n          voucher_code\n          voucher_metadata\n          __typename\n        }\n        __typename\n      }\n      __typename\n    }\n    error_message\n    request_id\n    __typename\n  }\n}"


class CheckoutPageError(Exception):
    pass


def _first_payload(payload):
    if isinstance(payload, list):
        return payload[0] if payload else {}
    return payload if isinstance(payload, dict) else {}


def _as_text(value):
    return str(value) if value not in (None, "") else ""



def _extract_checkout_cost_source(data, product):
    """Return an allowlisted, privacy-safe subset of checkout cost observations."""
    data = data if isinstance(data, dict) else {}
    product = product if isinstance(product, dict) else {}
    shipping = []
    for logistic in data.get("logistic") or []:
        if not isinstance(logistic, dict):
            continue
        options = [item for item in (logistic.get("shipping_options") or [])
                   if isinstance(item, dict)]
        for option in options:
            children = [child for child in (option.get("children") or [])
                        if isinstance(child, dict)]
            selected_children = [child for child in children if child.get("is_selected") is True]
            selected = selected_children or ([option] if option.get("is_selected") is True else [])
            for choice in selected:
                insurance = choice.get("insurance") if isinstance(choice.get("insurance"), dict) else {}
                shipping.append({
                    "name": choice.get("name") or choice.get("title") or "",
                    "normal_price": choice.get("normal_price"),
                    "sale_price": choice.get("sale_price"),
                    "is_use_promo": choice.get("is_use_promo"),
                    "insurance": {
                        "is_selected": insurance.get("is_selected"),
                        "must_insurance": insurance.get("must_insurance"),
                        "price": insurance.get("price"),
                    },
                })

    summary = data.get("price_summary") if isinstance(data.get("price_summary"), dict) else {}
    grand_total = summary.get("grand_total") if isinstance(summary.get("grand_total"), dict) else {}
    components = []
    for component in summary.get("price_component") or []:
        if not isinstance(component, dict):
            continue
        components.append({
            "label": component.get("text") or "",
            "final_price": component.get("final_price"),
            "slashed_price": component.get("slashed_price"),
        })

    promo = data.get("promo") if isinstance(data.get("promo"), dict) else {}
    payment_methods = _extract_payment_methods(data)
    selected_method = next((method for method in payment_methods if method.get("preselect")), None)
    gateway_fee = None
    selected_gateway = None
    if selected_method:
        selected_gateway = selected_method.get("code") or ""
        fee_values = [
            fee.get("amount") for fee in selected_method.get("fee_details") or []
            if isinstance(fee.get("amount"), (int, float)) and not isinstance(fee.get("amount"), bool)
        ]
        # An explicitly empty fee list means the selected gateway reports no
        # fee. Missing or malformed fee data must remain unknown.
        raw_fees = selected_method.get("fee_details")
        if isinstance(raw_fees, list) and not raw_fees:
            gateway_fee = 0
        elif isinstance(raw_fees, list) and len(fee_values) == len(raw_fees):
            gateway_fee = sum(fee_values)
    protection = product.get("purchase_protection_plan_data")
    if not isinstance(protection, dict):
        protection = {}
    return {
        "currency": "IDR",
        "unit_price": product.get("product_price"),
        "original_unit_price": product.get("product_original_price"),
        "quantity": product.get("product_quantity"),
        "shipping_options_selected": shipping,
        "purchase_protection": {
            "is_selected": protection.get("is_selected"),
            "protection_price": protection.get("protection_price"),
        },
        "promo_observations": {
            "total_discount_amount": promo.get("total_discount_amount"),
            "total_shipping_discount": promo.get("total_shipping_discount"),
        },
        "selected_payment_gateway": {
            "code": selected_gateway,
            "fee": gateway_fee,
            "fee_details": [
                {"title": str(fee.get("title") or ""), "amount": fee.get("amount")}
                for fee in (selected_method.get("fee_details") or [])
                if isinstance(fee, dict)
            ],
        } if selected_gateway else None,
        "price_components": components,
        "observed_grand_total": grand_total.get("price"),
        "observed_grand_total_text": grand_total.get("text") or "",
        "source": "marketplace_checkout_page",
    }


def _promo_diagnostics(data):
    """Allowlisted diagnostic metadata only; never expose codes or user data."""
    promo = data.get("promo") if isinstance(data.get("promo"), dict) else {}
    selected = promo.get("selected_voucher_meta")
    code = promo.get("attempted_promotion_payment_code")
    flag = promo.get("is_user_selected_voucher")
    return {
        "user_selected_voucher": flag if isinstance(flag, bool) else None,
        "promotion_payment_code_present": bool(code),
        "selected_voucher_count": len(selected) if isinstance(selected, list) else None,
        "total_discount_amount": promo.get("total_discount_amount") if type(promo.get("total_discount_amount")) in (int, float) else None,
        "total_shipping_discount": promo.get("total_shipping_discount") if type(promo.get("total_shipping_discount")) in (int, float) else None,
    }


def _extract_checkout_address(address_group):
    """Keep only fields needed to re-query the same selected checkout address."""
    user = address_group.get("user_address") if isinstance(address_group, dict) else {}
    if not isinstance(user, dict):
        return None
    fields = ("address_id", "district_id", "postal_code", "latitude", "longitude")
    if any(user.get(key) in (None, "") for key in fields):
        return None
    return {
        "address_id": str(user["address_id"]),
        "address_name": str(user.get("address_name") or ""),
        "district_id": int(user["district_id"]),
        "postal_code": str(user["postal_code"]),
        "latitude": str(user["latitude"]),
        "longitude": str(user["longitude"]),
    }


def _extract_payment_methods(data):
    """Return safe gateway metadata; never persist pipoData or payment tokens."""
    widget = data.get("payment_widget") if isinstance(data, dict) else {}
    if not isinstance(widget, dict):
        return []
    methods = []
    for gateway in widget.get("gateway_list") or []:
        if not isinstance(gateway, dict):
            continue
        raw_fees = gateway.get("fee_details")
        fees = []
        for fee in raw_fees if isinstance(raw_fees, list) else []:
            if not isinstance(fee, dict):
                continue
            fees.append({
                "code": str(fee.get("code") or ""),
                "title": str(fee.get("title") or ""),
                "amount": fee.get("amount"),
                "slashed_amount": fee.get("slashed_amount"),
                "show_slashed": fee.get("show_slashed") is True,
            })
        plans = []
        for plan in gateway.get("installment_options") or []:
            if not isinstance(plan, dict):
                continue
            plans.append({
                "term": plan.get("term"),
                "title": str(plan.get("title") or ""),
                "is_disabled": plan.get("is_disabled") is True,
                "fee_details": [
                    {
                        "title": str(fee.get("title") or ""),
                        "amount": fee.get("amount"),
                        "slashed_amount": fee.get("slashed_amount"),
                    }
                    for fee in (plan.get("fee_details") or [])
                    if isinstance(fee, dict)
                ],
            })
        methods.append({
            "code": str(gateway.get("code") or ""),
            "name": str(gateway.get("name") or ""),
            "sub_name": str(gateway.get("sub_name") or ""),
            "is_disabled": gateway.get("is_disabled") is True,
            "preselect": gateway.get("preselect") is True,
            "has_payment_plan": gateway.get("has_payment_plan") is True,
            "validate_promo_param": str(gateway.get("validate_promo_param") or ""),
            "fee_details": fees if isinstance(raw_fees, list) and len(fees) == len(raw_fees) else None,
            "installment_options": plans,
        })
    return methods



def _extract_checkout_request_context(data, product):
    """Capture the safe fields needed to replay payment-widget selection."""
    product = product if isinstance(product, dict) else {}
    protection = product.get("purchase_protection_plan_data")
    protection = protection if isinstance(protection, dict) else {}
    cart_id = str(product.get("cart_id") or "")
    if not cart_id:
        return {"orders": [], "promo": {}, "bonus": {"is_bonus": False}}
    order_product = {
        "cart_id": cart_id,
        "is_ppp": protection.get("is_selected") is True,
    }
    orders = []
    for logistic in data.get("logistic") or []:
        if not isinstance(logistic, dict) or not logistic.get("unique_id"):
            continue
        chosen = None
        for option in logistic.get("shipping_options") or []:
            if not isinstance(option, dict):
                continue
            children = [child for child in (option.get("children") or []) if isinstance(child, dict)]
            selected_children = [child for child in children if child.get("is_selected") is True]
            if selected_children:
                chosen = selected_children[0]
                break
            if option.get("is_selected") is True:
                chosen = option
                break
        if chosen is None or not chosen.get("tts_id"):
            continue
        insurance = chosen.get("insurance") if isinstance(chosen.get("insurance"), dict) else {}
        orders.append({
            "unique_id": str(logistic["unique_id"]),
            "products": [order_product],
            "shipping": {
                "tts_id": str(chosen["tts_id"]),
                "is_insurance": insurance.get("is_selected") is True,
            },
        })
    promo = data.get("promo") if isinstance(data.get("promo"), dict) else {}
    voucher_fields = ("__typename", "voucher_id", "voucher_type_id", "voucher_code", "voucher_metadata")
    vouchers = []
    for voucher in promo.get("selected_voucher_meta") or []:
        if isinstance(voucher, dict):
            vouchers.append({key: voucher.get(key) for key in voucher_fields if key in voucher})
    return {
        "orders": orders,
        "promo": {
            "is_user_selected_voucher": promo.get("is_user_selected_voucher"),
            "attempted_promotion_payment_code": promo.get("attempted_promotion_payment_code") or "",
            "selected_voucher_meta": vouchers,
        },
        "bonus": {"is_bonus": False},
    }

def extract_cart_info(payload, expected_product_id):
    """Extract one matching cart row from a checkout-page GraphQL response."""
    first = _first_payload(payload)
    if first.get("errors"):
        # Surface only safe GraphQL diagnostics; never echo request headers,
        # cookies, address variables, or the raw response body.
        errors = first.get("errors") or []
        summaries = []
        for item in errors[:3]:
            if not isinstance(item, dict):
                continue
            message = str(item.get("message") or "GraphQL error").replace("\\n", " ").strip()
            extensions = item.get("extensions") if isinstance(item.get("extensions"), dict) else {}
            code = extensions.get("code") or extensions.get("error_code")
            summary = message[:140]
            if code not in (None, ""):
                summary += " [code={}]".format(str(code)[:40])
            summaries.append(summary)
        detail = "; ".join(summaries) if summaries else "GraphQL error tanpa detail aman."
        raise CheckoutPageError("GraphQL checkout page: " + detail)
    root = ((first.get("data") or {}).get("marketplace_checkout_page") or {})
    data = root.get("data") or {}
    if root.get("status") != "OK":
        raise CheckoutPageError("Status checkout page bukan OK.")
    if data.get("error_code") not in (None, 0, "0") or data.get("errors"):
        raise CheckoutPageError("Checkout page melaporkan error pada data cart.")

    expected = _as_text(expected_product_id)
    for address_group in data.get("group_address") or []:
        if not isinstance(address_group, dict):
            continue
        for shop_group in address_group.get("group_shop") or []:
            if not isinstance(shop_group, dict):
                continue
            for safe_group in shop_group.get("group_shop_v2_saf") or []:
                if not isinstance(safe_group, dict):
                    continue
                shop = safe_group.get("shop") or {}
                warehouse = safe_group.get("warehouse") or {}
                for detail in safe_group.get("cart_details") or []:
                    if not isinstance(detail, dict):
                        continue
                    for item in detail.get("products") or []:
                        if not isinstance(item, dict):
                            continue
                        product_id = _as_text(item.get("product_id") or item.get("product_id_int"))
                        if product_id != expected:
                            continue
                        variant = item.get("variant_description_detail") or {}
                        warehouse_id = _as_text(
                            item.get("warehouse_id") or item.get("warehouse_id_int")
                            or warehouse.get("warehouse_id") or warehouse.get("warehouse_id_int")
                        )
                        record = {
                            "cart_id": _as_text(item.get("cart_id")),
                            "product_id": product_id,
                            "product_name": item.get("product_name") or "",
                            "quantity": item.get("product_quantity"),
                            "shop_id": _as_text(shop.get("shop_id") or shop.get("shop_id_int")),
                            "warehouse_id": warehouse_id,
                            "variant_description": variant.get("variant_description") or "",
                            "variant_name": variant.get("variant_name") or [],
                            "source": "marketplace_checkout_page",
                            "checkout_address": _extract_checkout_address(address_group),
                            "payment_methods": _extract_payment_methods(data),
                            "selected_payment_gateway": next((str(method.get("code") or "") for method in _extract_payment_methods(data) if method.get("preselect")), ""),
                            "checkout_request_context": _extract_checkout_request_context(data, item),
                            "checkout_cost_source": _extract_checkout_cost_source(data, item),
                            "checkout_promo_diagnostics": _promo_diagnostics(data),
                        }
                        required_fields = ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
                        if all(record.get(key) not in (None, "") for key in required_fields):
                            return record
    raise CheckoutPageError(
        "Produk {} tidak ditemukan dengan identitas cart lengkap pada checkout page.".format(expected)
    )


def fetch_cart_info(cookie_file, address, expected_product_id, timeout=20,
                    selected_payment_method=None, checkout_request_context=None):
    """Fetch checkout page and return only the cart row matching expected_product_id."""
    try:
        cookie, _ = _cookie_header(cookie_file)
    except (OSError, UnicodeError, ValueError):
        raise CheckoutPageError("Cookie file tidak dapat dibaca atau tidak valid.") from None

    required = ("address_id", "district_id", "postal_code", "latitude", "longitude")
    missing = [key for key in required if address.get(key) in (None, "")]
    if missing:
        raise CheckoutPageError("AddressProfile tidak lengkap: " + ", ".join(missing))

    param = {
            "chosen_address": {
                "mode": 1,
                "address_id": str(address["address_id"]),
                "district_id": int(address["district_id"]),
                "postal_code": str(address["postal_code"]),
                "geolocation": "{},{}".format(address["latitude"], address["longitude"]),
                "tokonow": {
                    "shop_id": "", "warehouse_id": "", "warehouses": [],
                    "service_type": ""
                }
            },
            "last_action": ""
        }
    if selected_payment_method is not None:
        if not isinstance(selected_payment_method, dict):
            raise CheckoutPageError("Metadata metode pembayaran tidak valid.")
        gateway_code = str(selected_payment_method.get("code") or "").strip()
        validate_param = str(selected_payment_method.get("validate_promo_param") or "").strip()
        context = checkout_request_context if isinstance(checkout_request_context, dict) else {}
        orders = context.get("orders")
        if not gateway_code or not validate_param or not isinstance(orders, list) or not orders:
            raise CheckoutPageError("Checkout belum memiliki metadata gateway atau pengiriman yang cukup.")
        param.update({
            "orders": orders,
            "last_action": "payment_widget",
            "bonus": context.get("bonus") or {"is_bonus": False},
            "payment": {
                "current_payment_gateway": gateway_code,
                "validate_promo_param": validate_param,
                "current_tenure_type": "",
                "registered_redirect_url": "",
                "selected_sub_gateway": [],
            },
            "promo": context.get("promo") or {
                "is_user_selected_voucher": False,
                "attempted_promotion_payment_code": "",
                "selected_voucher_meta": [],
            },
        })
    variables = {"param": param}
    body = json.dumps([{
        "operationName": "marketplace_checkout_page",
        "variables": variables,
        "query": CHECKOUT_QUERY
    }]).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Origin": "https://www.tokopedia.com",
        "Referer": "https://www.tokopedia.com/cart/checkout",
        "User-Agent": "Mozilla/5.0",
        "X-Source": "tokopedia-lite",
        "X-Device": "default_v3",
        "X-Tkpd-Lite-Service": "backfunnel",
        "X-Price-Center": "true",
        "X-Version": "9bbfdde",
        "X-Date": datetime.now().astimezone().strftime("%a, %d %b %Y %H:%M:%S %z"),
    }
    request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    # Tokopedia checkout browser requests include a browser-device identifier.
    # Prefer an explicit local environment value; otherwise reuse the cookie
    # value if present. Never hardcode or print this identifier.
    device_id = os.environ.get("TOKOPEDIA_BD_DEVICE_ID", "").strip()
    if not device_id:
        for pair in cookie.split(";"):
            name, sep, value = pair.strip().partition("=")
            if sep and name.lower() in ("bd_device_id", "bd-device-id"):
                device_id = value.strip()
                break
    if device_id:
        request.add_header("bd-device-id", device_id)
    request.add_header("Cookie", cookie)
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(4 * 1024 * 1024)
            status_code = response.status
    except urllib.error.HTTPError as exc:
        raise CheckoutPageError("Checkout page ditolak marketplace (HTTP {}).".format(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise CheckoutPageError("Gagal membaca checkout page: koneksi gagal atau timeout.") from None
    if status_code != 200:
        raise CheckoutPageError("Checkout page mengembalikan HTTP {}.".format(status_code))
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise CheckoutPageError("Response checkout page bukan JSON yang valid.") from None

    return extract_cart_info(payload, expected_product_id)
