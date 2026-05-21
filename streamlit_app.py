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
LINE_NOTIFY_TOKEN = "你的_LINE_NOTIFY_TOKEN_貼在這裡" 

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
                
                # 額外解析縣市名稱以供統計圖表使用
                loc_name = info['Epicenter']['Location']
                county = "其他"
                for c in ["花蓮縣", "宜蘭縣", "台東縣", "彰化縣", "南投縣", "台中市", "高雄市", "嘉義縣", "新竹縣", "苗栗縣", "屏東縣", "台南市", "桃園市", "新北市", "台北市", "基隆市"]:
                    if c in loc_name or c[:2] in loc_name:
                        county = c
                        break
                if "台灣東部海域" in loc_name or "東部海域" in loc_name:
                    county = "東部海域"
                elif "臺灣海峽" in loc_name:
                    county = "臺灣海峽"

                quakes.append({
                    "地震編號": eq_no,
                    "發震時間": info['OriginTime'],
                    "震央地點": loc_name,
                    "縣市分區": county,
                    "地震規模": float(info['EarthquakeMagnitude']['MagnitudeValue']),
                    "緯度": float(info['Epicenter']['EpicenterLatitude']),
                    "經度": float(info['Epicenter']['EpicenterLongitude']),
                    "最大震度": intensity_str if max_intensity > 0 else "有感",
                    "最大震度數字": max_intensity
                })
            return pd.DataFrame(quakes)
        return pd.DataFrame()
    except:
        return pd.DataFrame()

# --- 🎨 頁面頂部即時連線燈 ---
st.markdown("""
<style>
@keyframes pulse {
  0% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(255, 75, 75, 0.7); }
  70% { transform: scale(1); box-shadow: 0 0 0 10px rgba(255, 75, 75, 0); }
  100% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(255, 75, 75, 0); }
}
.pulsing-red-dot {
  background: #FF4B4B; border-radius: 50%; margin: 10px; height: 20px; width: 20px;
  box-shadow: 0 0 0 0 rgba(255, 75, 75, 1); animation: pulse 1.5s infinite;
  display: inline-block; vertical-align: middle;
}
</style>
<p><span class="pulsing-red-dot"></span> <b style="color:#FF4B4B; vertical-align:middle;">戰情室系統即時連線中 </b></p>
""", unsafe_allow_html=True)

