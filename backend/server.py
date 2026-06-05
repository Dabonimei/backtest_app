"""
A股回测系统 - FastAPI 后端
"""
import sys
import os
import traceback
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_fetcher import fetch_kline, get_stock_name, clear_cache
from backtest_engine import run_backtest
import pandas as pd

app = FastAPI(title="A股回测系统", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- 数据模型 ---

class IndicatorRule(BaseModel):
    indicator: str  # RSI, KDJ, MACD
    params: dict = {}  # {"period": 6} or {"n": 9, "m1": 3, "m2": 3}
    buy_rules: List[dict] = []  # [{"condition": "below", "value": 20}]
    sell_rules: List[dict] = []  # [{"condition": "above", "value": 80}]


class BacktestRequest(BaseModel):
    code: str  # 股票代码，如 "600519"
    start_date: str = "2020-01-01"
    end_date: str = "2025-12-31"
    freq: str = "daily"  # daily / weekly
    initial_capital: float = 100000
    base_shares: int = 0  # 底仓股数
    rules: List[IndicatorRule] = []
    buy_mode: str = "layers"  # layers / fixed_shares / ratio
    buy_value: float = 10  # 层数 / 股数 / 比例
    sell_mode: str = "layers"  # layers / fixed_shares / ratio
    sell_value: float = 10  # 层数 / 股数 / 比例


class ComboBacktestRequest(BaseModel):
    codes: List[str]  # ["600519", "000858", ...]
    start_date: str = "2020-01-01"
    end_date: str = "2025-12-31"
    freq: str = "daily"
    initial_capital: float = 100000
    base_shares: int = 0
    rules: List[IndicatorRule] = []
    buy_mode: str = "layers"
    buy_value: float = 10
    sell_mode: str = "layers"
    sell_value: float = 10


class FeishuPushRequest(BaseModel):
    webhook_url: str
    content: str


class AIQueryRequest(BaseModel):
    query: str
    api_key: str = ""


# --- API 端点 ---

@app.get("/api/health")
def health_check():
    return {"status": "ok"}


# 股票列表缓存
_stock_list_cache: Optional[list] = None


@app.get("/api/stocks/list")
def api_stock_list():
    """获取A股股票列表（代码+名称，优先 alpha.db，缓存）"""
    global _stock_list_cache
    if _stock_list_cache is not None:
        return _stock_list_cache

    result = []

    # 1. 优先从 alpha_engine 本地数据库
    from data_fetcher import _ALPHA_DB_PATH
    if _ALPHA_DB_PATH is not None:
        try:
            import sqlite3
            conn = sqlite3.connect(str(_ALPHA_DB_PATH))
            # 股票 + ETF（如果有的话）
            df = pd.read_sql_query(
                "SELECT ts_code, name, market FROM stock_basic ORDER BY ts_code",
                conn
            )
            conn.close()
            if df is not None and not df.empty:
                for _, row in df.iterrows():
                    ts_code = str(row["ts_code"])
                    # 从 ts_code 提取纯数字代码
                    code = ts_code.split(".")[0]
                    result.append({
                        "code": code,
                        "name": str(row["name"]),
                        "ts_code": ts_code.upper()
                    })
                _stock_list_cache = result
                return result
        except Exception as e:
            print(f"alpha.db 股票列表读取失败: {e}")

    # 2. 兜底：tushare
    try:
        from data_fetcher import _get_ts_pro
        pro = _get_ts_pro()
        df = pro.stock_basic(exchange="", list_status="L", fields="ts_code,symbol,name")
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                result.append({
                    "code": str(row["symbol"]).strip(),
                    "name": str(row["name"]).strip(),
                    "ts_code": str(row["ts_code"]).strip()
                })
            _stock_list_cache = result
            return result
    except Exception as e:
        print(f"tushare 股票列表获取失败: {e}")

    # 3. 最后兜底
    fallback = [
        {"code": "600519", "name": "贵州茅台", "ts_code": "600519.SH"},
        {"code": "000858", "name": "五粮液", "ts_code": "000858.SZ"},
        {"code": "000568", "name": "泸州老窖", "ts_code": "000568.SZ"},
        {"code": "601318", "name": "中国平安", "ts_code": "601318.SH"},
        {"code": "000333", "name": "美的集团", "ts_code": "000333.SZ"},
        {"code": "600036", "name": "招商银行", "ts_code": "600036.SH"},
        {"code": "000651", "name": "格力电器", "ts_code": "000651.SZ"},
        {"code": "600276", "name": "恒瑞医药", "ts_code": "600276.SH"},
        {"code": "000002", "name": "万科A", "ts_code": "000002.SZ"},
        {"code": "600900", "name": "长江电力", "ts_code": "600900.SH"},
        {"code": "000963", "name": "华东医药", "ts_code": "000963.SZ"},
        {"code": "300750", "name": "宁德时代", "ts_code": "300750.SZ"},
        {"code": "002415", "name": "海康威视", "ts_code": "002415.SZ"},
        {"code": "603259", "name": "药明康德", "ts_code": "603259.SH"},
        {"code": "601012", "name": "隆基绿能", "ts_code": "601012.SH"},
        {"code": "300059", "name": "东方财富", "ts_code": "300059.SZ"},
        {"code": "600030", "name": "中信证券", "ts_code": "600030.SH"},
        {"code": "000001", "name": "平安银行", "ts_code": "000001.SZ"},
        {"code": "002594", "name": "比亚迪", "ts_code": "002594.SZ"},
        {"code": "688981", "name": "中芯国际", "ts_code": "688981.SH"},
    ]
    _stock_list_cache = fallback
    return fallback


@app.get("/api/stock/name/{code}")
def api_get_stock_name(code: str):
    """获取股票名称"""
    name = get_stock_name(code)
    return {"code": code, "name": name}


@app.get("/api/stock/data/{code}")
def api_get_stock_data(code: str, freq: str = "daily", start_date: str = "2020-01-01", end_date: str = "2025-12-31"):
    """获取股票K线数据"""
    data = fetch_kline(code, freq, start_date, end_date)
    if data is None:
        raise HTTPException(status_code=404, detail=f"无法获取股票 {code} 的数据，请检查代码是否正确")
    return data


@app.post("/api/backtest/single")
def api_backtest_single(req: BacktestRequest):
    """单标回测"""
    try:
        # 1. 获取K线数据
        kline_data = fetch_kline(req.code, req.freq, req.start_date, req.end_date)
        if kline_data is None:
            raise HTTPException(status_code=404, detail=f"无法获取股票 {req.code} 的K线数据")
        
        # 2. 转为 DataFrame
        df = pd.DataFrame(kline_data["data"])
        df["date"] = pd.to_datetime(df["date"])
        
        if df.empty:
            raise HTTPException(status_code=404, detail=f"股票 {req.code} 在指定区间内无数据")
        
        # 3. 构建规则配置
        rules_config = {
            "rules": [r.model_dump() for r in req.rules],
            "buy_mode": req.buy_mode,
            "buy_value": req.buy_value,
            "sell_mode": req.sell_mode,
            "sell_value": req.sell_value
        }

        # 4. 执行回测
        result = run_backtest(df, rules_config, req.initial_capital, req.base_shares)
        
        # 5. 获取股票名称
        stock_name = get_stock_name(req.code)
        
        return {
            "code": req.code,
            "name": stock_name,
            "freq": req.freq,
            "result": result
        }
    
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"回测失败: {str(e)}")


