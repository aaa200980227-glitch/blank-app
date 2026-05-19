import streamlit as st
import requests
import pandas as pd
import pydeck as pdk
import math
import time
import urllib3

# 關閉 SSL 安全警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- 1. 網頁設定 ---
st.set_page_config(page_title="台灣即時地震監控戰情室", layout="wide", page_icon="🌋")

# --- 🔑 密鑰設定區 ---
CWA_API_KEY = "CWA-4897AC6D-3B76-4768-B77C-C3B72093C26D" 
LINE_NOTIFY_TOKEN = "你的_LINE_NOTIFY_TOKEN_貼在這裡" # 有需要再貼，沒貼也不會報錯

# --- 🚀 LINE 通知發送零件 ---
def send_line_message(message):
    """發送即時訊息到 LINE"""
    if not LINE_NOTIFY_TOKEN or LINE_NOTIFY_TOKEN == "你的_LINE_NOTIFY_TOKEN_貼在這裡":
        return 
    url = "https://notify-api.line.me/api/notify"
    headers = {"Authorization": f"Bearer {LINE_NOTIFY_TOKEN}"}
    data = {"message": message}
    try:
        requests.post(url, headers=headers, data=data, timeout=5)
    except Exception as e:
        print(f"LINE 通知發送失敗: {e}")

# --- 📊 數據獲取與警報判斷 ---
@st.cache_data(ttl=10)
def get_earthquake_data():
    url = f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/E-A0015-001?Authorization={CWA_API_KEY}&format=JSON"
    try:
        res = requests.get(url, verify=False, timeout=10)
        if res.status_code == 200:
            data = res.json()
            quakes = []
            eq_list = data['records'].get('Earthquake', data['records'].get('earthquake', []))
            
            for eq in eq_list:
                info = eq['EarthquakeInfo']
                eq_no = eq.get('EarthquakeNo', 0)
                
                # 解析震度：找出全台最大震度是多少
                max_intensity = 0
                intensity_str = "0"
                
                shaking_areas = eq.get('Intensity', {}).get('ShakingArea', [])
                for area in shaking_areas:
                    val_str = area.get('AreaIntensity', '0').replace('級', '')
                    try:
                        val = int(val_str[0]) if val_str else 0
                        if val > max_intensity:
                            max_intensity = val
                            intensity_str = area.get('AreaIntensity', '0')
                    except:
                        pass
                
                # 確保這些欄位一定會被打包進去
                quakes.append({
                    "地震編號": eq_no,
                    "發震時間": info['OriginTime'],
                    "震央地點": info['Epicenter']['Location'],
                    "地震規模": float(info['EarthquakeMagnitude']['MagnitudeValue']),
                    "緯度": float(info['Epicenter']['EpicenterLatitude']),
                    "經度": float(info['Epicenter']['EpicenterLongitude']),
                    "最大震度": intensity_str if max_intensity > 0 else "有感",
                    "最大震度數字": max_intensity
                })
            
            df = pd.DataFrame(quakes)
            
            # LINE 警報觸發邏輯（震度大於等於 4 級）
            if not df.empty:
                latest_eq = df.iloc[0]
                if "last_notified_eq" not in st.session_state:
                    st.session_state.last_notified_eq = None
                
                if latest_eq["地震編號"] != st.session_state.last_notified_eq and latest_eq["最大震度數字"] >= 4:
                    alert_msg = (
                        f"\n🚨【國家級地震警報模擬】🚨\n"
                        f"剛剛發生顯著有感地震！\n"
                        f"⏰ 發震時間：{latest_eq['發震時間']}\n"
                        f"📍 震央地點：{latest_eq['震央地點']}\n"
                        f"💥 地震規模：M {latest_eq['地震規模']:.1f}\n"
                        f"🔥 全台最大震度：{latest_eq['最大震度']}\n"
                        f"⚠️ 請注意自身安全，注意餘震！"
                    )
                    send_line_message(alert_msg)
                    st.session_state.last_notified_eq = latest_eq["地震編號"]
                    
            return df
        else:
            return pd.DataFrame()
    except Exception as e:
        return pd.DataFrame()

