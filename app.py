# app.py
import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from io import BytesIO

# =====================
# HARD-CODED API KEY (yours)
# =====================
API_KEY = "Bk9KASlQCuH8cokAcwAxksTcgx8qA5HRX5j4X95W".strip()
BASE_URL = "https://developer.nrel.gov/api/pvwatts/v8.json"

st.set_page_config(
    page_title="Solar Analytics – Energy Estimate Dashboard",
    layout="wide",
    initial_sidebar_state="expanded",
    page_icon="☀️",
)

# ---------- utilities ----------
def to_float(x, default=None):
    try:
        return float(x)
    except Exception:
        return default

def to_int(x, default=None):
    try:
        return int(x)
    except Exception:
        return default

def fmt(x, pattern="{:.1f}"):
    try:
        return pattern.format(float(x))
    except Exception:
        return str(x)

def list_to_df(label, arr):
    return pd.DataFrame({
        "month": ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],
        label: arr
    })

def create_monthly_chart(df):
    """Interactive (zoomable) monthly chart."""
    ycol = df.columns[1]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["month"], y=df[ycol],
        marker=dict(color=df[ycol], colorscale="Viridis", showscale=True, colorbar=dict(title="kWh")),
        hovertemplate="<b>%{x}</b><br>Energy: %{y:.1f} kWh<extra></extra>",
        name="Monthly Energy Output",
    ))
    fig.update_layout(
        title={"text": "Monthly Energy Production", "x": 0.5},
        xaxis_title="Month", yaxis_title="Energy Output (kWh)",
        height=420, margin=dict(l=50, r=50, t=60, b=40),
    )
    return fig

def call_pvwatts(params):
    r = requests.get(BASE_URL, params=params, timeout=60)
    if r.status_code >= 400:
        st.error(f"HTTP {r.status_code} error from PVWatts")
        try:
            st.code(r.text, language="json")
        except Exception:
            st.write(r.text)
        r.raise_for_status()
    return r.json()

def df_download_button(df: pd.DataFrame, filename: str, label: str):
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=label,
        data=csv_bytes,
        file_name=filename,
        mime="text/csv",
        use_container_width=True
    )

# ---------- header ----------
st.markdown("""
<div style="padding:1.25rem;border-radius:12px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;margin-bottom:1rem">
  <h2 style="margin:0">☀️ Solar Analytics Dashboard</h2>
  <p style="margin:.25rem 0 0 0">Professional Solar Energy Estimation & Analysis</p>
</div>
""", unsafe_allow_html=True)

# ---------- session-state defaults & safe updates ----------
if "losses_input" not in st.session_state:
    st.session_state["losses_input"] = 14.08  # default

# Apply calculator update BEFORE building the widget
if "__pending_losses_value" in st.session_state:
    st.session_state["losses_input"] = st.session_state.pop("__pending_losses_value")

