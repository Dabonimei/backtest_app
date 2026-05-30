# A股回测系统

基于技术指标（RSI / KDJ / MACD）的 A 股量化回测工具，支持单标和组合回测。

---

## 一键启动（换电脑直接用）

### Windows 10/11
双击 **`A股回测系统.exe`**（42MB，自带 Python 环境，无需安装任何东西）
- 自动打开浏览器到 http://localhost:8765
- 黑色窗口不要关，按 Ctrl+C 停止

### macOS
双击 **`启动回测系统.command`**
- 首次运行需右键 → 打开（跳过安全检查）
- 需要系统已安装 Python 3.10+，首次会自动装依赖
- 下载 Python：https://www.python.org/downloads/

### Linux
```bash
chmod +x 启动回测系统.sh
./启动回测系统.sh
```

---

## 手动启动（开发者）

```bash
cd backtest_app/backend
pip install -r requirements.txt
python server.py
# 浏览器打开 http://localhost:8765
```

---

## 文件说明

```
backtest_app/
├── A股回测系统.exe          ← Windows 双击启动
├── 启动回测系统.command      ← macOS 双击启动
├── 启动回测系统.sh           ← Linux 终端启动
├── 启动回测系统.bat          ← Windows 备选（需 Python）
├── README.md
├── backend/
│   ├── server.py             # FastAPI 后端
│   ├── backtest_engine.py    # 回测引擎
│   ├── data_fetcher.py       # 数据获取
│   ├── indicators.py         # 指标计算
│   └── requirements.txt      # Python 依赖
└── frontend/
    ├── index.html            # 前端页面
    └── app.js                # 前端逻辑
```

---

## 功能概览

| 功能 | 说明 |
|------|------|
| 单标回测 | 单只股票 + 指标规则回测 |
| 组合回测 | 多只股票同时回测，汇总对比 |
| 股票搜索 | 输入代码或名称，自动补全（内置 5500+ A 股） |
| 买卖模式 | 固定股数 / 资金层数 / 资金比例 |
| 底仓设置 | 设置初始持仓，立即响应卖出信号 |
| 逐级触发 | 多级买卖规则按阶段触发，自动重置 |
| K 线图表 | 收盘价折线 + 买卖信号标注 + 指标叠加开关 |
| 保存报告 | 下载完整 HTML 回测报告 |
| 飞书推送 | 一键推送回测结果到飞书机器人 |
| AI 助手 | DeepSeek 对话分析（需 API Key） |

### 支持指标

| 指标 | 参数 | 条件 |
|------|------|------|
| RSI | 周期 | ≤ / ≥ 阈值 |
| KDJ | N, M1, M2 | ≤ / ≥ 阈值, 金叉, 死叉 |
| MACD | 快线, 慢线, 信号 | 金叉, 死叉, DIF >/< 0 |

---

## 常见问题

**Q: macOS 提示"无法验证开发者"**
右键 `.command` 文件 → 打开 → 仍要打开

**Q: 打不开 localhost:8765**
确认启动窗口没有关闭，服务正在运行

**Q: 回测无交易记录**
检查指标规则阈值是否合理，回测区间是否够长（建议 1 年以上）

**Q: 数据是真实的吗**
优先使用 tushare 真实行情，网络不通时自动切换模拟数据