# --- 地震戰情室看板渲染 ---
def render_earthquake_dashboard(min_mag_filter):
    # 獲取原始數據
    df_raw = get_earthquake_data()
    
    if not df_raw.empty:
        # 套用歷史過濾器
        df_eq = df_raw[df_raw["地震規模"] >= min_mag_filter].reset_index(drop=True)
        
        # 顯示頂部大指標
        latest_eq = df_raw.iloc[0]
        m1, m2, m3 = st.columns(3)
        m2.metric("💥 最新發震規模", f"M {latest_eq['地震規模']:.1f}")
        m1.metric("🚨 最近發震時間", latest_eq["發震時間"])
        m3.metric("📌 最大震度 / 地點", f"{latest_eq['最大震度']} ({latest_eq['震央地點']})")
        
        st.divider()
        
        if df_eq.empty:
            st.warning(f"💡 目前沒有芮氏規模大於 M {min_mag_filter} 的地震紀錄，請調低左側篩選滑桿。")
            return

        col_list, col_map = st.columns([4, 5])
        selected_layer = []
        view_state = pdk.ViewState(latitude=23.7, longitude=121.0, zoom=7, pitch=35)
        
        with col_list:
            st.subheader(f"📋 地震報告列表 (目前顯示規模 ≥ {min_mag_filter})")
            
            df_key = f"eq_df_v_{st.session_state.df_reset_version}"
            
            event = st.dataframe(
                df_eq[["發震時間", "地震規模", "最大震度", "震央地點"]].head(10), 
                use_container_width=True, 
                height=400,
                on_select="rerun",
                selection_mode="single-row",
                key=df_key
            )
            
            rows = []
            if event is not None and hasattr(event, "selection"):
                if "rows" in event.selection:
                    rows = event.selection["rows"]
            elif isinstance(event, dict) and "selection" in event:
                if "rows" in event["selection"]:
                    rows = event["selection"]["rows"]

            if rows:
                selected_row_idx = rows[0]
                current_selected_data = df_eq.head(10).iloc[selected_row_idx]
                
                if st.session_state.get('latest_eq') is None or not st.session_state.latest_eq.equals(current_selected_data):
                    st.session_state.latest_eq = current_selected_data
                    st.session_state.windy_ready = False
                    st.rerun()
            else:
                if st.session_state.latest_eq is not None:
                    st.session_state.latest_eq = None
                    st.session_state.windy_ready = False
                    st.rerun()
            
            if st.session_state.get('latest_eq') is not None:
                active_eq = st.session_state.latest_eq
                st.success(f"🎯 已鎖定震央：{active_eq['震央地點']} (可隨時切換至 Tab 2 觀測)")
                
                df_selected = pd.DataFrame([active_eq])
                selected_layer = [
                    pdk.Layer(
                        'ScatterplotLayer', data=df_selected, get_position='[經度, 緯度]',
                        get_fill_color='[255, 215, 0, 180]', get_radius='地震規模 * 4000',        
                        get_line_color='[255, 255, 255, 255]', get_line_width=400, stroked=True
                    )
                ]
                view_state = pdk.ViewState(
                    latitude=active_eq["緯度"], longitude=active_eq["經度"], zoom=9, pitch=45
                )
        
        with col_map:
            st.subheader("🗺️ 震央分佈可視化 (連動篩選)")
            base_layers = [
                pdk.Layer('ScatterplotLayer', data=df_eq, get_position='[經度, 緯度]', get_fill_color='[255, 75, 75, 30]', get_radius='地震規模 * 4000'),
                pdk.Layer('ScatterplotLayer', data=df_eq, get_position='[經度, 緯度]', get_fill_color='[255, 75, 75, 90]', get_radius='地震規模 * 2500'),
                pdk.Layer('ScatterplotLayer', data=df_eq, get_position='[經度, 緯度]', get_fill_color='[220, 50, 50, 220]', get_radius='地震規模 * 1000', get_line_color='[255, 255, 255, 200]', get_line_width=200, stroked=True, pickable=True)
            ]
            st.pydeck_chart(pdk.Deck(
                map_style=None, map_provider="carto", initial_view_state=view_state, 
                layers=base_layers + selected_layer,
                tooltip={"text": "時間: {發震時間}\n地點: {震央地點}\n規模: M {地震規模}"}
            ))

        # --- 📊 統計圖表數據分佈區 (2.0 版視覺優化) ---
        st.divider()
        st.subheader("📊 戰情室大數據分析：震央熱區與規模走勢")
        
        chart_col1, chart_col2 = st.columns(2)
        
        with chart_col1:
            st.markdown("**📍 各分區縣市地震頻率排行 (橫式視覺)**")
            county_counts = df_eq["縣市分區"].value_counts().reset_index()
            county_counts.columns = ["縣市分區", "發生次數"]
            
            # ✨ 關鍵調整 1：將表格索引設為「發生次數」，就能畫出橫式的條形圖，地名自然變成橫寫！
            st.bar_chart(county_counts.set_index("縣市分區"), horizontal=True, color="#FF4B4B")
            
        with chart_col2:
            st.markdown("**💥 近期地震規模波動走勢圖 (精簡時間軸)**")
            df_trend = df_eq.head(12)[["發震時間", "地震規模"]].copy()
            
            # ✨ 關鍵調整 2：把 2026-05-20 20:25:35 簡化成 05-20 20:25，字縮短了時間軸就會橫式躺平！
            try:
                df_trend["簡化時間"] = df_trend["發震時間"].apply(lambda x: x[5:16] if len(x) >= 16 else x)
            except:
                df_trend["簡化時間"] = df_trend["發震時間"]
                
            # 翻轉數據讓時間由舊到新
            df_trend = df_trend.iloc[::-1].reset_index(drop=True)
            st.line_chart(df_trend.set_index("簡化時間")[["地震規模"]], color="#2b83ba")
            
    else:
        st.warning("⚠️ 地震數據加載中...")