# ---------- sidebar ----------
with st.sidebar:
    st.markdown("### 📍 Location")
    c1, c2 = st.columns(2)
    with c1:
        lat = st.number_input("Latitude", value=28.6139, min_value=-90.0, max_value=90.0, step=0.0001, format="%.6f")
    with c2:
        lon = st.number_input("Longitude", value=77.2090, min_value=-180.0, max_value=180.0, step=0.0001, format="%.6f")

    st.markdown("---")
    st.markdown("### 🔧 System")
    system_capacity = st.number_input("System capacity (kW)", value=4.0, min_value=0.05, max_value=500000.0, step=0.1)
    module_type = st.selectbox(
        "Module type", options=[("Standard",0),("Premium",1),("Thin film",2)],
        format_func=lambda x: x[0]
    )[1]
    array_type = st.selectbox(
        "Array type", options=[("Fixed - Open Rack",0),("Fixed - Roof Mounted",1),
                               ("1-Axis",2),("1-Axis Backtracking",3),("2-Axis",4)],
        format_func=lambda x: x[0]
    )[1]
    c3, c4 = st.columns(2)
    with c3:
        tilt = st.number_input("Tilt (deg)", value=20.0, min_value=0.0, max_value=90.0, step=0.5)
    with c4:
        azimuth = st.number_input("Azimuth (deg)", value=180.0, min_value=0.0, max_value=359.9, step=1.0)

    losses = st.number_input(
        "Losses (%)",
        key="losses_input",
        min_value=-5.0, max_value=99.0, step=0.01,
        help="Overall system losses. Use the Loss calculator to compute this.",
    )

    # ---- Loss Calculator ----
    with st.popover("🧮 Loss calculator"):
        st.write("Enter component losses (%) and click **Apply to Losses**.")
        colA, colB = st.columns(2)
        with colA:
            lc_soiling = st.number_input("Soiling (%)", value=2.0, step=0.1)
            lc_shading = st.number_input("Shading (%)", value=3.0, step=0.1)
            lc_snow = st.number_input("Snow (%)", value=0.0, step=0.1)
            lc_mismatch = st.number_input("Mismatch (%)", value=2.0, step=0.1)
            lc_wiring = st.number_input("Wiring (%)", value=2.0, step=0.1)
        with colB:
            lc_connections = st.number_input("Connections (%)", value=0.5, step=0.1)
            lc_lid = st.number_input("Light-Induced Degradation (%)", value=1.5, step=0.1)
            lc_nameplate = st.number_input("Nameplate Rating (%)", value=1.0, step=0.1)
            lc_age = st.number_input("Age (%)", value=0.0, step=0.1)
            lc_availability = st.number_input("Availability (%)", value=3.0, step=0.1)

        lc_total = lc_soiling + lc_shading + lc_snow + lc_mismatch + lc_wiring + lc_connections + lc_lid + lc_nameplate + lc_age + lc_availability
        st.metric("Estimated System Losses", f"{lc_total:.2f}%")

        def _apply_losses():
            st.session_state["__pending_losses_value"] = round(lc_total, 2)
        st.button("Apply to Losses", on_click=_apply_losses)
        if "__pending_losses_value" in st.session_state:
            st.rerun()

    st.markdown("---")
    st.markdown("### 🧠 Advanced (v8)")
    dc_ac_ratio = st.number_input("DC/AC ratio", value=1.20, min_value=0.01, step=0.01)
    gcr = st.number_input("Ground coverage ratio (GCR)", value=0.40, min_value=0.01, max_value=0.99, step=0.01)
    inv_eff = st.number_input("Inverter efficiency (%)", value=96.0, min_value=90.0, max_value=99.5, step=0.1)
    bifaciality = st.number_input("Bifaciality (0–1)", value=0.0, min_value=0.0, max_value=1.0, step=0.01)
    use_wf_albedo = st.selectbox("Use weather-file albedo", options=[("No",0),("Yes",1)], index=0)[1]
    albedo = st.text_input("Albedo (optional; single value or 12 monthly '|' values)", value="")
    timeframe = st.selectbox("Timeframe", options=["monthly","hourly"], index=0)

    st.markdown("---")
    run = st.button("🚀 Run Solar Analysis", type="primary", use_container_width=True)

# ---------- params (typed) ----------
def build_params():
    p = {
        "api_key": API_KEY,
        "lat": to_float(lat),
        "lon": to_float(lon),
        "system_capacity": to_float(system_capacity),
        "module_type": to_int(module_type),
        "array_type": to_int(array_type),
        "tilt": to_float(tilt),
        "azimuth": to_float(azimuth),
        "losses": to_float(st.session_state["losses_input"]),
        "dataset": "nsrdb",
        "radius": 0,
        "timeframe": timeframe,
        "dc_ac_ratio": to_float(dc_ac_ratio),
        "gcr": to_float(gcr),
        "inv_eff": to_float(inv_eff),
    }
    if to_float(bifaciality, None) not in (None, 0.0):
        p["bifaciality"] = to_float(bifaciality)
    if use_wf_albedo == 1:
        p["use_wf_albedo"] = 1
    if albedo.strip():
        try:
            if "|" in albedo:
                p["albedo"] = "|".join(str(to_float(v.strip())) for v in albedo.split("|"))
            else:
                p["albedo"] = to_float(albedo.strip())
        except Exception:
            st.warning("Albedo value(s) could not be parsed; ignoring.")
    return p