@app.post("/api/backtest/combo")
def api_backtest_combo(req: ComboBacktestRequest):
    """组合回测"""
    results = []
    errors = []
    
    for code in req.codes:
        code = code.strip()
        if not code:
            continue
        try:
            kline_data = fetch_kline(code, req.freq, req.start_date, req.end_date)
            if kline_data is None:
                errors.append({"code": code, "error": "无法获取数据"})
                continue
            
            df = pd.DataFrame(kline_data["data"])
            df["date"] = pd.to_datetime(df["date"])
            
            if df.empty:
                errors.append({"code": code, "error": "无数据"})
                continue
            
            rules_config = {
                "rules": [r.model_dump() for r in req.rules],
                "buy_mode": req.buy_mode,
                "buy_value": req.buy_value,
                "sell_mode": req.sell_mode,
                "sell_value": req.sell_value
            }

            result = run_backtest(df, rules_config, req.initial_capital, req.base_shares)
            stock_name = get_stock_name(code)
            
            results.append({
                "code": code,
                "name": stock_name,
                "result": result
            })
            
        except Exception as e:
            errors.append({"code": code, "error": str(e)})
    
    return {
        "results": results,
        "errors": errors,
        "total": len(req.codes),
        "success": len(results),
        "failed": len(errors)
    }


