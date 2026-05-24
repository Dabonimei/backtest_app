"""
工具函数模块
"""
import numpy as np


def calc_max_drawdown(equity_curve: list) -> float:
    """计算最大回撤"""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for val in equity_curve:
        if val > peak:
            peak = val
        dd = (peak - val) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    return max_dd


def calc_sharpe_ratio(daily_returns: list, risk_free_rate: float = 0.03) -> float:
    """计算年化夏普比率"""
    if not daily_returns or len(daily_returns) < 2:
        return 0.0
    arr = np.array(daily_returns)
    mean_ret = np.mean(arr)
    std_ret = np.std(arr, ddof=1)
    if std_ret == 0:
        return 0.0
    # 年化
    sharpe = (mean_ret * 252 - risk_free_rate) / (std_ret * np.sqrt(252))
    return round(sharpe, 4)


def calc_annual_return(total_return: float, days: int) -> float:
    """计算年化收益率"""
    if days <= 0:
        return 0.0
    years = days / 365
    if years == 0:
        return total_return
    annual_ret = (1 + total_return) ** (1 / years) - 1
    return round(annual_ret, 4)
