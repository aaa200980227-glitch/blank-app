import streamlit as st
import requests
import pandas as pd
import pydeck as pdk
import math
import time
import urllib3

# 關閉 SSL 安全警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- 1. 基礎網頁設定 ---
st.set_page_config(page_title="台灣即時地震監控戰情室", layout="wide", page_icon="🌋")

# 氣象署 API 授權碼
CWA_API_KEY = "CWA-4897AC6D-3B76-4768-B77C-C3B72093C26D" 

# --- 2. 數據獲取零件 ---
@st.cache_data(ttl=10)  # 地震數據快取 10 秒即可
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
                quakes.append({
                    "發震時間": info['OriginTime'],
                    "震央地點": info['Epicenter']['Location'],
                    "地震規模": float(info['EarthquakeMagnitude']['MagnitudeValue']),
                    "緯度": float(info['Epicenter']['EpicenterLatitude']),
                    "經度": float(info['Epicenter']['EpicenterLongitude']),
                })
            return pd.DataFrame(quakes)
        else:
            return pd.DataFrame()
    except Exception as e:
        return pd.DataFrame()

# --- 3. 定時刷新與渲染組件 (使用內建 Fragment 科技) ---
@st.fragment(run_every=10)  # 每 10 秒自動局部重新整理，保持最新狀態且不鎖 IP
def render_earthquake_dashboard():
    df_eq = get_earthquake_data()
    
    if not df_eq.empty:
        # 建立大字報儀表板 (Metrics)
        latest_eq = df_eq.iloc[0]
        m1, m2, m3 = st.columns(3)
        m1.metric("🚨 最近發震時間", latest_eq["發震時間"])
        m2.metric("💥 最大地震規模", f"M {latest_eq['地震規模']:.1f}")
        m3.metric("📍 震央位置", latest_eq["震央地點"])
        
        st.divider()
        
        # 左右佈局：左邊表格、右邊地圖
        col_list, col_map = st.columns([1, 2])
        
        with col_list:
            st.subheader("📋 最新地震歷史報告")
            st.dataframe(
                df_eq[["發震時間", "地震規模", "震央地點"]].head(10), 
                use_container_width=True, 
                height=450
            )
        
        with col_map:
            st.subheader("🗺️ 全台震央即時分佈圖")
            # 動態呼吸燈效果
            t = time.time()
            halo_pulse = 1.0 + 0.2 * math.sin(t * 2) 
            
            st.pydeck_chart(pdk.Deck(
                map_style=None, map_provider="carto",
                initial_view_state=pdk.ViewState(latitude=23.7, longitude=121.0, zoom=7, pitch=35),
                layers=[
                    # 外圈動態脈衝擴散紅暈
                    pdk.Layer(
                        'ScatterplotLayer', 
                        data=df_eq, 
                        get_position='[經度, 緯度]',
                        get_fill_color='[255, 75, 75, 50]', 
                        get_radius=f'地震規模 * 2800 * {halo_pulse}'
                    ),
                    # 內圈實心核心點
                    pdk.Layer(
                        'ScatterplotLayer', 
                        data=df_eq, 
                        get_position='[經度, 緯度]',
                        get_fill_color='[220, 50, 50, 200]', 
                        get_radius='地震規模 * 1200',
                        get_line_color='[255, 255, 255, 180]', 
                        get_line_width=300, 
                        stroked=True, 
                        pickable=True
                    )
                ],
                tooltip={"text": "時間: {發震時間}\n地點: {震央地點}\n規模: M {地震規模}"}
            ))
    else:
        st.warning("⚠️ 地震數據加載中，或氣象署伺服器連線異常...")

# --- 4. 主程式 UI ---
def main():
    st.title("🛡️ 台灣災害整合即時監控戰情室")
    
    with st.sidebar:
        st.header("⚙️ 系統設置")
        st.success("✅ 已取得目前定位：台中市")
        st.info("📍 目前監控位置：台中市龍井區")
        st.caption("🔄 系統每 10 秒會自動局部重新整理地震數據")
        
        st.divider()
        if st.button("🔄 手動強制重新整理"):
            st.cache_data.clear()
            st.rerun()

    tab1, tab2 = st.tabs(["🌋 地震即時監控", "🌀 其他氣象情報"])

    with tab1:
        render_earthquake_dashboard()

    with tab2:
        st.info("🌀 氣象情報與其他監測功能規劃開發中...")

if __name__ == "__main__":
    main()
