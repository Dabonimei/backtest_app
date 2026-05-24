"""
数据获取模块
- 主数据源: tushare (token 已内置)
- 备用数据源: 东方财富
- 兜底数据源: 模拟数据
"""
import os
import pandas as pd
from typing import Optional

# 清除系统代理设置，避免代理阻断 tushare / requests 的网络请求
for _key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
    os.environ.pop(_key, None)

# 缓存已获取的数据，避免重复请求
_data_cache: dict = {}

# Tushare token
TUSHARE_TOKEN = "2876ea85cb005fb5fa17c809a98174f2d5aae8b1f830110a5ead6211"

# Tushare pro 实例（延迟初始化）
_ts_pro = None


def _get_ts_pro():
    """获取 tushare pro 实例（单例）"""
    global _ts_pro
    if _ts_pro is None:
        import tushare as ts
        ts.set_token(TUSHARE_TOKEN)
        _ts_pro = ts.pro_api()
    return _ts_pro


def _code_to_tushare(code: str) -> str:
    """将6位代码转换为 tushare 格式 (600519.SH / 000858.SZ)"""
    code = str(code).strip().zfill(6)
    if code.startswith(('60', '68')):
        return f"{code}.SH"
    else:
        return f"{code}.SZ"


def _code_to_eastmoney(code: str) -> str:
    """将6位代码转换为东方财富格式"""
    code = str(code).strip().zfill(6)
    if code.startswith(('60', '68')):
        return f"1.{code}"
    else:
        return f"0.{code}"


def fetch_kline_tushare(code: str, freq: str = "daily", start_date: str = "2010-01-01", end_date: str = "2025-12-31") -> Optional[pd.DataFrame]:
    """
    通过 tushare 获取K线数据
    
    Args:
        code: 6位股票代码，如 600519
        freq: "daily" 日线 / "weekly" 周线
        start_date: 开始日期 YYYY-MM-DD
        end_date: 结束日期 YYYY-MM-DD
    """
    cache_key = f"ts_qfq_{code}_{freq}_{start_date}_{end_date}"
    if cache_key in _data_cache:
        return _data_cache[cache_key].copy()

    try:
        pro = _get_ts_pro()
        ts_code = _code_to_tushare(code)
        start = start_date.replace("-", "")
        end = end_date.replace("-", "")
        
        if freq == "daily":
            df = pro.daily(ts_code=ts_code, start_date=start, end_date=end, adj="qfq")
        elif freq == "weekly":
            df = pro.weekly(ts_code=ts_code, start_date=start, end_date=end, adj="qfq")
        else:
            return None

        if df is None or df.empty:
            return None

        # 统一列名: tushare 列 -> 标准列
        col_map = {
            "trade_date": "date",
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "vol": "volume",
            "amount": "amount",
            "pct_chg": "pct_change",
        }
        df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})
        
        # 确保必要的列存在
        for col in ["open", "close", "high", "low", "volume"]:
            if col not in df.columns:
                df[col] = 0
        
        # 成交量单位：tushare 的 vol 是手，转为股
        if "volume" in df.columns:
            df["volume"] = df["volume"] * 100
        
        df["date"] = pd.to_datetime(df["date"].astype(str))
        df = df.sort_values("date").reset_index(drop=True)
        
        # 转 float
        for col in ["open", "close", "high", "low", "volume", "amount"]:
            if col in df.columns:
                df[col] = df[col].astype(float)

        _data_cache[cache_key] = df.copy()
        return df

    except ImportError:
        print("tushare 未安装，尝试备用数据源...")
        return None
    except Exception as e:
        print(f"tushare 获取数据失败 [{code}]: {e}")
        return None


def fetch_kline_backup(code: str, freq: str = "daily", start_date: str = "2010-01-01", end_date: str = "2025-12-31") -> Optional[pd.DataFrame]:
    """
    备用数据源：东方财富接口
    """
    cache_key = f"backup_{code}_{freq}_{start_date}_{end_date}"
    if cache_key in _data_cache:
        return _data_cache[cache_key].copy()

    try:
        import requests
        
        secid = _code_to_eastmoney(code)
        klt_map = {"daily": "101", "weekly": "102"}
        klt = klt_map.get(freq, "101")
        
        urls = [
            f"https://push2.eastmoney.com/api/qt/stock/kline/get?secid={secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt={klt}&fqt=1&beg={start_date.replace('-', '')}&end={end_date.replace('-', '')}",
        ]
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://quote.eastmoney.com/",
            "Accept": "*/*",
        }
        
        klines = None
        for url in urls:
            try:
                resp = requests.get(url, headers=headers, timeout=15, proxies={"http": None, "https": None})
                if resp.status_code == 200:
                    data = resp.json()
                    klines = data.get("data", {}).get("klines", [])
                    if klines:
                        break
            except Exception:
                continue
        
        if not klines:
            return None

        rows = []
        for line in klines:
            parts = line.split(",")
            rows.append({
                "date": parts[0],
                "open": float(parts[1]),
                "close": float(parts[2]),
                "high": float(parts[3]),
                "low": float(parts[4]),
                "volume": float(parts[5]),
                "amount": float(parts[6]),
                "pct_change": float(parts[8]) if len(parts) > 8 else 0,
                "turnover": float(parts[10]) if len(parts) > 10 else 0,
            })

        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        
        _data_cache[cache_key] = df.copy()
        return df

    except Exception as e:
        print(f"东方财富数据源获取失败: {e}")
        return None


