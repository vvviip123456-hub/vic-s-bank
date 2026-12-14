"""Lisa & Rody 雲端銀行 — 質感升級版
功能邏輯全部保留，只改體驗與安全：
- 暖米底色 + 深藍金漸層存款卡、圓角卡片
- 存款卡顯示本月存入 / 本月支出
- 打卡進度條、近 6 個月收支趨勢圖
- 爸爸密碼改用 Streamlit Secrets（舊密碼已公開，請換新密碼）
設定：Streamlit Cloud → Settings → Secrets，貼上 SUPABASE_URL、
SUPABASE_ANON_KEY、DAD_PASSWORD 三行。
"""
import hashlib
import hmac
import os
import secrets as _secrets
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Lisa & Rody 雲端銀行",
    page_icon="🐱",
    layout="centered",
    initial_sidebar_state="expanded",
)


try:
    from mawan_image import MAWAN_IMAGE_B64 as MAWAN_B64
    from mawan_image import MAWAN_LISA_B64, MAWAN_RODY_B64

    CHILD_MAWAN_B64 = {"Lisa": MAWAN_LISA_B64, "Rody": MAWAN_RODY_B64}
except Exception:
    MAWAN_B64 = ""
    CHILD_MAWAN_B64 = {}

CHILD_IDS = {
    "Lisa": "c8dca726-4350-46e8-a4d9-eaa7add7eb37",
    "Rody": "709b97c8-607b-4a2b-a771-6cce36ebc5f7",
}
CHILD_EMOJI = {"Lisa": "👧", "Rody": "👦"}
# 每個小孩一個專屬顏色，畫面一眼就能分出來
CHILD_THEME = {
    "Lisa": {
        "gradient": "linear-gradient(135deg, #7EC8E3 0%, #5BA8CF 55%, #B3E0F2 115%)",
        "shadow": "rgba(91,168,207,.35)",
        "accent": "#3E8FB8",
        "soft": "#E0F2FA",
        "label": "🩵 Lisa 的存錢筒",
    },
    "Rody": {
        "gradient": "linear-gradient(135deg, #FF9A3D 0%, #FF7E5F 55%, #FEB47B 115%)",
        "shadow": "rgba(255,126,95,.35)",
        "accent": "#E86A17",
        "soft": "#FFE8D2",
        "label": "🚀 Rody 的存錢筒",
    },
}
REWARD_MAPPING = {1: 10, 2: 20, 3: 30, 4: 50, 5: 60, 6: 80, 7: 100}
WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]


def _secret(name, default=None):
    """先讀 Streamlit Secrets，再讀環境變數，最後才用預設值。"""
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name, default)


SUPABASE_URL = _secret(
    "SUPABASE_URL", "https://tnjmtcldhwzwheylyzwi.supabase.co"
)
SUPABASE_KEY = _secret(
    "SUPABASE_ANON_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InRuam10Y2xkaHd6d2hleWx5endpIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzQyNDY3NzYsImV4cCI6MjA4OTgyMjc3Nn0.6lNYuqH0ymDNQe-GxKkvkRMY9-yIYxawJQKHyqRGAWE",
)
DAD_PASSWORD = _secret("DAD_PASSWORD")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# 爸爸密碼可在 app 內變更：新密碼以 PBKDF2 雜湊存放在 transactions 的一筆
# 特殊紀錄裡（不存明碼、小孩查詢看不到）。還沒變更過時，用 Secrets 的
# DAD_PASSWORD 登入；變更後以資料庫裡的雜湊為準。若忘記新密碼，到
# Supabase 把這筆特殊紀錄刪掉，就會恢復用 Secrets 的密碼登入。
# transactions.user_id 有外鍵限制，只能用既有小孩的 id，所以雜湊藏在 Lisa
# 名下一筆金額 0 的特殊紀錄裡：不影響餘額、配息、打卡，小孩介面和
# 爸爸的修改清單都只顯示金額不為 0 的紀錄，所以看不到它。
DAD_SETTINGS_ID = CHILD_IDS["Lisa"]
DAD_PASSWORD_PREFIX = "🔐 DAD_PASSWORD_HASH:"
ANNUAL_RATE_PREFIX = "🔐 ANNUAL_RATE:"
DEFAULT_ANNUAL_RATE = 0.10  # 預設年息 10%，每月配息