@app.post("/api/cache/clear")
def api_clear_cache():
    """清除数据缓存"""
    clear_cache()
    return {"status": "ok", "message": "缓存已清除"}


@app.post("/api/ai/query")
def api_ai_query(req: AIQueryRequest):
    """转发查询到 DeepSeek API"""
    import requests as req_lib
    try:
        resp = req_lib.post(
            "https://api.deepseek.com/chat/completions",
            json={
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": "你是一个专业的A股量化投资分析师。用户会提供回测数据（包括收益率、夏普比率、最大回撤、胜率、交易次数等），请基于数据给出具体分析：1）策略表现评估 2）风险提示 3）改进建议。用中文回答，控制在500字以内，分点列出，言之有物。如果用户没有提供回测数据，请引导用户先运行回测再提问。"},
                    {"role": "user", "content": req.query}
                ],
                "max_tokens": 500,
                "temperature": 0.7
            },
            headers={
                "Authorization": "Bearer " + (req.api_key or "sk-4f1c61ac7ef64d25a4c0c443bd1e8c7b"),
                "Content-Type": "application/json"
            },
            timeout=30,
            proxies={"http": None, "https": None}
        )
        if resp.status_code == 200:
            data = resp.json()
            answer = data["choices"][0]["message"]["content"]
            return {"answer": answer}
        else:
            raise HTTPException(status_code=resp.status_code, detail=f"DeepSeek API 返回错误: {resp.text[:200]}")
    except req_lib.RequestException as e:
        raise HTTPException(status_code=500, detail=f"请求 DeepSeek 失败: {str(e)}")


