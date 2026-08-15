import streamlit as st
import pandas as pd
import plotly.express as px


st.set_page_config(page_title="交易行為分析器 / Trading Behavior Analyzer", layout="wide")

st.title("交易行為分析器 / Trading Behavior Analyzer")
st.caption("績效、風險、時間、商品、SL/TP 與專業交易心理診斷（GMT+3 夏令時間適配版）")

st.info(
    "隱私提醒 / Privacy Notice：上傳的交易檔案只會在目前的 App 執行環境中處理。"
    "如果你是在本機執行，資料通常只會留在自己的電腦，除非你把 App 部署到雲端或分享給他人使用。"
)

uploaded_file = st.file_uploader(
    "請上傳你的交易紀錄 Excel 或 CSV 檔案 / Please upload your trading history Excel or CSV file",
    type=["xlsx", "xls", "csv"]
)


def standardize_columns(df):
    df = df.copy()
    df.columns = [str(col).strip() for col in df.columns]

    cols = list(df.columns)

    if "Price.1" in cols:
        df = df.rename(columns={
            "Price": "Open Price",
            "Price.1": "Close Price"
        })
    else:
        price_indexes = [i for i, col in enumerate(cols) if col == "Price"]
        if len(price_indexes) >= 2:
            cols[price_indexes[0]] = "Open Price"
            cols[price_indexes[1]] = "Close Price"
        elif len(price_indexes) == 1:
            cols[price_indexes[0]] = "Open Price"
        df.columns = cols

    df = df.rename(columns={
        "Symbol": "Item",
        "Instrument": "Item",
        "Lots": "Volume",
        "Size": "Volume",
        "P/L": "Profit",
        "PnL": "Profit",
        "Net Profit": "Profit",
        "Profit": "Profit",
        "Opening Time": "Open Time",
        "Closed Time": "Close Time",
        "Close price": "Close Price",
        "ClosePrice": "Close Price",
        "Closing Price": "Close Price",
        "Open price": "Open Price",
        "OpenPrice": "Open Price",
        "Opening Price": "Open Price",
        "S / L": "S/L",
        "SL": "S/L",
        "Stop Loss": "S/L",
        "StopLoss": "S/L",
        "T / P": "T/P",
        "TP": "T/P",
        "Take Profit": "T/P",
        "TakeProfit": "T/P"
    })

    return df


def max_consecutive(values, condition):
    max_count = 0
    current_count = 0
    for value in values:
        if condition(value):
            current_count += 1
            max_count = max(max_count, current_count)
        else:
            current_count = 0
    return max_count


def safe_round(value, digits=2):
    if pd.isna(value):
        return 0
    return round(value, digits)


def clean_numeric_column(series):
    return pd.to_numeric(
        series.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("$", "", regex=False)
        .str.strip(),
        errors="coerce"
    )


def calculate_advanced_metrics(fdf, net_profit, gross_profit, gross_loss,
                               win_trades, loss_trades, total_trades,
                               average_win, average_loss, max_drawdown):
    """計算專業層級的績效指標，並附帶體質代表意義。"""
    m = {}
    win_rate = win_trades / total_trades if total_trades else 0
    loss_rate = loss_trades / total_trades if total_trades else 0

    aw = average_win if pd.notna(average_win) else 0
    al = average_loss if pd.notna(average_loss) else 0

    # 1. 期望值
    m["expectancy"] = win_rate * aw + loss_rate * al

    # 2. 賺賠比 Payoff Ratio
    m["payoff_ratio"] = (aw / abs(al)) if al != 0 else None

    # 3. 復原因子 Recovery Factor
    m["recovery_factor"] = (net_profit / abs(max_drawdown)) if max_drawdown != 0 else None

    # 4. Kelly 建議倉位
    if m["payoff_ratio"] and m["payoff_ratio"] > 0:
        b = m["payoff_ratio"]
        m["kelly"] = (win_rate - loss_rate / b) * 100
    else:
        m["kelly"] = None

    # 5. 類 Sharpe 與日波動
    daily = fdf.groupby("Close Date")["Profit"].sum()
    if len(daily) > 1 and daily.std(ddof=0) != 0:
        m["sharpe_like"] = daily.mean() / daily.std(ddof=0)
        m["daily_std"] = daily.std(ddof=0)
    else:
        m["sharpe_like"] = None
        m["daily_std"] = None

    # 6. 單筆標準差與變異係數 (Coefficient of Variation)
    profit_std = fdf["Profit"].std(ddof=0) if len(fdf) > 1 else 0
    m["profit_std"] = profit_std
    mean_profit = fdf["Profit"].mean()
    if mean_profit != 0 and not pd.isna(mean_profit):
        m["cv"] = (profit_std / abs(mean_profit)) * 100
    else:
        m["cv"] = None

    return m