def generate_sample_data(code: str, freq: str = "daily", n: int = 500) -> pd.DataFrame:
    """
    生成模拟数据（当所有在线数据源都不可用时使用）
    模拟真实股价走势，包含趋势、波动、超买超卖区间
    """
    import numpy as np
    from datetime import datetime, timedelta
    
    seed_val = hash(code) % 2**31
    np.random.seed(seed_val)
    
    dates = []
    if freq == "daily":
        d = datetime(2020, 1, 1)
        trading_days = 0
        while trading_days < n:
            if d.weekday() < 5:
                dates.append(d)
                trading_days += 1
            d += timedelta(days=1)
    else:
        d = datetime(2020, 1, 1)
        weeks = 0
        while weeks < n:
            if d.weekday() == 4:
                dates.append(d)
                weeks += 1
            d += timedelta(days=1)
    
    segments = [
        ("uptrend", n // 5),
        ("volatile_up", n // 5),
        ("downtrend", n // 5),
        ("crash_recover", n // 5),
        ("uptrend", n - (n // 5) * 4),
    ]
    
    base_price = 100.0
    prices = [base_price]
    
    for seg_type, seg_len in segments:
        for i in range(seg_len):
            if seg_type == "uptrend":
                trend, vol = 0.002, 0.015
            elif seg_type == "volatile_up":
                trend, vol = 0.001, 0.03
            elif seg_type == "downtrend":
                trend, vol = -0.003, 0.025
            elif seg_type == "crash_recover":
                if i < seg_len // 2:
                    trend = -0.008 if i < seg_len // 4 else -0.004
                    vol = 0.04
                else:
                    trend, vol = 0.006, 0.03
            else:
                trend, vol = 0.001, 0.02
            
            daily_ret = np.random.normal(trend, vol)
            prices.append(prices[-1] * (1 + daily_ret))
    
    prices = [max(p, 5.0) for p in prices]
    
    rows = []
    for i in range(len(dates)):
        dt = dates[i]
        close = prices[i]
        open_p = close * (1 + np.random.normal(0, 0.008))
        daily_range = close * np.random.uniform(0.01, 0.04)
        high = max(open_p, close) + daily_range * np.random.uniform(0, 0.6)
        low = min(open_p, close) - daily_range * np.random.uniform(0, 0.6)
        volume = int(np.random.uniform(5e6, 3e8))
        
        rows.append({
            "date": dt.strftime("%Y-%m-%d"),
            "open": round(open_p, 2),
            "close": round(close, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "volume": volume,
            "amount": round(volume * close, 0),
            "pct_change": round((close - prices[i-1]) / prices[i-1] * 100, 2) if i > 0 else 0,
            "turnover": round(np.random.uniform(0.5, 5), 2),
        })
    
    return pd.DataFrame(rows)


def fetch_kline(code: str, freq: str = "daily", start_date: str = "2010-01-01", end_date: str = "2025-12-31") -> Optional[dict]:
    """
    统一数据获取入口，自动切换数据源
    优先级: tushare → 东方财富 → 模拟数据
    
    返回 dict 格式（方便 JSON 序列化）
    """
    # 1. 主数据源: tushare
    df = fetch_kline_tushare(code, freq, start_date, end_date)
    
    # 2. 备用: 东方财富
    if df is None:
        print(f"[{code}] tushare 失败，尝试东方财富接口...")
        df = fetch_kline_backup(code, freq, start_date, end_date)
    
    # 3. 兜底: 模拟数据
    if df is None or df.empty:
        print(f"[{code}] 所有在线数据源失败，使用模拟数据")
        df = generate_sample_data(code, freq, n=300 if freq == "daily" else 120)

    if df is None or df.empty:
        return None

    # 转换为 dict 列表
    records = df.to_dict(orient="records")
    for r in records:
        if "date" in r and hasattr(r["date"], "strftime"):
            r["date"] = r["date"].strftime("%Y-%m-%d")
    
    return {
        "code": code,
        "freq": freq,
        "count": len(records),
        "data": records
    }


def get_stock_name(code: str) -> str:
    """获取股票名称（通过 tushare）"""
    try:
        pro = _get_ts_pro()
        ts_code = _code_to_tushare(code)
        df = pro.stock_basic(ts_code=ts_code, fields="name")
        if df is not None and not df.empty:
            return df.iloc[0]["name"]
    except Exception:
        pass
    return code


def clear_cache():
    """清除数据缓存"""
    _data_cache.clear()