# --- 🎨 頁面渲染零件（包含點擊聯動） ---
# 在畫面上塞一顆真正的網頁 CSS 呼吸燈
st.markdown("""
<style>
@keyframes pulse {
  0% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(255, 75, 75, 0.7); }
  70% { transform: scale(1); box-shadow: 0 0 0 10px rgba(255, 75, 75, 0); }
  100% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(255, 75, 75, 0); }
}
.pulsing-red-dot {
  background: #FF4B4B;
  border-radius: 50%;
  margin: 10px;
  height: 20px;
  width: 20px;
  box-shadow: 0 0 0 0 rgba(255, 75, 75, 1);
  animation: pulse 1.5s infinite;
  display: inline-block;
  vertical-align: middle;
}
</style>
<p><span class="pulsing-red-dot"></span> <b style="color:#FF4B4B; vertical-align:middle;">系統即時連線監控中 </b></p>
""", unsafe_allow_html=True)
@st.fragment(run_every=10)
def render_earthquake_dashboard():
    df_eq = get_earthquake_data()
    
    if not df_eq.empty:
        latest_eq = df_eq.iloc[0]
        m1, m2, m3 = st.columns(3)
        m1.metric("🚨 最近發震時間", latest_eq["發震時間"])
        m2.metric("💥 最大地震規模", f"M {latest_eq['地震規模']:.1f}")
        m3.metric("📌 最大震度 / 地點", f"{latest_eq['最大震度']} ({latest_eq['震央地點']})")
        
        st.divider()
        
        # 左右佈局
        col_list, col_map = st.columns([4, 5])
        
        selected_layer = []
        view_state = pdk.ViewState(latitude=23.7, longitude=121.0, zoom=7, pitch=35)
        
        with col_list:
            st.subheader("📋 最新地震歷史報告 (點選單列可在地圖追蹤)")
            
            event = st.dataframe(
                df_eq[["發震時間", "地震規模", "最大震度", "震央地點"]].head(10), 
                use_container_width=True, 
                height=450,
                on_select="rerun",
                selection_mode="single-row"
            )
            
            # 偵測表格點擊事件
            if event and event.get("selection", {}).get("rows"):
                selected_row_idx = event["selection"]["rows"][0]
                selected_eq = df_eq.iloc[selected_row_idx]
                
                st.success(f"🎯 已鎖定：{selected_eq['發震時間']} 震央")
                
                df_selected = pd.DataFrame([selected_eq])
                
                # 建立金黃色高亮追蹤圈圈
                selected_layer = [
                    pdk.Layer(
                        'ScatterplotLayer',
                        data=df_selected,
                        get_position='[經度, 緯度]',
                        get_fill_color='[255, 215, 0, 180]', 
                        get_radius='地震規模 * 4000',        
                        get_line_color='[255, 255, 255, 255]',
                        get_line_width=400,
                        stroked=True
                    )
                ]
                
                # 鏡頭自動飛過去
                view_state = pdk.ViewState(
                    latitude=selected_eq["緯度"], 
                    longitude=selected_eq["經度"], 
                    zoom=9, 
                    pitch=45
                )
        
        with col_map:
            st.subheader("🗺️ 全台震央即時分佈圖")
            t = time.time()
            halo_pulse = 1.0 + 0.2 * math.sin(t * 2) 
            
            # 🗺️ 全台震央即時分佈圖（多層漸層震波擬真效果）
            base_layers = [
    # 1. 最外圈：震波擴散氣暈（半徑最大，顏色極淡，用來模擬震波範圍）
        pdk.Layer(
        'ScatterplotLayer',
        data=df_eq,
        get_position='[經度, 緯度]',
        get_fill_color='[255, 75, 75, 30]', # 透明度只有 30，非常淡
        get_radius='地震規模 * 4000',        # 範圍拉大
    ),
    # 2. 中間圈：能量釋放範圍（半徑中等，透明度適中）
    pdk.Layer(
        'ScatterplotLayer',
        data=df_eq,
        get_position='[經度, 緯度]',
        get_fill_color='[255, 75, 75, 90]', # 透明度 90
        get_radius='地震規模 * 2500',
    ),
    # 3. 最內圈：實心震央核心（半徑最小，顏色最深，加白色外框）
    pdk.Layer(
        'ScatterplotLayer',
        data=df_eq,
        get_position='[經度, 緯度]',
        get_fill_color='[220, 50, 50, 220]', # 幾乎不透明，深紅色
        get_radius='地震規模 * 1000',
        get_line_color='[255, 255, 255, 200]', 
        get_line_width=200,
        stroked=True,
        pickable=True
    )
]
            
            st.pydeck_chart(pdk.Deck(
                map_style=None, map_provider="carto",
                initial_view_state=view_state, 
                layers=base_layers + selected_layer,
                tooltip={"text": "時間: {發震時間}\n地點: {震央地點}\n規模: M {地震規模}\n最大震度: {最大震度}"}
            ))
    else:
        st.warning("⚠️ 地震數據加載中...")

# --- 主程式 UI ---
def main():
    st.title("🛡️ 台灣災害整合即時監控戰情室")
    
    with st.sidebar:
        st.header("⚙️ 系統設置")
        st.success("✅ 已取得目前定位：台中市")
        st.info("📍 目前監控位置：台中市龍井區")
        
        st.divider()
        if st.button("🔄 手動強制清除快取並重新整理"):
            st.cache_data.clear()
            st.rerun()

    tab1, tab2 = st.tabs(["🌋 地震即時監控", "🌀 其他氣象情報"])
    with tab1: render_earthquake_dashboard()
    with tab2: st.info("🌀 氣象情報與其他監測功能規劃開發中...")

if __name__ == "__main__":
    main()