def add_issue(issues, severity, category, title, evidence, impact, suggestion):
    issues.append({
        "severity": severity,
        "category": category,
        "title": title,
        "evidence": evidence,
        "impact": impact,
        "suggestion": suggestion,
    })


SEVERITY_META = {
    "嚴重": {"emoji": "🔴", "rank": 0},
    "警告": {"emoji": "🟠", "rank": 1},
    "注意": {"emoji": "🟡", "rank": 2},
}


if uploaded_file is not None:

    try:
        if uploaded_file.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
    except Exception as e:
        st.error("檔案讀取失敗 / File read failed，請確認檔案格式是否正確。")
        st.exception(e)
        st.stop()

    df = standardize_columns(df)

    required_columns = ["Open Time", "Close Time", "Type", "Volume", "Item", "Open Price", "Close Price", "Profit"]
    missing_columns = [col for col in required_columns if col not in df.columns]

    if missing_columns:
        st.error(f"缺少必要欄位 / Missing required columns：{missing_columns}")
        st.stop()

    if "S/L" not in df.columns:
        df["S/L"] = 0
    if "T/P" not in df.columns:
        df["T/P"] = 0

    df["Open Time"] = pd.to_datetime(df["Open Time"], errors="coerce", dayfirst=True)
    df["Close Time"] = pd.to_datetime(df["Close Time"], errors="coerce", dayfirst=True)

    df["Open Time (GMT+3)"] = df["Open Time"]
    
    df["Profit"] = clean_numeric_column(df["Profit"])
    df["Volume"] = clean_numeric_column(df["Volume"])
    df["Open Price"] = clean_numeric_column(df["Open Price"])
    df["Close Price"] = clean_numeric_column(df["Close Price"])
    df["S/L"] = clean_numeric_column(df["S/L"])
    df["T/P"] = clean_numeric_column(df["T/P"])

    df["Type"] = df["Type"].astype(str).str.strip()
    df["Item"] = df["Item"].astype(str).str.strip()

    df = df.dropna(subset=["Open Time", "Close Time", "Profit"])
    df = df.sort_values("Close Time").reset_index(drop=True)

    if df.empty:
        st.error("檔案中沒有可分析的有效交易資料 / No valid trading data found.")
        st.stop()

    df["Cumulative Profit"] = df["Profit"].cumsum()
    df["Running Max"] = df["Cumulative Profit"].cummax()
    df["Drawdown"] = df["Cumulative Profit"] - df["Running Max"]

    df["Result"] = df["Profit"].apply(lambda x: "盈利 / Win" if x > 0 else "虧損 / Loss" if x < 0 else "打平 / BE")

    df["Open Date"] = df["Open Time"].dt.date
    df["Close Date"] = df["Close Time"].dt.date
    df["Month"] = df["Close Time"].dt.to_period("M").astype(str)
    df["Weekday"] = df["Open Time"].dt.day_name()
    df["Hour"] = df["Open Time"].dt.hour
    df["Holding Minutes"] = (df["Close Time"] - df["Open Time"]).dt.total_seconds() / 60


    def calculate_sl_distance(row):
        sl = row["S/L"]
        op = row["Open Price"]
        t = row["Type"].lower()
        if pd.isna(sl) or sl == 0 or pd.isna(op):
            return 0
        if "buy" in t or "long" in t or "買" in t:
            return max(0, op - sl)
        elif "sell" in t or "short" in t or "賣" in t:
            return max(0, sl - op)
        return abs(op - sl)


    df["SL Distance"] = df.apply(calculate_sl_distance, axis=1)


    def calculate_realized_r(row):
        sl_dist = row["SL Distance"]
        op = row["Open Price"]
        cp = row["Close Price"]
        t = row["Type"].lower()
        if sl_dist == 0 or pd.isna(op) or pd.isna(cp):
            return 0
        if "buy" in t or "long" in t or "買" in t:
            diff = cp - op
        else:
            diff = op - cp
        return diff / sl_dist


    df["Realized R"] = df.apply(calculate_realized_r, axis=1)
    df["Has SL"] = df["S/L"].apply(lambda x: 1 if pd.notna(x) and x > 0 else 0)
    df["Has TP"] = df["T/P"].apply(lambda x: 1 if pd.notna(x) and x > 0 else 0)

    weekday_translation = {
        "Monday": "星期一 / Monday", "Tuesday": "星期二 / Tuesday", "Wednesday": "星期三 / Wednesday",
        "Thursday": "星期四 / Thursday", "Friday": "星期五 / Friday", "Saturday": "星期六 / Saturday", "Sunday": "星期日 / Sunday"
    }
    df["星期"] = df["Weekday"].map(weekday_translation)


    def get_time_slot_gmt3(hour):
        if 0 <= hour < 8:
            return "00:00 - 07:59 (早盤/收盤 Early/Close)"
        elif 8 <= hour < 15:
            return "08:00 - 14:59 (亞盤/歐盤開盤 Asian/Early London)"
        elif 15 <= hour < 19:
            return "15:00 - 18:59 (歐美盤黃金重疊 London/NY Overlap)"
        else:
            return "19:00 - 23:59 (美盤主力/深夜 NY Prime/Late)"


    df["時段區間 (GMT+3)"] = df["Hour"].apply(get_time_slot_gmt3)

    # =========================
    # 側邊欄篩選器 / Sidebar Filters
    # =========================
    st.sidebar.header("篩選條件 / Filters")
    item_options = sorted(df["Item"].dropna().unique().tolist())
    selected_items = st.sidebar.multiselect("選擇交易商品 / Select Instruments", options=item_options, default=item_options)

    type_options = sorted(df["Type"].dropna().unique().tolist())
    selected_types = st.sidebar.multiselect("選擇交易方向 / Select Types", options=type_options, default=type_options)

    min_date = df["Open Time"].min().date()
    max_date = df["Open Time"].max().date()
    selected_date_range = st.sidebar.date_input("選擇日期範圍 / Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)

    filtered_df = df.copy()
    if selected_items:
        filtered_df = filtered_df[filtered_df["Item"].isin(selected_items)]
    if selected_types:
        filtered_df = filtered_df[filtered_df["Type"].isin(selected_types)]
    if isinstance(selected_date_range, tuple) and len(selected_date_range) == 2:
        start_date, end_date = selected_date_range
        filtered_df = filtered_df[
            (filtered_df["Open Time"].dt.date >= start_date) &
            (filtered_df["Open Time"].dt.date <= end_date)
            ]

    if filtered_df.empty:
        st.warning("目前篩選條件下沒有交易資料 / No trading data matches current filters.")
        st.stop()

    filtered_df = filtered_df.sort_values("Close Time").reset_index(drop=True)
    filtered_df["Cumulative Profit"] = filtered_df["Profit"].cumsum()
    filtered_df["Running Max"] = filtered_df["Cumulative Profit"].cummax()
    filtered_df["Drawdown"] = filtered_df["Cumulative Profit"] - filtered_df["Running Max"]

    total_trades = len(filtered_df)
    net_profit = filtered_df["Profit"].sum()
    gross_profit = filtered_df[filtered_df["Profit"] > 0]["Profit"].sum()
    gross_loss = filtered_df[filtered_df["Profit"] < 0]["Profit"].sum()
    win_trades = len(filtered_df[filtered_df["Profit"] > 0])
    loss_trades = len(filtered_df[filtered_df["Profit"] < 0])
    win_rate = win_trades / total_trades * 100 if total_trades > 0 else 0
    average_win = filtered_df[filtered_df["Profit"] > 0]["Profit"].mean()
    average_loss = filtered_df[filtered_df["Profit"] < 0]["Profit"].mean()
    profit_factor = gross_profit / abs(gross_loss) if gross_loss != 0 else None
    max_drawdown = filtered_df["Drawdown"].min()
    max_win_streak = max_consecutive(filtered_df["Profit"], lambda x: x > 0)
    max_loss_streak = max_consecutive(filtered_df["Profit"], lambda x: x < 0)

    adv_metrics = calculate_advanced_metrics(
        filtered_df, net_profit, gross_profit, gross_loss,
        win_trades, loss_trades, total_trades, average_win, average_loss, max_drawdown
    )

    # =========================
    # 1. 核心績效與進階指標 / Core & Advanced Metrics
    # =========================
    st.subheader("整體交易績效 / Overall Trading Performance")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("總交易次數 / Total Trades", total_trades)
    c2.metric("淨盈虧 / Net Profit", safe_round(net_profit))
    c3.metric("勝率 / Win Rate", f"{win_rate:.2f}%")
    c4.metric("獲利因子 / Profit Factor", "N/A" if profit_factor is None else f"{profit_factor:.2f}")

    st.subheader("進階績效指標 / Advanced Performance Metrics")
    st.caption("滑鼠移至指標上方可看詳細說明與代表意義 / Hover over metrics for definitions.")

    ac1, ac2, ac3, ac4 = st.columns(4)
    ac1.metric(
        "期望值（每筆）/ Expectancy", safe_round(adv_metrics["expectancy"]),
        help="【含義 Meaning】每筆交易長期預期的平均盈虧。\n【代表意義 Significance】正數代表長期賺錢；負數代表系統內耗。"
    )
    ac2.metric(
        "賺賠比 / Payoff Ratio", "N/A" if adv_metrics["payoff_ratio"] is None else f"{adv_metrics['payoff_ratio']:.2f}",
        help="【含義 Meaning】平均盈利單 ÷ 平均虧損單。\n【代表意義 Significance】理想狀態應大於 1.5。"
    )
    ac3.metric(
        "復原因子 / Recovery Factor", "N/A" if adv_metrics["recovery_factor"] is None else f"{adv_metrics['recovery_factor']:.2f}",
        help="【含義 Meaning】總淨利 ÷ 最大回撤。\n【代表意義 Significance】反映賺錢效率與承受回撤痛苦的比例。"
    )
    ac4.metric(
        "Kelly 建議倉位 / Kelly Position", "N/A" if adv_metrics["kelly"] is None else f"{adv_metrics['kelly']:.1f}%",
        help="【含義 Meaning】理論最佳下注比例。\n【代表意義 Significance】實務上建議取此值的 1/4 以防範極端風險。"
    )

    ac5, ac6, ac7 = st.columns(3)
    ac5.metric(
        "報酬穩定度（類 Sharpe）/ Sharpe-like", "N/A" if adv_metrics["sharpe_like"] is None else f"{adv_metrics['sharpe_like']:.2f}",
        help="【含義 Meaning】每日盈虧均值 ÷ 日波動標準差。\n【代表意義 Significance】數值越高代表獲利曲線越平穩。"
    )
    ac6.metric(
        "單筆損益標準差 / Profit Std Dev", "N/A" if adv_metrics["profit_std"] is None else safe_round(adv_metrics["profit_std"]),
        help="【含義 Meaning】每筆交易結果的分散程度。\n【代表意義 Significance】過高代表心態容易跟著坐雲霄飛車。"
    )
    ac7.metric(
        "變異係數 / Coefficient of Variation (CV)", "N/A" if adv_metrics["cv"] is None else f"{adv_metrics['cv']:.1f}%",
        help="【含義 Meaning】標準差占平均值的百分比。\n【代表意義 Significance】越高代表結果越隨機、缺乏標準化。"
    )

    st.divider()

    # =========================
    # 2. 計劃 vs 實際 R 分析 / Planned vs Realized R
    # =========================
    st.subheader("🎯 計劃 vs 實際 R 達成率分析 / Planned vs Realized R Analysis")
    st.caption("以止損距離作為 1R 基準。分析是否有太早獲利了結或扛單超過止損的習慣。")

    col_r1, col_r2 = st.columns(2)
    avg_realized_r = filtered_df["Realized R"].mean()
    col_r1.metric("平均實際達成 R 值 / Avg Realized R", f"{safe_round(avg_realized_r)} R", help="平均每一單用風險換到了多少倍報酬。")

    fig_r = px.histogram(filtered_df, x="Realized R", nbins=30, title="每筆交易實際達成 R 值分佈 / Realized R Distribution", color="Result")
    fig_r.update_layout(xaxis_title="實際達成 R / Realized R", yaxis_title="交易筆數 / Trade Count")
    st.plotly_chart(fig_r, use_container_width=True)

    st.divider()

    # =========================
    # 3. 多維度時間與 GMT+3 時段績效表現 / Time & GMT+3 Session Performance
    # =========================
    st.subheader("📅 多維度時間與時段績效表現（GMT+3 夏令時間） / Time & Session Performance (GMT+3)")

    # (A) 月度績效 / Monthly
    st.markdown("#### 1. 月度績效表現 / Monthly Performance")
    monthly_analysis = filtered_df.groupby("Month").agg(
        交易次數_Trades=("Profit", "count"),
        淨盈虧_NetProfit=("Profit", "sum"),
        勝率_WinRate=("Profit", lambda x: (x > 0).sum() / len(x) * 100)
    ).reset_index()
    st.dataframe(monthly_analysis, use_container_width=True)

    fig_monthly = px.bar(monthly_analysis, x="Month", y="淨盈虧_NetProfit", title="各月份淨盈虧走勢 / Monthly Net Profit", color="淨盈虧_NetProfit")
    st.plotly_chart(fig_monthly, use_container_width=True)

    # (B) 星期績效 / Weekday
    st.markdown("#### 2. 星期績效表現 / Weekday Performance")
    weekday_order = ["星期一 / Monday", "星期二 / Tuesday", "星期三 / Wednesday", "星期四 / Thursday", "星期五 / Friday", "星期六 / Saturday", "星期日 / Sunday"]
    weekday_analysis = filtered_df.groupby("星期").agg(
        交易次數_Trades=("Profit", "count"),
        淨盈虧_NetProfit=("Profit", "sum"),
        勝率_WinRate=("Profit", lambda x: (x > 0).sum() / len(x) * 100)
    ).reindex(weekday_order).reset_index().dropna(subset=["交易次數_Trades"])

    st.dataframe(weekday_analysis, use_container_width=True)

    fig_weekday = px.bar(weekday_analysis, x="星期", y="淨盈虧_NetProfit", title="不同星期的淨盈虧表現 / Weekday Net Profit", color="淨盈虧_NetProfit")
    st.plotly_chart(fig_weekday, use_container_width=True)

    # (C) 區段時段績效 / Session Slot
    st.markdown("#### 3. 交易盤面時段績效表現 / Market Session Performance (GMT+3)")
    slot_analysis = filtered_df.groupby("時段區間 (GMT+3)").agg(
        交易次數_Trades=("Profit", "count"),
        淨盈虧_NetProfit=("Profit", "sum"),
        勝率_WinRate=("Profit", lambda x: (x > 0).sum() / len(x) * 100)
    ).reset_index()

    st.dataframe(slot_analysis, use_container_width=True)

    fig_slot = px.bar(slot_analysis, x="時段區間 (GMT+3)", y="淨盈虧_NetProfit", title="GMT+3 不同交易時段區間表現 / GMT+3 Session Net Profit", color="淨盈虧_NetProfit")
    st.plotly_chart(fig_slot, use_container_width=True)

    # (D) 每小時段績效 / Hourly
    st.markdown("#### 4. 實際每小時段績效表現（GMT+3） / Hourly Performance (GMT+3)")
    hourly_analysis = filtered_df.groupby("Hour").agg(
        交易次數_Trades=("Profit", "count"),
        淨盈虧_NetProfit=("Profit", "sum"),
        勝率_WinRate=("Profit", lambda x: (x > 0).sum() / len(x) * 100)
    ).reindex(range(24)).fillna(0).reset_index()

    hourly_analysis["小時 (GMT+3)"] = hourly_analysis["Hour"].apply(lambda h: f"{int(h):02d}:00")
    
    st.dataframe(hourly_analysis[["小時 (GMT+3)", "交易次數_Trades", "淨盈虧_NetProfit", "勝率_WinRate"]], use_container_width=True)

    fig_hourly = px.bar(hourly_analysis, x="小時 (GMT+3)", y="淨盈虧_NetProfit", title="GMT+3 24 小時每小時段表現 / Hourly Net Profit", color="淨盈虧_NetProfit")
    fig_hourly.update_layout(xaxis_title="開倉小時 (GMT+3) / Hour", yaxis_title="淨盈虧 / Net Profit")
    st.plotly_chart(fig_hourly, use_container_width=True)

    st.divider()

    # =========================
    # 4. 盈虧分佈與熱力圖 / Profit Distribution & Heatmap
    # =========================
    st.subheader("📊 盈虧分佈與 GMT+3 時段熱力分析 / Profit Distribution & Heatmap")
    col_p1, col_p2 = st.columns(2)

    with col_p1:
        fig_dist = px.histogram(filtered_df, x="Profit", nbins=40, title="單筆盈虧金額分佈直方圖 / PnL Distribution", color="Result")
        st.plotly_chart(fig_dist, use_container_width=True)

    with col_p2:
        fig_heat = px.density_heatmap(
            filtered_df, x="Hour", y="星期", z="Profit",
            title="星期與 GMT+3 開倉時段熱力圖 / Weekday vs Hour Heatmap",
            labels={"Hour": "開倉小時 (GMT+3) / Hour", "星期": "星期 / Weekday", "Profit": "淨盈虧 / Profit"}
        )
        st.plotly_chart(fig_heat, use_container_width=True)

    st.divider()

    # =========================
    # 5. 結構化問題診斷引擎與行為修正模擬 / Structured Issue Diagnosis & Simulation
    # =========================
    behaviour_df = filtered_df.copy()
    issues = []

    sl_set_count = filtered_df["Has SL"].sum()
    sl_set_rate = sl_set_count / total_trades * 100 if total_trades > 0 else 0
    no_sl_rate = 100 - sl_set_rate

    behaviour_df["Bad Behaviour Trade"] = False

    if no_sl_rate >= 50:
        add_issue(
            issues, "嚴重 / Critical", "風險控制 / Risk Control", "超過一半交易沒有設定止損 / Over 50% Trades Without Stop Loss",
            f"僅 {sl_set_rate:.1f}% 交易有設 SL，{no_sl_rate:.1f}% 完全裸單 / Only {sl_set_rate:.1f}% have SL, {no_sl_rate:.1f}% are naked.",
            "沒有止損等於把單筆最大虧損交給市場決定，一次極端行情就可能抹掉數十次獲利。",
            "為每一筆交易在進場前就設定硬性止損，並把單筆風險控制在帳戶的 1%～2% 以內。"
        )
        behaviour_df.loc[(behaviour_df["Has SL"] == 0) & (behaviour_df["Profit"] < 0), "Bad Behaviour Trade"] = True

    exp = adv_metrics["expectancy"]
    if exp < 0:
        add_issue(
            issues, "嚴重 / Critical", "系統體質 / System Health", "交易系統期望值為負 / Negative System Expectancy",
            f"每筆交易的期望盈虧為 {safe_round(exp)}，屬長期虧損結構 / Expectancy per trade is {safe_round(exp)}.",
            "只要繼續按同一套模式交易，交易次數越多、虧損越大，這不是運氣問題而是系統問題。",
            "暫停實盤加倉，重新檢視進出場邏輯；優先提升賺賠比或勝率其中之一。"
        )

    if profit_factor is not None and profit_factor < 1:
        add_issue(
            issues, "警告 / Warning", "系統體質 / System Health", "獲利因子低於 1 / Profit Factor Below 1",
            f"獲利因子為 {profit_factor:.2f}（總盈利 / 總虧損 < 1）/ Profit Factor is {profit_factor:.2f}.",
            "代表總虧損大於總盈利，整體策略未能穩定產生正報酬。",
            "檢查是否賺小賠大，或某類商品/時段持續拖累整體表現。"
        )

    behaviour_score = 100
    if exp < 0:
        behaviour_score -= 25
    if no_sl_rate >= 50:
        behaviour_score -= 25
    behaviour_score = max(0, round(behaviour_score, 0))

    st.subheader("🩺 結構化交易診斷報告 / Structured Diagnosis Report")
    critical = [i for i in issues if "嚴重" in i["severity"]]
    warning = [i for i in issues if "警告" in i["severity"]]
    notice = [i for i in issues if "注意" in i["severity"]]

    d1, d2, d3, d4 = st.columns(4)
    d1.metric("交易行為得分 / Discipline Score", f"{int(behaviour_score)}/100")
    d2.metric("🔴 嚴重問題 / Critical", len(critical))
    d3.metric("🟠 警告 / Warning", len(warning))
    d4.metric("🟡 注意 / Notice", len(notice))

    issues_sorted = sorted(issues, key=lambda x: SEVERITY_META[x["severity"].split(" / ")[0]]["rank"] if "/" in x["severity"] else 0)
    for idx, issue in enumerate(issues_sorted, 1):
        meta_key = issue["severity"].split(" / ")[0]
        emoji = SEVERITY_META.get(meta_key, {"emoji": "⚠️"})["emoji"]
        with st.expander(f"{emoji} [{issue['category']}] {issue['title']}", expanded=("嚴重" in issue["severity"])):
            st.markdown(f"**📊 數據證據 / Evidence：** {issue['evidence']}")
            st.markdown(f"**⚠️ 為何重要 / Importance：** {issue['impact']}")
            st.markdown(f"**✅ 具體建議 / Actionable Advice：** {issue['suggestion']}")

    # =========================
    # 行為修正後模擬盈虧計算區 / Simulation
    # =========================
    st.markdown("### 💡 修正不良行為後之理論帳戶盈虧模擬 / Simulated PnL After Correcting Bad Habits")
    st.caption("此模擬會計算若避開系統識別出的高風險行為（如無止損盲目扛單等），帳戶理論上應有的淨盈虧表現。")

    actual_net_profit = behaviour_df["Profit"].sum()
    bad_behaviour_df = behaviour_df[behaviour_df["Bad Behaviour Trade"] == True]
    improved_df = behaviour_df[behaviour_df["Bad Behaviour Trade"] == False]

    simulated_net_profit = improved_df["Profit"].sum()
    improvement_amount = simulated_net_profit - actual_net_profit
    bad_trade_count = len(bad_behaviour_df)

    sim_col1, sim_col2, sim_col3 = st.columns(3)
    sim_col1.metric("目前實際淨盈虧 / Actual Net Profit", safe_round(actual_net_profit))
    sim_col2.metric("修正後理論模擬盈虧 / Simulated Net Profit", safe_round(simulated_net_profit))
    sim_col3.metric("理論改善金額 / Theoretical Improvement", safe_round(improvement_amount), help="若避開上述風險行為可省下的虧損或增加的盈餘。")

    if bad_trade_count > 0:
        st.info(f"💡 系統在您的紀錄中共標記了 **{bad_trade_count} 筆** 高風險不良行為交易。若能嚴格執行紀律避開，帳戶理論上可多保留或增加約 **{safe_round(improvement_amount)}** 的盈餘！")
    else:
        st.success("🎉 目前未偵測到需強制剔除的嚴重違規交易，表現穩定！")

    st.divider()

    # =========================
    # 6. 完整可下載診斷報告 (Markdown) / Download Report
    # =========================
    st.subheader("📄 下載覆盤與診斷報告 / Download Review & Diagnosis Report")


    def build_text_report():
        lines = []
        lines.append("# 專業交易行為與體質診斷報告（GMT+3） / Professional Trading Diagnosis Report")
        lines.append(f"分析區間 / Date Range：{filtered_df['Open Time'].min().date()} ~ {filtered_df['Close Time'].max().date()}")
        lines.append(f"總交易次數 / Total Trades：{total_trades}｜淨盈虧 / Net Profit：{safe_round(net_profit)}")
        lines.append(f"行為修正後理論模擬盈虧 / Simulated Profit：{safe_round(simulated_net_profit)}（理論改善 / Improvement：{safe_round(improvement_amount)}）\n")

        lines.append("## 一、核心與進階績效指標 / Core & Advanced Metrics")
        lines.append(f"- 勝率 / Win Rate：{win_rate:.2f}%")
        lines.append(f"- 獲利因子 / Profit Factor：{'N/A' if profit_factor is None else round(profit_factor, 2)}")
        lines.append(f"- 每筆期望值 / Expectancy：{safe_round(adv_metrics['expectancy'])}")
        lines.append(f"- 賺賠比 / Payoff Ratio：{'N/A' if adv_metrics['payoff_ratio'] is None else round(adv_metrics['payoff_ratio'], 2)}")
        lines.append(f"- 復原因子 / Recovery Factor：{'N/A' if adv_metrics['recovery_factor'] is None else round(adv_metrics['recovery_factor'], 2)}")
        lines.append(f"- 最大回撤 / Max Drawdown：{safe_round(max_drawdown)}\n")

        lines.append(f"## 二、交易綜合評分 / Discipline Score：{int(behaviour_score)} / 100分\n")

        lines.append("## 三、系統偵測問題清單 / Detected Issues")
        if issues_sorted:
            for i, issue in enumerate(issues_sorted, 1):
                lines.append(f"\n### {i}. [{issue['severity']}｜{issue['category']}] {issue['title']}")
                lines.append(f"- **數據證據 / Evidence**：{issue['evidence']}")
                lines.append(f"- **為何重要 / Importance**：{issue['impact']}")
                lines.append(f"- **具體建議 / Advice**：{issue['suggestion']}")
        else:
            lines.append("未偵測到明顯結構性問題 / No major structural issues detected.")

        return "\n".join(lines)


    report_text = build_text_report()

    col_dl1, col_dl2 = st.columns(2)
    with col_dl1:
        st.download_button(
            label="📄 下載完整診斷報告 (Markdown) / Download Markdown Report",
            data=report_text.encode("utf-8-sig"),
            file_name="bilingual_trading_diagnosis_report_gmt3.md",
            mime="text/markdown"
        )
    with col_dl2:
        csv_data = filtered_df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="📊 下載分析後交易清單 (CSV) / Download CSV Export",
            data=csv_data,
            file_name="trading_data_analysis_bilingual_gmt3.csv",
            mime="text/csv"
        )

else:
    st.info("請上傳你的交易紀錄 Excel 或 CSV 檔案。 / Please upload your trading history Excel or CSV file.")