# ---------- run ----------
if run:
    with st.spinner("Running Solar Analysis…"):
        try:
            params = build_params()
            resp = call_pvwatts(params)
            if resp.get("errors"):
                st.error(resp["errors"])
                st.stop()

            outputs = resp.get("outputs", {})
            inputs  = resp.get("inputs", {})

            # KPIs
            st.markdown("## 📊 Key Performance Metrics")
            c1, c2, c3, c4 = st.columns(4)
            if "ac_annual" in outputs:
                c1.metric("Annual Energy (kWh)", fmt(outputs["ac_annual"], "{:.0f}"))
                c3.metric("Daily Average (kWh)", fmt(to_float(outputs["ac_annual"])/365, "{:.1f}"))
                c4.metric("Specific Yield (kWh/kWp)", fmt(to_float(outputs["ac_annual"]) / max(to_float(system_capacity),1e-9), "{:.0f}"))
            if "capacity_factor" in outputs:
                c2.metric("Capacity Factor (%)", fmt(outputs["capacity_factor"], "{:.2f}"))

            # ===== Monthly outputs =====
            if "ac_monthly" in outputs:
                st.markdown("## 📈 Monthly Energy Production")
                df_month = list_to_df("AC (kWh)", outputs["ac_monthly"])
                fig = create_monthly_chart(df_month)

                # Enable scroll zoom + tidy toolbar
                st.plotly_chart(
                    fig,
                    use_container_width=True,
                    config={"scrollZoom": True, "displaylogo": False}
                )

                df_month["AC (kWh)"] = df_month["AC (kWh)"].round(1)
                st.dataframe(df_month, use_container_width=True, hide_index=True)

                # Download monthly
                cols = st.columns(2)
                with cols[0]:
                    df_download_button(df_month, "pvwatts_monthly.csv", "💾 Download Monthly CSV")

            # ===== Hourly outputs =====
            if "ac" in outputs:
                st.markdown("## ⏱ Hourly AC (W)")
                df_hour = pd.DataFrame({
                    "hour_index": list(range(1, len(outputs["ac"]) + 1)),
                    "AC (W)": outputs["ac"]
                })
                st.line_chart(df_hour.set_index("hour_index"))

                # Download hourly
                cols = st.columns(2)
                with cols[0]:
                    df_download_button(df_hour, "pvwatts_hourly.csv", "💾 Download Hourly CSV")

            # System summary
            st.markdown("## ⚙️ System Configuration Summary")
            lat_v  = to_float(inputs.get("lat", lat), lat)
            lon_v  = to_float(inputs.get("lon", lon), lon)
            cap_v  = to_float(inputs.get("system_capacity", system_capacity), system_capacity)
            tilt_v = to_float(inputs.get("tilt", tilt), tilt)
            azi_v  = to_float(inputs.get("azimuth", azimuth), azimuth)

            st.markdown(f"""
            <div style="display:flex;gap:16px;flex-wrap:wrap">
              <div style="background:#f8fafc;padding:1rem;border-radius:8px;border-left:4px solid #2563eb;min-width:260px">
                <h4 style="margin:0 0 .5rem 0;color:#1e293b">📍 Location</h4>
                <p><b>Latitude:</b> {fmt(lat_v, "{:.4f}")}°</p>
                <p><b>Longitude:</b> {fmt(lon_v, "{:.4f}")}°</p>
              </div>
              <div style="background:#f8fafc;padding:1rem;border-radius:8px;border-left:4px solid #10b981;min-width:260px">
                <h4 style="margin:0 0 .5rem 0;color:#1e293b">🔧 System</h4>
                <p><b>Capacity:</b> {fmt(cap_v, "{:.1f}")} kW</p>
                <p><b>Tilt:</b> {fmt(tilt_v, "{:.1f}")}°</p>
                <p><b>Azimuth:</b> {fmt(azi_v, "{:.1f}")}°</p>
                <p><b>DC/AC ratio:</b> {fmt(dc_ac_ratio, "{:.2f}")}</p>
                <p><b>GCR:</b> {fmt(gcr, "{:.2f}")}</p>
                <p><b>Inv. efficiency:</b> {fmt(inv_eff, "{:.1f}")}%</p>
                <p><b>Bifaciality:</b> {fmt(bifaciality, "{:.2f}")}</p>
              </div>
            </div>
            """, unsafe_allow_html=True)

            with st.expander("🔍 Raw API Response"):
                st.json(resp)

        except requests.exceptions.RequestException as e:
            st.error(f"Network error: {str(e)}")
        except requests.HTTPError as e:
            st.error(f"HTTP error: {str(e)}")
        except Exception as e:
            st.error("Unexpected error while contacting Solar Analytics API.")
            st.exception(e)
