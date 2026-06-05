"""
数据获取模块
- 主数据源: alpha_engine 本地数据库 (alpha.db)
- 备用数据源: tushare
- 兜底数据源: 东方财富 / 模拟数据
"""
import os
import sqlite3
import pandas as pd
from typing import Optional
from pathlib import Path

# 清除系统代理设置，避免代理阻断 tushare / requests 的网络请求
for _key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
    os.environ.pop(_key, None)

# 缓存已获取的数据，避免重复请求
_data_cache: dict = {}

# Tushare token
TUSHARE_TOKEN = "2876ea85cb005fb5fa17c809a98174f2d5aae8b1f830110a5ead6211"

# alpha_engine 本地数据库路径
_ALPHA_DB_PATH = Path(r"C:\Users\Dabo\项目集合\alpha_engine\alpha.db")
if not _ALPHA_DB_PATH.exists():
    _ALPHA_DB_PATH = None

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


def generate_sample_data(code: str, freq: str = "daily", start_date: str = "2020-01-01", end_date: str = "2025-12-31") -> pd.DataFrame:
    """
    生成模拟数据（当所有在线数据源都不可用时使用）
    """
    import numpy as np
    from datetime import datetime, timedelta

    seed_val = hash(code) % 2**31
    np.random.seed(seed_val)

    # 解析日期范围
    s = datetime.strptime(start_date, "%Y-%m-%d")
    e = datetime.strptime(end_date, "%Y-%m-%d")

    dates = []
    if freq == "daily":
        d = s
        while d <= e:
            if d.weekday() < 5:
                dates.append(d)
            d += timedelta(days=1)
    else:
        d = s
        while d <= e:
            if d.weekday() == 4:  # 周五
                dates.append(d)
            d += timedelta(days=1)

    n = len(dates)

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


def _code_to_ts_code(code: str) -> str:
    """将纯数字代码转为 tushare 格式"""
    if "." in code:
        return code
    if code.startswith("6") or code.startswith("688"):
        return f"{code}.SH"
    return f"{code}.SZ"


def _fetch_from_alpha_db(code: str, freq: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
    """从 alpha_engine 本地数据库获取数据"""
    if _ALPHA_DB_PATH is None:
        return None
    try:
        ts_code = _code_to_ts_code(code)
        conn = sqlite3.connect(str(_ALPHA_DB_PATH))
        if freq == "weekly":
            df = pd.read_sql_query(
                "SELECT trade_date as date, open, high, low, close, volume "
                "FROM weekly_price WHERE ts_code = ? AND trade_date >= ? AND trade_date <= ? "
                "ORDER BY trade_date",
                conn, params=(ts_code, start_date.replace("-", ""), end_date.replace("-", ""))
            )
        else:
            conn.close()
            return None
        conn.close()
        if df is not None and not df.empty:
            df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
            # 填充缺失的数值列
            for col in ["volume", "amount"]:
                if col in df.columns:
                    df[col] = df[col].fillna(0).astype(float)
            return df
    except Exception as e:
        print(f"[{code}] alpha.db 读取失败: {e}")
    return None


def _get_name_from_alpha_db(code: str) -> Optional[str]:
    """从 alpha_engine 本地数据库获取股票名称"""
    if _ALPHA_DB_PATH is None:
        return None
    try:
        ts_code = _code_to_ts_code(code)
        conn = sqlite3.connect(str(_ALPHA_DB_PATH))
        cursor = conn.execute("SELECT name FROM stock_basic WHERE ts_code = ?", (ts_code,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return row[0]
    except Exception:
        pass
    return None


def fetch_kline(code: str, freq: str = "daily", start_date: str = "2010-01-01", end_date: str = "2025-12-31") -> Optional[dict]:
    """
    统一数据获取入口，自动切换数据源
    优先级: alpha.db(本地) → tushare → 东方财富 → 模拟数据

    返回 dict 格式（方便 JSON 序列化）
    """
    df = None

    # 1. 优先使用 alpha_engine 本地数据库
    df = _fetch_from_alpha_db(code, freq, start_date, end_date)
    if df is not None and not df.empty:
        print(f"[{code}] 使用本地 alpha.db 数据 ({len(df)}条)")

    # 2. tushare
    if df is None or df.empty:
        df = fetch_kline_tushare(code, freq, start_date, end_date)

    # 3. 东方财富
    if df is None or df.empty:
        print(f"[{code}] tushare 失败，尝试东方财富接口...")
        df = fetch_kline_backup(code, freq, start_date, end_date)

    # 4. 兜底: 模拟数据
    if df is None or df.empty:
        print(f"[{code}] 所有在线数据源失败，使用模拟数据")
        df = generate_sample_data(code, freq, start_date, end_date)

    if df is None or df.empty:
        return None

    # 填充缺失值
    df = df.fillna(0)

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
    """获取股票名称（优先 alpha.db，备用 tushare）"""
    # 1. 先查本地数据库
    name = _get_name_from_alpha_db(code)
    if name:
        return name
    # 2. tushare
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
