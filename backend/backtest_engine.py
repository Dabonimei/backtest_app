"""
回测引擎核心模块

支持的买卖规则类型:
- RSI: 值小于/大于阈值触发
- KDJ: K线上穿/下穿D线 (金叉/死叉)，或值小于/大于阈值
- MACD: DIF上穿/下穿DEA (金叉/死叉)

规则格式:
{
    "indicator": "RSI",
    "params": {"period": 6},
    "buy_rules": [
        {"condition": "below", "value": 20},
        {"condition": "below", "value": 10}
    ],
    "sell_rules": [
        {"condition": "above", "value": 80},
        {"condition": "above", "value": 90}
    ],
    "buy_ratio": 0.3,     # 每次买入使用现金比例
    "sell_ratio": 0.5     # 每次卖出持仓比例
}
"""
import numpy as np
import pandas as pd
from typing import Optional
from indicators import compute_indicators


def run_backtest(df, rules_config: dict, initial_capital: float = 100000, base_shares: int = 0) -> dict:
    """
    执行单标回测
    
    Args:
        df: K线 DataFrame（需包含 date, open, close, high, low, volume 列）
        rules_config: 买卖规则配置
        initial_capital: 初始资金
    
    Returns:
        {
            "code": 股票代码,
            "equity_curve": [{date, value}, ...],      # 权益曲线
            "trades": [{date, type, price, shares, amount, reason}, ...],  # 交易明细
            "performance": {                            # 绩效统计
                "total_return": float,
                "annual_return": float,
                "max_drawdown": float,
                "sharpe_ratio": float,
                "win_rate": float,
                "total_trades": int,
                "win_trades": int,
                "final_capital": float
            },
            "kline_with_signals": [{date, open, close, high, low, signal}, ...]  # 带信号的K线
        }
    """
    # 1. 计算指标
    indicator_configs = []
    for rule in rules_config.get("rules", []):
        cfg = {"type": rule["indicator"], "params": rule.get("params", {})}
        if cfg not in indicator_configs:
            indicator_configs.append(cfg)
    
    df = compute_indicators(df, indicator_configs)

    # 记录指标列名（用于输出到K线数据）
    indicator_cols = [c for c in df.columns if c not in ("date", "open", "close", "high", "low", "volume", "amount", "pct_change", "turnover")]

    # 2. 准备信号检测
    rules = rules_config.get("rules", [])
    
    # 3. 逐K线回测
    cash = initial_capital
    shares = (base_shares // 100) * 100  # 底仓对齐到整手

    # 已投入资金追踪
    total_buy_amount = 0  # 累计买入金额
    total_realized_pnl = 0  # 累计已实现盈亏

    # 计算初始总价值（底仓按首日收盘价估值）
    first_close = float(df.iloc[0]["close"])
    base_position_value = shares * first_close
    initial_total_value = initial_capital + base_position_value

    equity_curve = []
    trades = []
    kline_signals = []

    n = len(df)
    buy_mode = rules_config.get("buy_mode", "layers")
    buy_value = rules_config.get("buy_value", 10)
    sell_mode = rules_config.get("sell_mode", "layers")
    sell_value = rules_config.get("sell_value", 10)
    buy_layer_amount = initial_capital / buy_value if buy_mode == "layers" and buy_value > 0 else 0

    # ---- 展平买卖规则列表，并记录"第一条"用于状态重置 ----
    buy_rule_list = []   # [(indicator, params, rule_dict)]
    sell_rule_list = []  # [(indicator, params, rule_dict)]
    for rule in rules:
        ind = rule["indicator"].upper()
        params = rule.get("params", {})
        for br in rule.get("buy_rules", []):
            buy_rule_list.append((ind, params, br))
        for sr in rule.get("sell_rules", []):
            sell_rule_list.append((ind, params, sr))

    first_buy_key = buy_rule_list[0] if buy_rule_list else None
    first_sell_key = sell_rule_list[0] if sell_rule_list else None

    # 逐级触发状态：记录哪些规则已经在本轮触发过
    buy_triggered = set()   # {rule_idx, ...}
    sell_triggered = set()  # {rule_idx, ...}

    for i in range(n):
        date = df.iloc[i]["date"]
        row = df.iloc[i]

        signal = 0

        # 跳过没有足够指标数据的前几行
        if i < 30:
            if isinstance(date, str):
                date_str = date
            else:
                date_str = date.strftime("%Y-%m-%d")
            position_value = shares * float(row["close"])
            total_value = cash + position_value
            equity_curve.append({"date": date_str, "value": round(total_value, 2)})
            kline_item = {
                "date": date_str,
                "open": float(row["open"]),
                "close": float(row["close"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "volume": float(row["volume"]) if "volume" in row else 0,
                "signal": signal
            }
            for col in indicator_cols:
                val = row.get(col)
                if val is not None and not (isinstance(val, float) and pd.isna(val)):
                    kline_item[col] = round(float(val), 4) if isinstance(val, (int, float)) else str(val)
            kline_signals.append(kline_item)
            continue

        # --- 状态重置：第一条规则不再满足 → 清空触发记录 ---
        if first_buy_key:
            still_triggered, _ = _check_condition(row, first_buy_key[0], first_buy_key[1], first_buy_key[2])
            if not still_triggered:
                buy_triggered.clear()

        if first_sell_key:
            still_triggered, _ = _check_condition(row, first_sell_key[0], first_sell_key[1], first_sell_key[2])
            if not still_triggered:
                sell_triggered.clear()

        # --- 检查卖出信号（只触发尚未在本轮触发的规则） ---
        sell_signals = []
        if shares > 0:
            for idx, (ind, params, sr) in enumerate(sell_rule_list):
                triggered, reason = _check_condition(row, ind, params, sr)
                if triggered and idx not in sell_triggered:
                    sell_triggered.add(idx)
                    sell_signals.append(reason)

        # 执行卖出
        if sell_signals and shares >= 100:
            for idx, reason in enumerate(sell_signals):
                if shares < 100:
                    break

                if sell_mode == "fixed_shares":
                    want = max(100, int(sell_value) // 100 * 100)
                    sell_shares = min(want, (shares // 100) * 100)
                elif sell_mode == "layers":
                    sell_shares = int(shares / sell_value / 100) * 100
                    if sell_shares == 0:
                        sell_shares = 100
                else:
                    sell_shares = int(shares * sell_value / 100) * 100
                    if sell_shares == 0:
                        sell_shares = 100

                sell_shares = min(sell_shares, (shares // 100) * 100)
                if sell_shares == 0:
                    continue

                trade_price = float(row["open"]) if i + 1 < n else float(row["close"])
                trade_amount = sell_shares * trade_price
                cash += trade_amount
                shares -= sell_shares
                signal = -1

                if isinstance(date, str):
                    date_str = date
                else:
                    date_str = date.strftime("%Y-%m-%d")

                trade_type = "卖出"
                trades.append({
                    "date": date_str,
                    "type": trade_type,
                    "price": round(trade_price, 2),
                    "shares": sell_shares,
                    "amount": round(trade_amount, 2),
                    "reason": reason
                })

        # --- 检查买入信号（只触发尚未在本轮触发的规则） ---
        buy_signals = []
        if cash > 0:
            for idx, (ind, params, br) in enumerate(buy_rule_list):
                triggered, reason = _check_condition(row, ind, params, br)
                if triggered and idx not in buy_triggered:
                    buy_triggered.add(idx)
                    buy_signals.append(reason)

        # 执行买入
        if buy_signals and cash > 0:
            for idx, reason in enumerate(buy_signals):
                if cash <= 0:
                    break
                trade_price = float(row["open"]) if i + 1 < n else float(row["close"])
                lot_price = trade_price * 100

                if buy_mode == "fixed_shares":
                    want_shares = int(buy_value)
                    want_shares = max(100, want_shares // 100 * 100)
                    use_cash = want_shares * trade_price
                elif buy_mode == "layers":
                    use_cash = min(buy_layer_amount, cash)
                else:
                    use_cash = cash * buy_value

                if use_cash < lot_price:
                    if cash >= lot_price:
                        use_cash = lot_price
                    else:
                        continue

                use_cash = min(use_cash, cash)

                buy_shares = int(use_cash / trade_price / 100) * 100
                if buy_shares == 0:
                    continue

                trade_amount = buy_shares * trade_price
                if trade_amount > cash:
                    buy_shares = int(cash / trade_price / 100) * 100
                    if buy_shares == 0:
                        continue
                    trade_amount = buy_shares * trade_price

                cash -= trade_amount
                shares += buy_shares
                total_buy_amount += trade_amount
                signal = 1

                if isinstance(date, str):
                    date_str = date
                else:
                    date_str = date.strftime("%Y-%m-%d")

                trade_type = "买入" if idx == 0 else "加仓"
                trades.append({
                    "date": date_str,
                    "type": trade_type,
                    "price": round(trade_price, 2),
                    "shares": buy_shares,
                    "amount": round(trade_amount, 2),
                    "reason": reason
                })
        
        # --- 记录当日权益 ---
        if isinstance(date, str):
            date_str = date
        else:
            date_str = date.strftime("%Y-%m-%d")
        position_value = shares * float(row["close"])
        total_value = cash + position_value
        equity_curve.append({"date": date_str, "value": round(total_value, 2)})
        
        kline_item = {
            "date": date_str,
            "open": float(row["open"]),
            "close": float(row["close"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "volume": float(row["volume"]) if "volume" in row else 0,
            "signal": signal
        }
        for col in indicator_cols:
            val = row.get(col)
            if val is not None and not (isinstance(val, float) and pd.isna(val)):
                kline_item[col] = round(float(val), 4) if isinstance(val, (int, float)) else str(val)
        kline_signals.append(kline_item)

    # 回测到期：清仓剩余持仓
    if shares > 0:
        last_row = df.iloc[-1]
        last_date = last_row["date"]
        last_price = float(last_row["close"])
        if hasattr(last_date, "strftime"):
            last_date = last_date.strftime("%Y-%m-%d")
        trade_amount = shares * last_price
        cash += trade_amount
        trades.append({
            "date": last_date,
            "type": "到期清仓",
            "price": round(last_price, 2),
            "shares": shares,
            "amount": round(trade_amount, 2),
            "reason": "回测到期，清仓剩余持仓"
        })
        shares = 0
        # 更新最后一天权益
        if equity_curve:
            equity_curve[-1]["value"] = round(cash, 2)

    # 4. 计算绩效
    final_capital = equity_curve[-1]["value"] if equity_curve else initial_total_value
    total_return = (final_capital - initial_total_value) / initial_total_value
    
    # 年化收益率
    days = len(equity_curve)
    years = days / 252 if days > 0 else 0
    annual_return = ((1 + total_return) ** (1 / years) - 1) if years > 0 else 0
    
    # 最大回撤
    peak = initial_total_value
    max_dd = 0.0
    for pt in equity_curve:
        if pt["value"] > peak:
            peak = pt["value"]
        dd = (peak - pt["value"]) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    
    # 胜率
    win_trades = 0
    # 配对买卖计算盈亏
    buy_stack = []
    all_returns = []
    for t in trades:
        if t["type"] in ("买入", "加仓"):
            buy_stack.append(t)
        else:
            if buy_stack:
                buy_trade = buy_stack.pop(0)
                ret = (t["price"] - buy_trade["price"]) / buy_trade["price"]
                all_returns.append(ret)
                if ret > 0:
                    win_trades += 1
    
    total_trades = len(all_returns)
    win_rate = win_trades / total_trades if total_trades > 0 else 0
    
    # 夏普比率
    if len(equity_curve) > 1:
        daily_returns = []
        for j in range(1, len(equity_curve)):
            ret = (equity_curve[j]["value"] - equity_curve[j-1]["value"]) / equity_curve[j-1]["value"]
            daily_returns.append(ret)
        mean_ret = np.mean(daily_returns)
        std_ret = np.std(daily_returns, ddof=1)
        sharpe = (mean_ret * 252 - 0.03) / (std_ret * np.sqrt(252)) if std_ret > 0 else 0
    else:
        sharpe = 0
    
    return {
        "equity_curve": equity_curve,
        "trades": trades,
        "kline_with_signals": kline_signals,
        "performance": {
            "initial_capital": initial_capital,
            "initial_total_value": round(initial_total_value, 2),
            "base_position_value": round(base_position_value, 2),
            "final_capital": round(final_capital, 2),
            "total_return": round(total_return * 100, 2),
            "annual_return": round(annual_return * 100, 2),
            "max_drawdown": round(max_dd * 100, 2),
            "sharpe_ratio": round(sharpe, 4),
            "win_rate": round(win_rate * 100, 2),
            "total_trades": total_trades,
            "win_trades": win_trades,
            "total_buy_amount": round(total_buy_amount, 2),
            "roic": round((final_capital - initial_total_value) / total_buy_amount * 100, 2) if total_buy_amount > 0 else 0
        }
    }


def _check_condition(row, indicator: str, params: dict, rule: dict) -> tuple:
    """
    检查单条规则是否触发
    
    Args:
        row: 当前K线的数据行（包含计算的指标列）
        indicator: 指标类型
        params: 指标参数
        rule: 规则定义 {"condition": "below", "value": 20}
    
    Returns:
        (是否触发, 触发原因描述)
    """
    condition = rule["condition"]
    value = rule["value"]
    
    if indicator == "RSI":
        period = params.get("period", 14)
        col = f"rsi_{period}"
        val = row.get(col, None)
        if val is None or pd.isna(val):
            return False, ""
        
        if condition == "below" and val <= value:
            return True, f"RSI({period})={val:.1f} ≤ {value}"
        if condition == "above" and val >= value:
            return True, f"RSI({period})={val:.1f} ≥ {value}"
    
    elif indicator == "KDJ":
        k_val = row.get("kdj_k", None)
        d_val = row.get("kdj_d", None)
        j_val = row.get("kdj_j", None)
        
        if k_val is None or pd.isna(k_val):
            return False, ""
        
        target = rule.get("target", "j")  # k, d, j
        
        if target == "k":
            val = k_val
        elif target == "d":
            val = d_val
        else:
            val = j_val
        
        if condition == "below" and val <= value:
            return True, f"KDJ_{target.upper()}={val:.1f} ≤ {value}"
        if condition == "above" and val >= value:
            return True, f"KDJ_{target.upper()}={val:.1f} ≥ {value}"
        if condition == "golden_cross" and k_val > d_val:
            return True, f"KDJ金叉 K={k_val:.1f} > D={d_val:.1f}"
        if condition == "dead_cross" and k_val < d_val:
            return True, f"KDJ死叉 K={k_val:.1f} < D={d_val:.1f}"
    
    elif indicator == "MACD":
        dif = row.get("macd_dif", None)
        dea = row.get("macd_dea", None)
        bar = row.get("macd_bar", None)
        
        if dif is None or pd.isna(dif):
            return False, ""
        
        if condition == "golden_cross" and dif > dea:
            return True, f"MACD金叉 DIF={dif:.4f} > DEA={dea:.4f}"
        if condition == "dead_cross" and dif < dea:
            return True, f"MACD死叉 DIF={dif:.4f} < DEA={dea:.4f}"
        if condition == "above_zero" and dif > 0:
            return True, f"MACD DIF={dif:.4f} > 0"
        if condition == "below_zero" and dif < 0:
            return True, f"MACD DIF={dif:.4f} < 0"
    
    return False, ""