# --- 主程式生命週期 ---
def main():
    if 'latest_eq' not in st.session_state:
        st.session_state.latest_eq = None
    if 'windy_ready' not in st.session_state:
        st.session_state.windy_ready = False
    if 'df_reset_version' not in st.session_state:
        st.session_state.df_reset_version = 0

    with st.sidebar:
        st.header("⚙️ 戰情室系統控制")
        st.success("✅ 已取得目前定位：台中市")
        st.info("📍 目前監控位置：台中市龍井區")
        
        st.divider()
        # 🚨 高級過濾器 UI 元件（核心升級 1）
        st.subheader("🔍 歷史地震進階過濾")
        min_magnitude = st.slider(
            "請選擇允許顯示的最低地震規模 (M)：",
            min_value=3.0,
            max_value=7.5,
            value=3.5,
            step=0.1
        )
        
        st.divider()
        if st.button("🔄 手動強制清除快取並重新整理", use_container_width=True):
            st.cache_data.clear()
            st.session_state.latest_eq = None
            st.session_state.df_reset_version += 1
            st.session_state.windy_ready = False
            st.rerun()

    # 雙 Tab 佈局
    tab1, tab2 = st.tabs(["🌋 地震即時監控", "🌀 其他氣象情報"])
    
    with tab1: 
        render_earthquake_dashboard(min_magnitude)
        
    with tab2:
        st.subheader("🌀 Windy 跨界連動與自訂天氣搜尋")
        
        if 'search_lat' not in st.session_state:
            st.session_state.search_lat = None
        if 'search_lon' not in st.session_state:
            st.session_state.search_lon = None
        if 'search_name' not in st.session_state:
            st.session_state.search_name = ""

        if st.session_state.get('latest_eq') is not None:
            eq = st.session_state.latest_eq
            st.warning(f"🔗 當前捕捉到連動震央：{eq['震央地點']} (M {eq['地震規模']})")
            
            target_lat = eq.get('緯度', 23.7)
            target_lon = eq.get('經度', 121.0)
            target_zoom = 10    
            
            if st.button("🌐 結束連動，回到自由觀測模式", type="secondary"):
                st.session_state.latest_eq = None
                st.session_state.df_reset_version += 1  
                st.session_state.windy_ready = True     
                st.rerun()
        else:
            search_col, preset_col = st.columns([6, 4])
            
            with search_col:
                search_input = st.text_input("🔍 輸入想查詢的地名或地址（例如：花蓮、京都、墾丁）：", value=st.session_state.search_name)
                
                if st.button("🚀 搜尋位置", use_container_width=True):
                    if search_input.strip():
                        with st.spinner("🔍 正在地球儀上尋找該位置..."):
                            try:
                                geo_url = f"https://nominatim.openstreetmap.org/search?q={search_input}&format=json&limit=1"
                                headers = {'User-Agent': 'Streamlit_Earthquake_Dashboard_App'}
                                geo_res = requests.get(geo_url, headers=headers, timeout=5)
                                
                                if geo_res.status_code == 200 and geo_res.json():
                                    geo_data = geo_res.json()[0]
                                    st.session_state.search_lat = float(geo_data['lat'])
                                    st.session_state.search_lon = float(geo_data['lon'])
                                    st.session_state.search_name = search_input
                                    
                                    st.session_state.windy_ready = True 
                                    st.success(f"📍 成功找到【{geo_data['display_name'].split(',')[0]}】！")
                                    st.rerun()
                                else:
                                    st.error("❌ 找不到這個地方，請試試看更具體的名稱。")
                            except Exception as e:
                                st.error(f"搜尋伺服器繁忙，請稍後再試：{e}")
                    else:
                        st.warning("⚠️ 請先輸入地名再點擊搜尋！")

            with preset_col:
                location_presets = {
                    "全台灣": {"lat": 23.7, "lon": 121.0, "zoom": 7},
                    "北部地區 (台北/基隆)": {"lat": 25.0, "lon": 121.5, "zoom": 9},
                    "中部地區 (台中/彰化)": {"lat": 24.2, "lon": 120.6, "zoom": 9},
                    "南部地區 (高雄/台南)": {"lat": 22.7, "lon": 120.3, "zoom": 9},
                    "東部地區 (花蓮/台東)": {"lat": 23.7, "lon": 121.4, "zoom": 9}
                }
                selected_loc = st.selectbox("📍 快速切換觀測預設地區：", list(location_presets.keys()))
                
                if st.checkbox("重置為預設地區", value=False) or (st.session_state.search_lat is None):
                    st.session_state.search_lat = None
                    st.session_state.search_lon = None
                    st.session_state.search_name = ""

            if st.session_state.search_lat is not None:
                target_lat = st.session_state.search_lat
                target_lon = st.session_state.search_lon
                target_zoom = 10
                st.info(f"🎯 目前地圖觀測焦點：自訂搜尋的【{st.session_state.search_name}】")
            else:
                target_lat = location_presets[selected_loc]['lat']
                target_lon = location_presets[selected_loc]['lon']
                target_zoom = location_presets[selected_loc]['zoom']

        st.divider()

        if not st.session_state.windy_ready:
            st.info("💡 偵測到跨分頁地震連動。為了防止瀏覽器死鎖，請點擊下方按鈕載入新震央地圖：")
            if st.button("⚡ 點擊載入 / 刷新即時 Windy 氣象地圖", type="primary", use_container_width=True):
                st.session_state.windy_ready = True
                st.rerun()
        
        if st.session_state.windy_ready:
            windy_url = f"https://embed.windy.com/embed2.html?lat={target_lat}&lon={target_lon}&zoom={target_zoom}&level=surface&overlay=wind&menu=&message=true&marker=true&calendar=&pressure=&type=map&location=coordinates&detail=&detailLat={target_lat}&detailLon={target_lon}&metricWind=default&metricTemp=default&radarRange=-1"
            st.components.v1.iframe(windy_url, height=650)

if __name__ == "__main__":
    main()