@app.post("/api/push/feishu")
def api_push_feishu(req: FeishuPushRequest):
    """转发飞书机器人推送"""
    import requests as req_lib
    try:
        payload = {
            "msg_type": "text",
            "content": {"text": req.content}
        }
        resp = req_lib.post(
            req.webhook_url,
            json=payload,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        result = resp.json()
        if result.get("code") == 0 or result.get("StatusCode") == 0:
            return {"status": "ok", "message": "推送成功"}
        else:
            raise HTTPException(status_code=400, detail=f"飞书返回错误: {result.get('msg', str(result))}")
    except req_lib.RequestException as e:
        raise HTTPException(status_code=500, detail=f"推送请求失败: {str(e)}")


class OptimizeRequest(BaseModel):
    code: str
    start_date: str = "2020-01-01"
    end_date: str = "2025-12-31"
    freq: str = "daily"
    initial_capital: float = 100000
    base_shares: int = 0
    buy_mode: str = "fixed_shares"
    buy_value: float = 100
    sell_mode: str = "fixed_shares"
    sell_value: float = 100
    indicator: str = "RSI"
    indicator_params: dict = {}
    buy_min: int = 10
    buy_max: int = 40
    sell_min: int = 60
    sell_max: int = 90
    step: int = 5


@app.post("/api/backtest/optimize")
def api_backtest_optimize(req: OptimizeRequest):
    """
    参数优化：网格搜索最优RSI买卖阈值
    
    在指定范围内遍历买卖阈值组合，找到收益最高的参数配置。
    搜索范围：买入阈值 buy_min~buy_max，卖出阈值 sell_min~sell_max，步长 step。
    """
    code = req.code.strip()
    freq = req.freq
    kline = fetch_kline(code, freq, req.start_date, req.end_date)
    if kline is None or kline.get("data") is None or len(kline["data"]) == 0:
        raise HTTPException(status_code=400, detail=f"无法获取 {code} 的数据")
    stock_name = get_stock_name(code)

    df = pd.DataFrame(kline["data"])
    df["date"] = pd.to_datetime(df["date"])

    results = []
    buy_vals = list(range(req.buy_min, req.buy_max + 1, req.step))
    sell_vals = list(range(req.sell_min, req.sell_max + 1, req.step))

    for buy_thresh in buy_vals:
        for sell_thresh in sell_vals:
            rules_config = {
                "rules": [{
                    "indicator": req.indicator,
                    "params": req.indicator_params or {"period": 6},
                    "buy_rules": [{"condition": "below", "value": buy_thresh}],
                    "sell_rules": [{"condition": "above", "value": sell_thresh}]
                }],
                "buy_mode": req.buy_mode,
                "buy_value": req.buy_value,
                "sell_mode": req.sell_mode,
                "sell_value": req.sell_value
            }

            bt_result = run_backtest(df, rules_config, req.initial_capital, req.base_shares)
            perf = bt_result["performance"]

            results.append({
                "buy_below": buy_thresh,
                "sell_above": sell_thresh,
                "total_return": perf["total_return"],
                "annual_return": perf["annual_return"],
                "max_drawdown": perf["max_drawdown"],
                "sharpe_ratio": perf["sharpe_ratio"],
                "win_rate": perf["win_rate"],
                "total_trades": perf["total_trades"],
                "final_capital": perf["final_capital"]
            })

    results.sort(key=lambda x: x["total_return"], reverse=True)

    return {
        "code": code,
        "name": stock_name,
        "freq": freq,
        "total_combinations": len(buy_vals) * len(sell_vals),
        "top_results": results[:10],
        "best": results[0] if results else None
    }




class ExtremeBacktestRequest(BaseModel):
    code: str
    start_date: str = "2000-01-01"
    end_date: str = "2025-12-31"
    initial_capital: float = 50000


@app.post("/api/backtest/extreme")
def api_extreme_backtest(req: ExtremeBacktestRequest):
    """
    极端回测：RSI(6)周线历史最低10次买入 + 最高10次卖出
    每次固定100股，按时间顺序执行，计算最终收益率
    """
    from backtest_engine import run_backtest
    from indicators import compute_indicators

    code = req.code.strip()
    kline = fetch_kline(code, "weekly", req.start_date, req.end_date)
    if kline is None or kline.get("data") is None or len(kline["data"]) == 0:
        raise HTTPException(status_code=400, detail=f"无法获取 {code} 的数据")
    stock_name = get_stock_name(code)

    df = pd.DataFrame(kline["data"])
    df["date"] = pd.to_datetime(df["date"])

    # 计算 RSI(6)
    df = compute_indicators(df, [{"type": "RSI", "params": {"period": 6}}])
    df = df.dropna(subset=["rsi_6"])
    df = df.iloc[30:]  # 跳过前30根K线（指标计算不充分）

    if len(df) < 20:
        raise HTTPException(status_code=400, detail=f"{code} 数据不足，无法进行极端回测")

    # 找 RSI 最低的10次（买入点）和最高的10次（卖出点）
    n = min(10, len(df) // 2)
    bottom_n = df.nsmallest(n, "rsi_6")
    top_n = df.nlargest(n, "rsi_6")

    # 合并事件，按时间排序
    events = []
    for _, row in bottom_n.iterrows():
        events.append({"date": str(row["date"])[:10], "type": "buy", "rsi": round(float(row["rsi_6"]), 2), "price": round(float(row["close"]), 2)})
    for _, row in top_n.iterrows():
        events.append({"date": str(row["date"])[:10], "type": "sell", "rsi": round(float(row["rsi_6"]), 2), "price": round(float(row["close"]), 2)})
    events.sort(key=lambda x: x["date"])

    # 模拟交易
    cash = req.initial_capital
    shares = 0
    buy_count = 0
    sell_count = 0
    kline_data = []
    equity_curve = []

    # 构建K线查找表
    kline_map = {}
    for _, row in df.iterrows():
        d = str(row["date"])[:10]
        kline_map[d] = {
            "date": d, "open": float(row["open"]), "close": float(row["close"]),
            "high": float(row["high"]), "low": float(row["low"]),
            "rsi_6": round(float(row["rsi_6"]), 2), "signal": 0
        }

    # 构建事件日期索引：每个日期有哪些交易
    event_map = {}
    for event in events:
        d = event["date"]
        if d not in event_map:
            event_map[d] = []
        event_map[d].append(event)

    # 重置资金和持仓，逐行模拟
    cash = req.initial_capital
    shares = 0
    buy_count = 0
    sell_count = 0
    executed_events = []

    for _, row in df.iterrows():
        d = str(row["date"])[:10]
        close_price = float(row["close"])

        # 处理当天的事件
        if d in event_map:
            for event in event_map[d]:
                price = event["price"]
                if event["type"] == "buy" and cash >= price * 100:
                    shares += 100
                    cash -= price * 100
                    buy_count += 1
                    if d in kline_map:
                        kline_map[d]["signal"] = 1
                    executed_events.append(event)
                elif event["type"] == "sell" and shares >= 100:
                    shares -= 100
                    cash += price * 100
                    sell_count += 1
                    if d in kline_map:
                        kline_map[d]["signal"] = -1
                    executed_events.append(event)

        # 记录当日权益（使用当天的持仓和现金）
        pos_val = shares * close_price
        total_val = cash + pos_val
        equity_curve.append({"date": d, "value": round(total_val, 2)})

    # 如果最后还有剩余持仓，按截止日期收盘价强制卖出
    last_close = float(df.iloc[-1]["close"]) if len(df) > 0 else 0
    last_date = str(df.iloc[-1]["date"])[:10] if len(df) > 0 else ""
    if shares >= 100 and last_close > 0:
        cash += shares * last_close
        executed_events.append({
            "date": last_date, "type": "sell_force",
            "rsi": round(float(df.iloc[-1]["rsi_6"]), 2) if "rsi_6" in df.iloc[-1] else 0,
            "price": round(last_close, 2)
        })
        if last_date in kline_map:
            kline_map[last_date]["signal"] = -1
        sell_count += 1
        shares = 0

    # 更新最后一条权益（强制卖出后）
    if equity_curve:
        equity_curve[-1]["value"] = round(cash, 2)

    # 权益曲线已在上面的循环中逐行计算

    # K线数据（标记买卖信号）
    for d in sorted(kline_map.keys()):
        kline_data.append(kline_map[d])

    # 最终权益
    final_capital = cash
    total_return = (final_capital - req.initial_capital) / req.initial_capital * 100

    return {
        "code": code,
        "name": stock_name,
        "initial_capital": req.initial_capital,
        "final_capital": round(final_capital, 2),
        "final_shares": shares,
        "buy_count": buy_count,
        "sell_count": sell_count,
        "events": executed_events,
        "equity_curve": equity_curve,
        "kline_data": kline_data,  # 全部周线用于图表
        "performance": {
            "total_return": round(total_return, 2),
            "final_capital": round(final_capital, 2),
            "initial_capital": req.initial_capital,
            "total_trades": buy_count + sell_count
        }
    }



@app.get("/api/data/range")
def api_data_range():
    """获取数据库的日期范围"""
    from data_fetcher import _ALPHA_DB_PATH
    if _ALPHA_DB_PATH is not None:
        try:
            import sqlite3
            conn = sqlite3.connect(str(_ALPHA_DB_PATH))
            cursor = conn.execute("SELECT MIN(trade_date), MAX(trade_date) FROM weekly_price")
            row = cursor.fetchone()
            conn.close()
            if row:
                return {
                    "min_date": f"{row[0][:4]}-{row[0][4:6]}-{row[0][6:]}",
                    "max_date": f"{row[1][:4]}-{row[1][4:6]}-{row[1][6:]}"
                }
        except Exception:
            pass
    return {"min_date": "2018-01-01", "max_date": "2026-06-04"}


# --- 静态文件服务 ---
# 兼容 PyInstaller 打包和源码运行两种方式
if getattr(sys, 'frozen', False):
    _BASE_DIR = Path(sys._MEIPASS)
else:
    _BASE_DIR = Path(__file__).parent.parent

frontend_dir = _BASE_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")


@app.get("/")
def serve_frontend():
    """提供前端页面"""
    index_path = frontend_dir / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "A股回测系统 API 已启动，请访问前端页面"}


if __name__ == "__main__":
    import uvicorn
    import webbrowser
    import socket

    # 获取局域网 IP
    local_ip = "localhost"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except:
        pass

    port = 8765
    print("=" * 55)
    print("  A股回测系统")
    print(f"  本机访问: http://localhost:{port}")
    if local_ip != "localhost":
        print(f"  iPhone/iPad 访问: http://{local_ip}:{port}")
        print(f"  (确保手机和电脑在同一 WiFi)")
    print(f"  按 Ctrl+C 停止")
    print("=" * 55)
    webbrowser.open(f"http://localhost:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
