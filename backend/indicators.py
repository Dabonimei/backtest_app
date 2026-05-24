"""
技术指标计算模块
- RSI、KDJ、MACD
- 均线 (MA)
- 布尔带 (Bollinger Bands)
"""
import pandas as pd
import numpy as np
from typing import Optional


def calc_ma(close: pd.Series, period: int = 20) -> pd.Series:
    """计算简单移动平均线"""
    return close.rolling(window=period).mean()


def calc_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """
    计算 RSI (相对强弱指标)
    
    公式: RSI = 100 - 100/(1 + RS)
          RS = 平均涨幅 / 平均跌幅
    """
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.fillna(50)
    return rsi.round(2)


def calc_kdj(high: pd.Series, low: pd.Series, close: pd.Series, 
             n: int = 9, m1: int = 3, m2: int = 3) -> tuple:
    """
    计算 KDJ 指标
    
    返回: (K, D, J)
    """
    low_list = low.rolling(window=n).min()
    high_list = high.rolling(window=n).max()
    
    rsv = (close - low_list) / (high_list - low_list) * 100
    rsv = rsv.fillna(50)
    
    k = rsv.ewm(alpha=1/m1, adjust=False).mean()
    d = k.ewm(alpha=1/m2, adjust=False).mean()
    j = 3 * k - 2 * d
    
    return k.round(2), d.round(2), j.round(2)


def calc_macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple:
    """
    计算 MACD 指标
    
    返回: (DIF, DEA, MACD柱)
    """
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    macd_bar = 2 * (dif - dea)
    
    return dif.round(4), dea.round(4), macd_bar.round(4)


def calc_bollinger(close: pd.Series, period: int = 20, std_dev: int = 2) -> tuple:
    """
    计算布林带
    
    返回: (上轨, 中轨, 下轨)
    """
    mid = close.rolling(window=period).mean()
    std = close.rolling(window=period).std()
    
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    
    return upper.round(2), mid.round(2), lower.round(2)


def compute_indicators(df: pd.DataFrame, configs: list) -> pd.DataFrame:
    """
    根据配置批量计算指标，并附加到 DataFrame
    
    Args:
        df: K线数据 DataFrame (需包含 close, high, low 列)
        configs: 指标配置列表
            [{"type": "RSI", "params": {"period": 6}}, ...]
    
    Returns:
        附加了指标列的 DataFrame
    """
    result = df.copy()
    
    for cfg in configs:
        ind_type = cfg["type"].upper()
        params = cfg.get("params", {})
        
        if ind_type == "RSI":
            period = params.get("period", 14)
            col_name = f"rsi_{period}"
            result[col_name] = calc_rsi(result["close"], period)
            
        elif ind_type == "KDJ":
            n = params.get("n", 9)
            m1 = params.get("m1", 3)
            m2 = params.get("m2", 3)
            k, d, j = calc_kdj(result["high"], result["low"], result["close"], n, m1, m2)
            result["kdj_k"] = k
            result["kdj_d"] = d
            result["kdj_j"] = j
            
        elif ind_type == "MACD":
            fast = params.get("fast", 12)
            slow = params.get("slow", 26)
            signal = params.get("signal", 9)
            dif, dea, bar = calc_macd(result["close"], fast, slow, signal)
            result["macd_dif"] = dif
            result["macd_dea"] = dea
            result["macd_bar"] = bar
            
        elif ind_type == "MA":
            period = params.get("period", 20)
            col_name = f"ma_{period}"
            result[col_name] = calc_ma(result["close"], period)
            
        elif ind_type == "BOLL":
            period = params.get("period", 20)
            std_dev = params.get("std_dev", 2)
            upper, mid, lower = calc_bollinger(result["close"], period, std_dev)
            result["boll_upper"] = upper
            result["boll_mid"] = mid
            result["boll_lower"] = lower
    
    return result