def _hash_password(password, salt=None):
    salt = salt or _secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000
    ).hex()
    return f"{salt}:{digest}"


def _verify_password(password, stored):
    try:
        salt, _ = stored.split(":", 1)
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(_hash_password(password, salt), stored)


def _stored_setting(prefix):
    """回傳 (record_id, value)；沒有這筆設定紀錄就回傳 (None, None)。"""
    try:
        res = (
            supabase.table("transactions")
            .select("id, description")
            .eq("user_id", DAD_SETTINGS_ID)
            .like("description", prefix + "%")
            .execute()
        )
    except Exception:
        return None, None
    for row in res.data or []:
        desc = str(row.get("description", ""))
        if desc.startswith(prefix):
            return row.get("id"), desc[len(prefix):]
    return None, None


def _save_setting(prefix, value):
    record_id, _ = _stored_setting(prefix)
    description = prefix + value
    if record_id:
        supabase.table("transactions").update(
            {"description": description}
        ).eq("id", record_id).execute()
    else:
        supabase.table("transactions").insert(
            {
                "user_id": DAD_SETTINGS_ID,
                "amount": 0,
                "description": description,
                "type": "income",
            }
        ).execute()


def _stored_password_hash():
    """回傳 (record_id, hash)；還沒在 app 內變更過密碼就回傳 (None, None)。"""
    return _stored_setting(DAD_PASSWORD_PREFIX)


def check_dad_password(password):
    if not password:
        return False
    _, stored = _stored_password_hash()
    if stored:
        return _verify_password(password, stored)
    return bool(DAD_PASSWORD) and hmac.compare_digest(password, DAD_PASSWORD)


def change_dad_password(new_password):
    _save_setting(DAD_PASSWORD_PREFIX, _hash_password(new_password))


def get_annual_rate():
    """目前設定的年息（小數，例如 0.10 = 10%）；沒設定過就用預設 10%。"""
    _, value = _stored_setting(ANNUAL_RATE_PREFIX)
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return DEFAULT_ANNUAL_RATE
    return rate if 0 <= rate <= 1 else DEFAULT_ANNUAL_RATE


def set_annual_rate(rate):
    _save_setting(ANNUAL_RATE_PREFIX, f"{rate:.6f}")


ANNUAL_RATE = get_annual_rate()
# 年息換算成月配息利率（複利）：年息 10% → 每月約 0.797%
MONTHLY_RATE = (1 + ANNUAL_RATE) ** (1 / 12) - 1
ANNUAL_RATE_TEXT = f"{ANNUAL_RATE * 100:g}%"

