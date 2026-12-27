def compute_daily_close_metrics(
    opening_equity: float,
    physical_cash: float,
    bank_cash: float,
    wallet_total: float,
    receivables: float,
    payables: float,
    owner_contributions: float,
    owner_withdrawals: float,
    subsequent_pnl: float = 0.0,
) -> dict:
    total_assets = physical_cash + bank_cash + wallet_total + receivables
    closing_equity = round(total_assets - payables, 2)
    operating_result = round(
        closing_equity - opening_equity - owner_contributions + owner_withdrawals + subsequent_pnl,
        2,
    )
    return {"closing_equity": closing_equity, "operating_result": operating_result}


def compute_subsequent_pnl(transactions) -> dict:
    profit = 0.0
    loss = 0.0
    for tx in transactions:
        amt = float(tx.amount_ghs or 0.0)
        if amt >= 0:
            profit += amt
        else:
            loss += abs(amt)
    net = round(profit - loss, 2)
    return {
        "profit_ghs": round(profit, 2),
        "loss_ghs": round(loss, 2),
        "net_pnl_ghs": net,
    }
