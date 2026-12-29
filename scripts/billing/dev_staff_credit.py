"""Read one already issued dev Staff award. Never issue or fall back to a manual grant."""
from approved_credit import Award, Pending, need
from customer_credit import _one, read_credit
from dev_credit import ACCOUNT
from metronome_award import Terms


def staff_credit(read, journal, pin, order, now):
    """Match the original Staff request to its distinct Metronome grant and schedule IDs."""
    try:
        s = pin.scope
        need(s.account == order.account_id == ACCOUNT and pin.reason == "staff")
        need(type(pin.cents) is int and pin.cents == 1000 and order.build)
        award, grant = journal.read(order.purchase)
        need(type(award) is Award and award == Award(order.purchase, ACCOUNT, s.customer,
             s.contract, pin.cents, "staff", expires=pin.end))
        need(grant == s.grant_id == order.grant_id and (s.customer, s.contract) ==
             (order.customer, order.contract))
        terms = Terms(s.credit_product, s.usage_product, s.aud_unit, s.rate_card, pin.start, pin.end)
        expected = (grant, pin.item_id)
        detail = read("/v2/contracts/get", dict(customer_id=s.customer,
                      contract_id=s.contract, include_balance=True))
        need(terms.receipt(award, now, detail) == expected)
        posted = detail["data"]["credits"][0]

        def projection(path, payload):
            # Only project the already verified single contract credit into the
            # existing customer reader. Preserve its extra-balance and rate checks.
            page = read(path, payload)
            if path == "/v2/contracts/list":
                row = _one(page, cursor=False)
                listed = row.get("credits")
                if listed is not None:
                    need(type(listed) is list and len(listed) == 1 and listed[0]["id"] == grant)
                return dict(page, data=[dict(row, credits=[])])
            if path == "/v1/contracts/customerBalances/list":
                row = _one(page)
                need(row["contract"]["id"] == s.contract and row.get("contract_id", s.contract) == s.contract)
                need(row["name"] == award.purchase and row["balance"] == posted["balance"])
                need(row["applicable_product_ids"] == [s.usage_product])
                return dict(page, data=[{k: v for k, v in row.items() if k not in ("contract", "contract_id")}])
            return page

        result = read_credit(projection, s, now)
        need(result.item_id == pin.item_id and result.original_e8 == pin.cents * 1000000)
        need((result.start, result.end) == (pin.start, pin.end))
        return result, award.purchase
    except Exception:
        pass
    raise Pending("dev Staff credit unavailable")