tw_now = datetime.utcnow() + timedelta(hours=8)
tw_today = tw_now.date()

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700;900&display=swap');
    html, body, [class*="css"] {
        font-family: 'Noto Sans TC', -apple-system, 'Microsoft JhengHei', sans-serif;
    }
    .stApp { background: linear-gradient(180deg, #FFF6E9 0%, #FFEEDD 55%, #FFF9F0 100%); }
    .hero {
        background: linear-gradient(135deg, #FF9A3D 0%, #FF7E5F 55%, #FEB47B 115%);
        border-radius: 28px; padding: 24px 26px 20px; color: #fff;
        box-shadow: 0 14px 32px rgba(255,126,95,.35); margin-bottom: 6px;
        display: flex; align-items: center; gap: 18px;
    }
    .hero .hero-main { flex: 1; min-width: 0; }
    .hero img.mawan {
        width: 118px; height: 118px; object-fit: cover; border-radius: 50%;
        border: 4px solid rgba(255,255,255,.85); flex-shrink: 0;
        box-shadow: 0 8px 20px rgba(0,0,0,.18);
    }
    .hero .label { font-size: 14px; opacity: .92; letter-spacing: 2px; font-weight: 700; }
    .hero .amount { font-size: 46px; font-weight: 900; line-height: 1.15; margin: 4px 0 6px; }
    .hero .note { font-size: 13px; opacity: .95; }
    .hero .pill {
        display: inline-block; background: rgba(255,255,255,.22);
        border: 1px solid rgba(255,255,255,.4); border-radius: 999px;
        padding: 4px 12px; font-size: 12px; margin: 10px 6px 0 0; font-weight: 700;
    }
    .card {
        background: #fff; border-radius: 24px; padding: 18px 20px;
        box-shadow: 0 6px 20px rgba(255,154,61,.13); margin: 14px 0;
        border: 2px solid #FFE8D2;
    }
    .card h3 { margin: 0 0 4px; font-size: 18px; }
    .card p.sub { margin: 0 0 10px; color: #8A7B6B; font-size: 13px; }
    .clock-row { display: flex; justify-content: space-between; margin-top: 8px; }
    .clock { text-align: center; font-size: 12px; color: #8A7B6B; }
    .clock .dot { font-size: 30px; line-height: 1.1; }
    .clock.done .dot { filter: drop-shadow(0 2px 6px rgba(255,154,61,.55)); }
    .clock.today { color: #E86A17; font-weight: 700; }
    .muted { color: #8A7B6B; font-size: 13px; }
    .stButton > button {
        border-radius: 999px; font-weight: 700;
        background: linear-gradient(135deg, #FF9A3D, #FF7E5F); color: #fff; border: none;
        box-shadow: 0 6px 16px rgba(255,126,95,.35);
    }
    .stButton > button:hover { color: #fff; filter: brightness(1.05); }
    div[data-testid="stMetric"] {
        background: #fff; border-radius: 20px; padding: 12px 14px;
        box-shadow: 0 6px 20px rgba(255,154,61,.13); border: 2px solid #FFE8D2;
    }
    .badge-row { display: flex; justify-content: space-between; gap: 8px; margin-top: 10px; }
    .badge { text-align: center; flex: 1; }
    .badge .medal { font-size: 40px; line-height: 1.15; }
    .badge.locked .medal { filter: grayscale(1); opacity: .35; }
    .badge .bname { font-size: 12px; font-weight: 700; color: #6B4F35; }
    .badge.locked .bname { color: #B8A894; }
    .mawan-say {
        display: flex; align-items: center; gap: 12px; margin: 14px 0 2px;
    }
    .mawan-say img {
        width: 56px; height: 56px; object-fit: cover; border-radius: 50%;
        border: 3px solid #FFD9B3; flex-shrink: 0;
    }
    .mawan-say .bubble {
        background: #fff; border: 2px solid #FFE0C2; border-radius: 18px;
        padding: 10px 14px; font-size: 14px; color: #6B4F35; font-weight: 500;
        box-shadow: 0 4px 14px rgba(255,154,61,.12);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fetch_transactions(child_id):
    res = (
        supabase.table("transactions")
        .select("*")
        .eq("user_id", child_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data or []


def to_taipei_date(value):
    """把 created_at 轉成台北日期字串，失敗就回傳前 10 碼。"""
    try:
        return pd.to_datetime(value).tz_convert("Asia/Taipei").strftime("%Y-%m-%d")
    except Exception:
        return str(value or "")[:10]


# ==========================================
# 系統自動化（進站自動執行，邏輯與舊版完全相同）
# ==========================================
# 【自動化 A：每月 10 日自動配息】
if tw_today.day >= 10:
    interest_desc = f"💰 {tw_today.year}年{tw_today.month}月配息"
    for child_name, c_id in CHILD_IDS.items():
        res = supabase.table("transactions").select("amount, description").eq("user_id", c_id).execute()
        if res.data:
            already_paid = any(interest_desc == str(row.get("description", "")) for row in res.data)
            if not already_paid:
                total_balance = sum(row.get("amount", 0) for row in res.data)
                interest = int(total_balance * MONTHLY_RATE)
                if interest > 0:
                    supabase.table("transactions").insert(
                        {"user_id": c_id, "amount": interest, "description": interest_desc, "type": "income"}
                    ).execute()

# 【自動化 B：每週一下午 2 點結算時鐘獎勵】
curr_week_monday = tw_today - timedelta(days=tw_today.weekday())
settlement_threshold = datetime(curr_week_monday.year, curr_week_monday.month, curr_week_monday.day, 14, 0, 0)
if tw_now >= settlement_threshold:
    settle_week_start = curr_week_monday - timedelta(days=7)
else:
    settle_week_start = curr_week_monday - timedelta(days=14)

settle_week_end = settle_week_start + timedelta(days=6)
settlement_desc = f"🎁 {settle_week_start.strftime('%m/%d')}至{settle_week_end.strftime('%m/%d')} 準時任務獎勵"

for child_name, c_id in CHILD_IDS.items():
    res_settle = (
        supabase.table("transactions")
        .select("description")
        .eq("user_id", c_id)
        .eq("description", settlement_desc)
        .execute()
    )
    if not res_settle.data:
        clock_res = (
            supabase.table("transactions")
            .select("description")
            .eq("user_id", c_id)
            .eq("amount", 0)
            .execute()
        )
        count = 0
        for i in range(7):
            d_str = f"🕒 任務打卡 ({(settle_week_start + timedelta(days=i)).strftime('%Y-%m-%d')})"
            if any(r.get("description") == d_str for r in clock_res.data):
                count += 1
        reward_amount = REWARD_MAPPING.get(count, 0)
        supabase.table("transactions").insert(
            {"user_id": c_id, "amount": reward_amount, "description": settlement_desc, "type": "income"}
        ).execute()

# 側邊欄：切換身分
st.sidebar.markdown("### 🐱 雲端銀行")
if MAWAN_B64:
    st.sidebar.markdown(
        f"<img src='data:image/jpeg;base64,{MAWAN_B64}' "
        "style='width:100%;border-radius:20px;border:3px solid #FFD9B3;'/>"
        "<p class='muted' style='text-align:center;margin-top:6px;'>"
        "我是行長嬤丸，陪你一起存錢喵～</p>",
        unsafe_allow_html=True,
    )
role = st.sidebar.radio("切換身分", ["👧👦 小孩查詢", "👨 爸爸管理"])
st.sidebar.markdown(
    f"<p class='muted'>年息 {ANNUAL_RATE_TEXT} 每月自動配息<br>週一 14:00 發放上週打卡獎金</p>",
    unsafe_allow_html=True,
)

# ==================================================================
# 👨 爸爸管理
# ==================================================================
if role == "👨 爸爸管理":
    st.title("爸比專屬管理區 🔒")
    st.write("這裡可以幫小孩存錢，也可以修改或刪除紀錄。")

    _, _stored_hash = _stored_password_hash()
    if not DAD_PASSWORD and not _stored_hash:
        st.warning(
            "🔐 還沒設定爸爸密碼。請到 Streamlit Cloud → App Settings → Secrets，"
            "加入一行 `DAD_PASSWORD = \"你的新密碼\"` 後重新部署。"
            "舊密碼已經出現在公開的 GitHub 紀錄裡，請不要再沿用舊密碼。"
        )
        st.stop()

    password = st.text_input("請輸入爸比專屬密碼", type="password")

    if check_dad_password(password):
        st.success("解鎖成功！")
        tab1, tab2, tab3, tab4 = st.tabs(
            ["💰 新增存款", "📝 修改 / 刪除紀錄", "🔐 變更密碼", "⚙️ 利率設定"]
        )

        with tab1:
            child = st.selectbox("選擇小孩", ["Lisa", "Rody"], key="add_child")
            amount = st.number_input("存入金額", min_value=1, step=10, key="add_amount")
            note = st.text_input("備註", placeholder="例如：幫忙做家事獎勵", key="add_note")
            if st.button("確認存入", type="primary"):
                supabase.table("transactions").insert(
                    {"user_id": CHILD_IDS[child], "amount": amount, "description": note, "type": "income"}
                ).execute()
                st.success(f"✅ 已成功存入 {amount} 元！")
                st.rerun()

        with tab2:
            edit_child = st.selectbox("選擇小孩", ["Lisa", "Rody"], key="edit_child")
            rows = fetch_transactions(CHILD_IDS[edit_child])
            edit_df = pd.DataFrame(rows)
            if not edit_df.empty:
                real_records = edit_df[edit_df["amount"] != 0]
                for _, row in real_records.iterrows():
                    with st.expander(
                        f"{to_taipei_date(row.get('created_at', ''))} ｜ {row.get('description', '')} ｜ ${row.get('amount', 0)}"
                    ):
                        new_amt = st.number_input(
                            "修改金額", value=int(row.get("amount", 0)), key=f"amt_{row.get('id')}"
                        )
                        new_desc = st.text_input(
                            "修改備註", value=str(row.get("description", "")), key=f"desc_{row.get('id')}"
                        )
                        col1, col2 = st.columns(2)
                        if col1.button("✅ 更新", key=f"upd_{row.get('id')}"):
                            supabase.table("transactions").update(
                                {"amount": new_amt, "description": new_desc}
                            ).eq("id", row.get("id")).execute()
                            st.rerun()
                        if col2.button("❌ 刪除", key=f"del_{row.get('id')}"):
                            supabase.table("transactions").delete().eq("id", row.get("id")).execute()
                            st.rerun()
            else:
                st.info("目前還沒有可修改的紀錄喔！")

        with tab3:
            st.write("在這裡直接換爸爸管理密碼，不用再去 Streamlit 後台改設定。")
            with st.form("change_password_form", clear_on_submit=True):
                current_pw = st.text_input("目前密碼", type="password")
                new_pw = st.text_input("新密碼（至少 6 個字元）", type="password")
                confirm_pw = st.text_input("再輸入一次新密碼", type="password")
                submitted = st.form_submit_button("確認變更密碼", type="primary")
                if submitted:
                    if not check_dad_password(current_pw):
                        st.error("目前密碼不正確喔！")
                    elif len(new_pw) < 6:
                        st.error("新密碼至少要 6 個字元。")
                    elif new_pw != confirm_pw:
                        st.error("兩次輸入的新密碼不一樣，請再確認一次。")
                    elif new_pw == current_pw:
                        st.error("新密碼跟目前密碼一樣，換一個新的吧！")
                    else:
                        try:
                            change_dad_password(new_pw)
                        except Exception:
                            st.error("變更失敗，資料庫沒有回應，請稍後再試一次。")
                        else:
                            st.success("✅ 密碼變更成功！下次進入爸爸管理請用新密碼。")

        with tab4:
            st.write(
                f"目前年息是 **{ANNUAL_RATE_TEXT}**，每月 10 日自動配息一次，"
                f"換算月利率約 **{MONTHLY_RATE * 100:.3f}%**。"
            )
            with st.form("annual_rate_form"):
                new_rate_percent = st.number_input(
                    "年息（%）",
                    min_value=0.0,
                    max_value=100.0,
                    value=round(ANNUAL_RATE * 100, 2),
                    step=0.5,
                    format="%.2f",
                    help="例如填 10 就是年息 10%，每月配息約 0.797%。",
                )
                submitted = st.form_submit_button("確認調整利率", type="primary")
                if submitted:
                    new_rate = new_rate_percent / 100
                    new_monthly = (1 + new_rate) ** (1 / 12) - 1
                    try:
                        set_annual_rate(new_rate)
                    except Exception:
                        st.error("調整失敗，資料庫沒有回應，請稍後再試一次。")
                    else:
                        st.success(
                            f"✅ 年息已調整為 {new_rate_percent:g}%，"
                            f"每月配息利率約 {new_monthly * 100:.3f}%。"
                            "下一次每月配息就會用新利率計算（已配過的月份不會重算）。"
                        )
    elif password != "":
        st.error("密碼錯誤喔！")

# ==================================================================
# 👧👦 小孩查詢
# ==================================================================
else:
    st.title("🐱 Lisa & Rody 雲端銀行")
    st.caption("嬤丸行長陪你存錢、打卡、領獎金 ✨")

    view_child = st.radio(
        "你是誰？", ["👧 Lisa", "👦 Rody"], horizontal=True
    ).split()[-1]
    theme = CHILD_THEME[view_child]
    rows = fetch_transactions(CHILD_IDS[view_child])
    df = pd.DataFrame(rows)

    if df.empty:
        st.info("目前還沒有任何紀錄喔！趕快請爸爸存第一筆錢吧！")
        st.stop()

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0).astype(int)
    df["date"] = df["created_at"].apply(to_taipei_date)
    df["month"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m")
    total = int(df["amount"].sum())

    this_month = tw_today.strftime("%Y-%m")
    month_df = df[df["month"] == this_month]
    month_in = int(month_df[month_df["amount"] > 0]["amount"].sum())
    month_out = int(-month_df[month_df["amount"] < 0]["amount"].sum())

    # --- 存款大卡 ---
    child_mawan_b64 = CHILD_MAWAN_B64.get(view_child, MAWAN_B64)
    mawan_img = (
        f"<img class='mawan' src='data:image/jpeg;base64,{child_mawan_b64}'/>"
        if child_mawan_b64
        else ""
    )
    st.markdown(
        f"""
        <div style="background:{theme['soft']};border:2px solid {theme['accent']};
                    border-radius:999px;padding:8px 18px;margin:6px 0 12px;
                    font-size:20px;font-weight:900;color:{theme['accent']};
                    text-align:center;">
            {theme['label']}
        </div>
        <div class="hero" style="background:{theme['gradient']};
                    box-shadow:0 14px 32px {theme['shadow']};">
            <div class="hero-main">
                <div class="label">{CHILD_EMOJI[view_child]} {view_child} 的總存款</div>
                <div class="amount">${total:,}</div>
                <div class="note">💡 年息 {ANNUAL_RATE_TEXT} 每月自動配息・週一 14:00 自動發放上週打卡獎金</div>
                <span class="pill">📈 本月存入 ${month_in:,}</span>
                <span class="pill">🛍️ 本月支出 ${month_out:,}</span>
            </div>
            {mawan_img}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- 嬤丸行長說 ---
    if total >= 100_000:
        mawan_words = f"哇！{view_child} 的存款突破十萬了，你是嬤丸銀行的大戶喵！🏆"
    elif total >= 50_000:
        mawan_words = f"已經存超過五萬了，離十萬勳章只剩 ${100_000 - total:,}，加油喵！"
    elif total >= 10_000:
        mawan_words = f"存到一萬多囉，嬤丸看好你，繼續打卡存錢喵～"
    elif total >= 1_000:
        mawan_words = f"破千了！每天準時打卡，獎金會自己跑進來喵。"
    else:
        mawan_words = f"嗨 {view_child}，我是行長嬤丸。每天打卡、慢慢存，錢會長大喵～"
    if child_mawan_b64:
        st.markdown(
            "<div class='mawan-say'>"
            f"<img src='data:image/jpeg;base64,{child_mawan_b64}'/>"
            f"<div class='bubble'>🐾 {mawan_words}</div></div>",
            unsafe_allow_html=True,
        )

    # --- 成就勳章（滿 10 萬） ---
    milestones = [
        (1_000, "🥉", "存滿 1 千"),
        (10_000, "🥈", "存滿 1 萬"),
        (50_000, "🥇", "存滿 5 萬"),
        (100_000, "🏆", "存滿 10 萬"),
    ]
    badge_html = ["<div class='badge-row'>"]
    for target, medal, name in milestones:
        cls = "badge" if total >= target else "badge locked"
        badge_html.append(
            f"<div class='{cls}'><div class='medal'>{medal}</div>"
            f"<div class='bname'>{name}</div></div>"
        )
    badge_html.append("</div>")
    if total >= 100_000:
        badge_sub = "🎉 太厲害了！你已經拿到最高榮譽「存滿 10 萬」勳章！"
    else:
        badge_sub = f"離「存滿 10 萬」勳章還差 ${100_000 - total:,}，嬤丸陪你一起衝！"
    st.markdown(
        "<div class='card'><h3>🏅 成就勳章</h3>"
        f"<p class='sub'>{badge_sub}</p>" + "".join(badge_html) + "</div>",
        unsafe_allow_html=True,
    )
    st.progress(min(total / 100_000, 1.0))
    st.caption(f"10 萬目標完成度 {min(total / 100_000, 1.0) * 100:.1f}%")

    # --- 餘額成長圖 ---
    st.markdown(
        "<div class='card'><h3>🌱 我的錢長大了</h3>"
        "<p class='sub'>存款餘額一路成長的樣子，線往上爬就是有在存錢喔！</p></div>",
        unsafe_allow_html=True,
    )
    growth = (
        df[df["amount"] != 0]
        .groupby("date")["amount"]
        .sum()
        .sort_index()
        .cumsum()
        .rename("總存款")
    )
    if len(growth) >= 2:
        st.area_chart(growth, color=theme["accent"])
    else:
        st.caption("再多存幾筆，就能看到餘額成長曲線囉！")

    # --- 本週打卡 ---
    st.markdown(
        "<div class='card'><h3>🎯 本週準時任務打卡</h3>"
        "<p class='sub'>每天準時完成任務可以點亮一個時鐘！集滿 7 天最多領 $100 獎金。</p>",
        unsafe_allow_html=True,
    )
    week_start = tw_today - timedelta(days=tw_today.weekday())
    done_count = 0
    clock_html = ["<div class='clock-row'>"]
    for i in range(7):
        current_day = week_start + timedelta(days=i)
        day_str = current_day.strftime("%Y-%m-%d")
        target_desc = f"🕒 任務打卡 ({day_str})"
        is_completed = any(r.get("description") == target_desc for r in rows)
        if is_completed:
            done_count += 1
        cls = "clock done" if is_completed else ("clock today" if current_day == tw_today else "clock")
        dot = "⏰" if is_completed else "⚪"
        clock_html.append(f"<div class='{cls}'><div class='dot'>{dot}</div>週{WEEKDAYS[i]}</div>")
    clock_html.append("</div>")
    st.markdown("".join(clock_html), unsafe_allow_html=True)
    st.progress(done_count / 7)
    st.caption(f"本週已完成 {done_count} / 7 天・集滿 7 天獎金 $100，現在是 ${REWARD_MAPPING.get(done_count, 0)}")
    today_str = tw_today.strftime("%Y-%m-%d")
    today_desc = f"🕒 任務打卡 ({today_str})"
    if not any(r.get("description") == today_desc for r in rows):
        if st.button("✅ 點我打卡今天的任務", type="primary", use_container_width=True):
            supabase.table("transactions").insert(
                {"user_id": CHILD_IDS[view_child], "amount": 0, "description": today_desc, "type": "income"}
            ).execute()
            st.success("打卡成功！時鐘點亮了 ⏰")
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    # --- 花錢 ---
    st.markdown(
        "<div class='card'><h3>🛍️ 我想花錢</h3><p class='sub'>買東西前先想一想，真的需要嗎？</p>",
        unsafe_allow_html=True,
    )
    with st.form("expense_form", clear_on_submit=True):
        expense_amt = st.number_input("支出金額", min_value=1, step=10)
        expense_note = st.text_input("買了什麼？", placeholder="例如：買文具、買零食")
        submitted = st.form_submit_button("確認支出", type="primary", use_container_width=True)
        if submitted:
            if expense_amt > total:
                st.error("🛑 餘額不足喔！快去達成任務賺錢吧！")
            else:
                supabase.table("transactions").insert(
                    {
                        "user_id": CHILD_IDS[view_child],
                        "amount": -int(expense_amt),
                        "description": f"支出：{expense_note}",
                        "type": "expense",
                    }
                ).execute()
                st.success(f"✅ 已成功紀錄支出 {expense_amt} 元！")
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    # --- 近 6 個月趨勢 ---
    st.markdown(
        "<div class='card'><h3>📊 近 6 個月收支趨勢</h3><p class='sub'>綠色是存入，紅色是花掉的錢。</p>",
        unsafe_allow_html=True,
    )
    trend = (
        df.groupby(["month", df["amount"] > 0])["amount"]
        .sum()
        .unstack(fill_value=0)
        .tail(6)
    )
    trend.columns = ["存入" if bool(c) else "支出" for c in trend.columns]
    if "存入" not in trend.columns:
        trend["存入"] = 0
    if "支出" not in trend.columns:
        trend["支出"] = 0
    trend["支出"] = -trend["支出"]
    st.bar_chart(trend[["存入", "支出"]], color=["#2E9E6B", "#E0655A"])
    st.markdown("</div>", unsafe_allow_html=True)

    # --- 最近紀錄 ---
    st.markdown("<div class='card'><h3>🧾 最近存提紀錄</h3>", unsafe_allow_html=True)
    real = df[df["amount"] != 0].copy()
    if not real.empty:
        real = real.sort_values("created_at", ascending=False)
        real["金額"] = real["amount"].apply(lambda x: f"+${x:,}" if x > 0 else f"-${abs(x):,}")
        display_df = real[["date", "金額", "description"]].rename(
            columns={"date": "日期", "description": "備註"}
        )
        st.dataframe(display_df, use_container_width=True, hide_index=True)
    else:
        st.write("目前還沒有金錢紀錄喔！")
    st.markdown("</div>", unsafe_allow_html=True)

