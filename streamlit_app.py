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
            
            # ⚡ 完美對齊、防呆拼字並強迫全域重新整理的版本
            if event and event.get("selection", {}).get("rows"):
                selected_row_idx = event["selection"]["rows"][0]
                current_selected_data = df_eq.head(10).iloc[selected_row_idx]
                
                # 檢查是否需要更新全域狀態並觸發整頁重整
                if 'latest_eq' not in st.session_state or st.session_state.latest_eq is None or not st.session_state.latest_eq.equals(current_selected_data):
                    st.session_state.latest_eq = current_selected_data
                    st.rerun()  # 💥 破除 fragment 結界，通知外面的大戰情室進行切換
            
            # 偵測表格點擊事件 (本地圖專用高亮圈圈與視角切換)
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
                # 1. 最外圈：震波擴散氣暈
                pdk.Layer(
                    'ScatterplotLayer',
                    data=df_eq,
                    get_position='[經度, 緯度]',
                    get_fill_color='[255, 75, 75, 30]', 
                    get_radius='地震規模 * 4000',        
                ),
                # 2. 中間圈：能量釋放範圍
                pdk.Layer(
                    'ScatterplotLayer',
                    data=df_eq,
                    get_position='[經度, 緯度]',
                    get_fill_color='[255, 75, 75, 90]', 
                    get_radius='地震規模 * 2500',
                ),
                # 3. 最內圈：實心震央核心
                pdk.Layer(
                    'ScatterplotLayer',
                    data=df_eq,
                    get_position='[經度, 緯度]',
                    get_fill_color='[220, 50, 50, 220]', 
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
    # 💡 在開機第一秒就建立全域變數空間，確保任何狀態讀取都不會 NameError
    if 'latest_eq' not in st.session_state:
        st.session_state.latest_eq = None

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
    
    with tab1: 
        render_earthquake_dashboard()
        
    with tab2:
        st.subheader("🌀 Windy 跨界連動：震央氣象監控")
        
        # 1. 檢查是否處於「震央連動狀態」
        if 'latest_eq' in st.session_state and st.session_state.latest_eq is not None:
            eq = st.session_state.latest_eq
            st.success(f"🎯 成功連動震央位置：{eq['震央地點']} (M {eq['地震規模']})")
            
            target_lat = eq.get('緯度', eq.get('latitude', 23.7))
            target_lon = eq.get('經度', eq.get('longitude', 121.0))
            target_zoom = 10    
            
            # 🌐 結束連動按鈕，強制刷新網頁重回一般狀態
            if st.button("🌐 結束連動，回到全台氣象概覽"):
                st.session_state.latest_eq = None
                st.rerun()
                
        # 2. 如果沒有連動，則顯示一般下拉選單模式
        else:
            st.write("請選擇地區，或回到 [地震即時監控] 分頁點擊歷史紀錄進行連動觀測：")
            location_presets = {
                "全台灣": {"lat": 23.7, "lon": 121.0, "zoom": 7},
                "北部地區 (台北/基隆)": {"lat": 25.0, "lon": 121.5, "zoom": 9},
                "中部地區 (台中/彰化)": {"lat": 24.2, "lon": 120.6, "zoom": 9},
                "南部地區 (高雄/台南)": {"lat": 22.7, "lon": 120.3, "zoom": 9},
                "東部地區 (花蓮/台東)": {"lat": 23.7, "lon": 121.4, "zoom": 9}
            }
            selected_loc = st.selectbox("📍 切換觀測地區：", list(location_presets.keys()))
            target_lat = location_presets[selected_loc]['lat']
            target_lon = location_presets[selected_loc]['lon']
            target_zoom = location_presets[selected_loc]['zoom']

        # 3. 生成動態 Windy 網址
        windy_url = f"https://embed.windy.com/embed2.html?lat={target_lat}&lon={target_lon}&zoom={target_zoom}&level=surface&overlay=wind&menu=&message=true&marker=true&calendar=&pressure=&type=map&location=coordinates&detail=&detailLat={target_lat}&detailLon={target_lon}&metricWind=default&metricTemp=default&radarRange=-1"
        
        # 4. 渲染地圖
        st.components.v1.iframe(windy_url, height=650)

if __name__ == "__main__":
    main()
