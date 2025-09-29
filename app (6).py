"""
Solar Analytics – Energy Estimate Dashboard
================================================

This Streamlit application wraps the NREL PVWatts® v8 web service to
estimate photovoltaic performance and visualize the results.  The app
provides a modern UI with configurable system parameters, a loss
calculator akin to the official PVWatts site, interactive charts and
export features.  Monthly and hourly results can be downloaded as
CSV files that mirror the formatting of the official NREL exports.

To run this application locally:

    pip install streamlit pandas plotly requests
    streamlit run app.py

Set your own API key in the API_KEY constant below or via an
environment variable before running.
"""

import csv
import io
import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# =====================
# HARD‑CODED API KEY
# =====================
API_KEY = "Bk9KASlQCuH8cokAcwAxksTcgx8qA5HRX5j4X95W".strip()
BASE_URL = "https://developer.nrel.gov/api/pvwatts/v8.json"

# ---------------------------------------------------------------------------
# Utility functions
#
# A handful of helpers for safe type conversions and formatting.  These
# functions help avoid errors when dealing with values that may be None or
# strings returned by the PVWatts service.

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
    """Safely format a number; return the original value if conversion fails."""
    try:
        return pattern.format(float(x))
    except Exception:
        return str(x)


def list_to_df(label, arr):
    """Convert an array of values into a DataFrame with month labels."""
    return pd.DataFrame({
        "month": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        label: arr
    })


def create_monthly_chart(df):
    """Create an enhanced monthly chart with Plotly"""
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
    """Call the PVWatts v8 API and return the parsed JSON response."""
    r = requests.get(BASE_URL, params=params, timeout=60)
    if r.status_code >= 400:
        st.error(f"HTTP {r.status_code} error from PVWatts")
        try:
            st.code(r.text, language="json")
        except Exception:
            st.write(r.text)
        r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# CSV export helpers
#
# PVWatts returns JSON data but the user wants to download CSV files that
# mirror the look of the official NREL downloads.  The helper functions
# below assemble CSV strings with a descriptive header, system metadata and
# tabular output.  They use the built‑in csv module to ensure that
# commas and quotes in values are escaped properly.

def map_module_type(code: int) -> str:
    return {0: "Standard", 1: "Premium", 2: "Thin film"}.get(code, str(code))


def map_array_type(code: int) -> str:
    return {
        0: "Fixed (open rack)",
        1: "Fixed (roof mount)",
        2: "1-Axis",
        3: "1-Axis Backtracking",
        4: "2-Axis",
    }.get(code, str(code))


def bool_bifacial(value: float) -> str:
    # Bifacial parameter is a ratio between 0 and 1. 0 means no bifacial module.
    if not value:
        return "No (0)"
    return f"Yes ({value})"


def format_location(lat, lon):
    """Return a tuple of (requested_location, location_string) with lat/lon
    rounded to two decimals for display."""
    # requested_location uses full precision
    req_loc = f"{lat},{lon}"
    try:
        disp_lat = round(float(lat), 2)
        disp_lon = round(float(lon), 2)
    except Exception:
        disp_lat, disp_lon = lat, lon
    return req_loc, f"Lat, Lng: {disp_lat}, {disp_lon}"


def create_monthly_csv(inputs, outputs, station_info):
    """Build a CSV bytes object for the monthly PVWatts results.

    The header contains system metadata; the body contains a row for each
    month.  Values are quoted to match the official PVWatts CSV export.
    """
    requested_location, location_str = format_location(inputs.get("lat"), inputs.get("lon"))
    module_name = map_module_type(int(inputs.get("module_type", 0)))
    array_name = map_array_type(int(inputs.get("array_type", 0)))
    tilt = inputs.get("tilt")
    azimuth = inputs.get("azimuth")
    losses_val = inputs.get("losses")
    dc_ac = inputs.get("dc_ac_ratio")
    inv_eff = inputs.get("inv_eff")
    gcr = inputs.get("gcr")
    use_wf = inputs.get("use_wf_albedo", 0)
    albedo_val = inputs.get("albedo")
    bif = inputs.get("bifaciality")
    # Derive the display strings
    ground_ratio = gcr if gcr not in (None, "", 0) else "NA"
    # Determine albedo description
    if use_wf == 1:
        albedo_desc = "From weather file"
    elif albedo_val:
        albedo_desc = str(albedo_val)
    else:
        albedo_desc = "Not specified"
    # Determine elevation if available
    elev = None
    if station_info:
        elev = station_info.get("elev") or station_info.get("elevation")
    elev_str = f"{elev}" if elev is not None else "NA"
    # Build header rows
    rows = []
    title = "PVWatts Monthly PV Performance Data"
    rows.append([title])
    rows.append(["Requested Location", requested_location])
    rows.append(["Location", location_str])
    rows.append(["Latitude (DD)", f"{round(float(inputs.get('lat')), 2) if inputs.get('lat') is not None else 'NA'}"])
    rows.append(["Longitude (DD)", f"{round(float(inputs.get('lon')), 2) if inputs.get('lon') is not None else 'NA'}"])
    rows.append(["Elevation (m)", elev_str])
    rows.append(["DC System Size (kW)", str(inputs.get("system_capacity", ""))])
    rows.append(["Module Type", module_name])
    rows.append(["Array Type", array_name])
    rows.append(["Array Tilt (deg)", str(tilt)])
    rows.append(["Array Azimuth (deg)", str(azimuth)])
    rows.append(["System Losses (%)", str(losses_val)])
    rows.append(["DC to AC Size Ratio", str(dc_ac)])
    rows.append(["Inverter Efficiency (%)", str(inv_eff)])
    rows.append(["Ground Coverage Ratio", str(ground_ratio)])
    rows.append(["Albedo", albedo_desc])
    rows.append(["Bifacial", bool_bifacial(to_float(bif))])
    # Placeholder for monthly irradiance losses (12 months).  This row is kept
    # empty to match the official export structure.  Fill zeros if future
    # versions expose monthly irradiance loss data.
    rows.append(["Monthly Irradiance Loss (%)"])
    # Blank row to separate header from data
    rows.append([])
    # Data header
    rows.append([
        "Month",
        "Daily Average POA Irradiance (kWh/m2/day)",
        "DC Array Output (kWh)",
        "AC System Output (kWh)",
    ])
    # Append each month row
    poa = outputs.get("poa_monthly") or outputs.get("solrad_monthly")
    dc_monthly = outputs.get("dc_monthly")
    ac_monthly = outputs.get("ac_monthly")
    for i in range(12):
        month_idx = i + 1
        poa_val = poa[i] if poa and i < len(poa) else ""
        dc_val = dc_monthly[i] if dc_monthly and i < len(dc_monthly) else ""
        ac_val = ac_monthly[i] if ac_monthly and i < len(ac_monthly) else ""
        rows.append([str(month_idx), f"{poa_val}", f"{dc_val}", f"{ac_val}"])
    # Write to CSV with UTF‑8 BOM
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def create_hourly_csv(inputs, outputs, station_info):
    """Build a CSV bytes object for the hourly PVWatts results."""
    requested_location, location_str = format_location(inputs.get("lat"), inputs.get("lon"))
    module_name = map_module_type(int(inputs.get("module_type", 0)))
    array_name = map_array_type(int(inputs.get("array_type", 0)))
    tilt = inputs.get("tilt")
    azimuth = inputs.get("azimuth")
    losses_val = inputs.get("losses")
    dc_ac = inputs.get("dc_ac_ratio")
    inv_eff = inputs.get("inv_eff")
    gcr = inputs.get("gcr")
    use_wf = inputs.get("use_wf_albedo", 0)
    albedo_val = inputs.get("albedo")
    bif = inputs.get("bifaciality")
    ground_ratio = gcr if gcr not in (None, "", 0) else "NA"
    if use_wf == 1:
        albedo_desc = "From weather file"
    elif albedo_val:
        albedo_desc = str(albedo_val)
    else:
        albedo_desc = "Not specified"
    elev = None
    if station_info:
        elev = station_info.get("elev") or station_info.get("elevation")
    elev_str = f"{elev}" if elev is not None else "NA"
    rows = []
    rows.append(["PVWatts Hourly PV Performance Data"])
    rows.append(["Requested Location", requested_location])
    rows.append(["Location", location_str])
    rows.append(["Latitude (DD)", f"{round(float(inputs.get('lat')), 2) if inputs.get('lat') is not None else 'NA'}"])
    rows.append(["Longitude (DD)", f"{round(float(inputs.get('lon')), 2) if inputs.get('lon') is not None else 'NA'}"])
    rows.append(["Elevation (m)", elev_str])
    rows.append(["DC System Size (kW)", str(inputs.get("system_capacity", ""))])
    rows.append(["Module Type", module_name])
    rows.append(["Array Type", array_name])
    rows.append(["Array Tilt (deg)", str(tilt)])
    rows.append(["Array Azimuth (deg)", str(azimuth)])
    rows.append(["System Losses (%)", str(losses_val)])
    rows.append(["DC to AC Size Ratio", str(dc_ac)])
    rows.append(["Inverter Efficiency (%)", str(inv_eff)])
    rows.append(["Ground Coverage Ratio", str(ground_ratio)])
    rows.append(["Albedo", albedo_desc])
    rows.append(["Bifacial", bool_bifacial(to_float(bif))])
    rows.append(["Monthly Irradiance Loss (%)"])
    rows.append([])
    # Header for hourly data
    rows.append([
        "Month",
        "Day",
        "Hour",
        "Beam Irradiance (W/m2)",
        "Diffuse Irradiance (W/m2)",
        "Ambient Temperature (C)",
        "Wind Speed (m/s)",
        "Albedo",
        "Plane of Array Irradiance (W/m2)",
        "Cell Temperature (C)",
        "DC Array Output (W)",
        "AC System Output (W)",
    ])
    # Extract arrays; default to empty list when missing
    month_arr = outputs.get("month") or []
    day_arr = outputs.get("day") or []
    hour_arr = outputs.get("hour") or []
    beam = outputs.get("dn") or []
    diffuse = outputs.get("df") or []
    amb_temp = outputs.get("tamb") or []
    windspeed = outputs.get("wspd") or []
    alb_arr = outputs.get("alb") or []
    poa = outputs.get("poa") or []
    cell_temp = outputs.get("tcell") or []
    dc_arr = outputs.get("dc") or []
    ac_arr = outputs.get("ac") or []
    n = len(ac_arr)
    
    # Generate proper month, day, hour data if missing
    for i in range(n):
        # Calculate month, day, hour from hour index
        if month_arr and i < len(month_arr) and month_arr[i]:
            month = month_arr[i]
        else:
            # Calculate month from hour index (8760 hours = 365 days)
            month = ((i // 24) // 30) + 1
            month = min(month, 12)  # Cap at 12 months
        
        if day_arr and i < len(day_arr) and day_arr[i]:
            day = day_arr[i]
        else:
            # Calculate day from hour index
            day = ((i // 24) % 30) + 1
            day = min(day, 31)  # Cap at 31 days
        
        if hour_arr and i < len(hour_arr) and hour_arr[i] is not None:
            hour = hour_arr[i]
        else:
            # Calculate hour from index (0-23)
            hour = i % 24
        
        rows.append([
            str(month),
            str(day),
            str(hour),
            f"{beam[i]}" if i < len(beam) else "",
            f"{diffuse[i]}" if i < len(diffuse) else "",
            f"{amb_temp[i]}" if i < len(amb_temp) else "",
            f"{windspeed[i]}" if i < len(windspeed) else "",
            f"{alb_arr[i]}" if i < len(alb_arr) else "",
            f"{poa[i]}" if i < len(poa) else "",
            f"{cell_temp[i]}" if i < len(cell_temp) else "",
            f"{dc_arr[i]}" if i < len(dc_arr) else "",
            f"{ac_arr[i]}" if i < len(ac_arr) else "",
        ])
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


# ---------------------------------------------------------------------------
# Configure Streamlit UI
#
# A modern aesthetic is achieved with a gradient header, custom colours,
# interactive charts and organized sidebars.  Additional CSS is injected
# to enhance inputs and buttons.
st.markdown(
    """
    <style>
        /* Import modern font */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

        /* Root colour palette for easy customisation */
        :root {
            --bg-light: #F5F7FB;
            --bg-card: #FFFFFF;
            --bg-header-start: #6EE7B7;
            --bg-header-end: #3B82F6;
            --color-primary: #3B82F6;
            --color-secondary: #8B5CF6;
            --color-success: #10B981;
            --color-warning: #F59E0B;
            --color-danger: #EF4444;
            --color-dark: #1E293B;
            --color-muted: #64748B;
        }

        html, body, [class*="css"]  {
            font-family: 'Inter', sans-serif;
            background-color: var(--bg-light);
        }

        /* Base container spacing */
        .main .block-container {
            padding: 1rem 2rem 2rem;
            max-width: 1400px;
        }

        /* Buttons */
        .stButton > button {
            background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
            color: #FFFFFF;
            border: none;
            border-radius: 12px;
            padding: 0.7rem 2rem;
            font-weight: 600;
            font-size: 1rem;
            box-shadow: 0 4px 12px rgba(59, 130, 246, 0.3);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        .stButton > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 8px 20px rgba(59, 130, 246, 0.4);
        }

        /* Input fields */
        .stNumberInput > div > div > input,
        .stSelectbox > div > div > select,
        .stTextInput > div > div > input {
            border-radius: 10px;
            border: 2px solid #E2E8F0;
            padding: 0.4rem 0.6rem;
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }
        .stNumberInput > div > div > input:focus,
        .stSelectbox > div > div > select:focus,
        .stTextInput > div > div > input:focus {
            border-color: var(--color-primary);
            box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2);
        }

        /* Metric card styling */
        .metric-card {
            background: linear-gradient(135deg, #F0F5FF, #E9F3FE);
            padding: 1.5rem;
            border-radius: 16px;
            border: 1px solid #D1D5DB;
            box-shadow: 0 4px 8px rgba(0, 0, 0, 0.05);
            margin-bottom: 1rem;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        .metric-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 16px rgba(0, 0, 0, 0.08);
        }

        /* Section headers */
        .section-header {
            font-weight: 700;
            font-size: 1.75rem;
            color: var(--color-dark);
            margin: 2rem 0 1rem;
            position: relative;
            padding-bottom: 0.5rem;
        }
        .section-header::after {
            content: '';
            position: absolute;
            bottom: 0;
            left: 0;
            width: 64px;
            height: 4px;
            border-radius: 2px;
            background: linear-gradient(90deg, var(--color-primary), var(--color-secondary));
        }

        /* Content cards */
        .content-card {
            background: var(--bg-card);
            padding: 2rem;
            border-radius: 16px;
            border: 1px solid #E5E7EB;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
            margin-bottom: 2rem;
        }

        /* DataFrame container */
        .stDataFrame {
            border-radius: 12px !important;
            box-shadow: 0 4px 8px rgba(0, 0, 0, 0.05);
        }

        /* Download button */
        .stDownloadButton > button {
            background: linear-gradient(135deg, var(--color-success), #059669);
            color: #FFFFFF;
            border: none;
            border-radius: 12px;
            padding: 0.6rem 1.5rem;
            font-weight: 500;
            box-shadow: 0 4px 10px rgba(16, 185, 129, 0.3);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        .stDownloadButton > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 8px 20px rgba(16, 185, 129, 0.4);
        }

        /* Sidebar styling */
        .css-1d391kg {
            background: linear-gradient(180deg, #F0F4FA 0%, #E2E8F0 100%);
        }

        /* Plotly chart container styling */
        .js-plotly-plot {
            border-radius: 16px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
            padding: 0.5rem;
        }

        /* Expanded messages styling */
        .stSuccess, .stError {
            border-radius: 12px;
            padding: 1.5rem;
            margin: 1rem 0;
            color: #FFFFFF;
        }
        .stSuccess {
            background: linear-gradient(135deg, var(--color-success), #059669);
        }
        .stError {
            background: linear-gradient(135deg, var(--color-danger), #DC2626);
        }

        /* Loading spinner */
        .stSpinner > div {
            border-color: var(--color-primary);
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Main page layout and interactivity
header_container = st.container()
with header_container:
    st.markdown(
        """
        <div style="padding:1.5rem;border-radius:12px;background:linear-gradient(135deg,var(--bg-header-start),var(--bg-header-end));color:#fff;margin-bottom:1rem">
          <h2 style="margin:0">☀️ Solar Analytics Dashboard</h2>
          <p style="margin:.25rem 0 0 0">Professional Solar Energy Estimation & Analysis</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Maintain losses between reruns without raising SessionState errors
if "losses_input" not in st.session_state:
    st.session_state["losses_input"] = 14.08
if "__pending_losses_value" in st.session_state:
    st.session_state["losses_input"] = st.session_state.pop("__pending_losses_value")


with st.sidebar:
    st.markdown("### 📍 Location")
    col_lat, col_lon = st.columns(2)
    with col_lat:
        lat = st.number_input("Latitude", value=28.6139, min_value=-90.0, max_value=90.0, step=0.0001, format="%.6f")
    with col_lon:
        lon = st.number_input("Longitude", value=77.2090, min_value=-180.0, max_value=180.0, step=0.0001, format="%.6f")

    st.markdown("---")
    st.markdown("### 🔧 System")
    system_capacity = st.number_input("System capacity (kW)", value=4.0, min_value=0.05, max_value=500000.0, step=0.1)
    module_type = st.selectbox(
        "Module type",
        options=[("Standard", 0), ("Premium", 1), ("Thin film", 2)],
        format_func=lambda x: x[0],
    )[1]
    array_type = st.selectbox(
        "Array type",
        options=[
            ("Fixed - Open Rack", 0),
            ("Fixed - Roof Mounted", 1),
            ("1-Axis", 2),
            ("1-Axis Backtracking", 3),
            ("2-Axis", 4),
        ],
        format_func=lambda x: x[0],
    )[1]
    col_tilt, col_az = st.columns(2)
    with col_tilt:
        tilt = st.number_input("Tilt (deg)", value=20.0, min_value=0.0, max_value=90.0, step=0.5)
    with col_az:
        azimuth = st.number_input("Azimuth (deg)", value=180.0, min_value=0.0, max_value=359.9, step=1.0)

    losses = st.number_input(
        "Losses (%)",
        key="losses_input",
        min_value=-5.0,
        max_value=99.0,
        step=0.01,
        help="Overall system losses. Use the Loss calculator to compute this.",
    )

    # Loss calculator popover
    with st.popover("🧮 Loss calculator"):
        st.write("Enter component losses (%) and click **Apply to Losses**.")
        ca, cb = st.columns(2)
        with ca:
            lc_soiling = st.number_input("Soiling (%)", value=2.0, step=0.1)
            lc_shading = st.number_input("Shading (%)", value=3.0, step=0.1)
            lc_snow = st.number_input("Snow (%)", value=0.0, step=0.1)
            lc_mismatch = st.number_input("Mismatch (%)", value=2.0, step=0.1)
            lc_wiring = st.number_input("Wiring (%)", value=2.0, step=0.1)
        with cb:
            lc_connections = st.number_input("Connections (%)", value=0.5, step=0.1)
            lc_lid = st.number_input("Light-Induced Degradation (%)", value=1.5, step=0.1)
            lc_nameplate = st.number_input("Nameplate Rating (%)", value=1.0, step=0.1)
            lc_age = st.number_input("Age (%)", value=0.0, step=0.1)
            lc_availability = st.number_input("Availability (%)", value=3.0, step=0.1)
        lc_total = (
            lc_soiling
            + lc_shading
            + lc_snow
            + lc_mismatch
            + lc_wiring
            + lc_connections
            + lc_lid
            + lc_nameplate
            + lc_age
            + lc_availability
        )
        st.metric("Estimated System Losses", f"{lc_total:.2f}%")

        def _apply_losses():
            # Flag a pending update; the actual assignment happens before
            # the widget is created on the next run.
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
    use_wf_albedo = st.selectbox("Use weather-file albedo", options=[("No", 0), ("Yes", 1)], index=0)[1]
    albedo = st.text_input("Albedo (optional; single value or 12 monthly '|' values)", value="")
    timeframe = st.selectbox("Timeframe", options=["monthly", "hourly"], index=0)

    st.markdown("---")
    run = st.button("🚀 Run Solar Analysis", type="primary", use_container_width=True)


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


# ---------------------------------------------------------------------------
# Run the simulation and render results
if run:
    with st.spinner("Running Solar Analysis…"):
        try:
            params = build_params()
            resp = call_pvwatts(params)
            if resp.get("errors"):
                st.error(resp["errors"])
                st.stop()

            outputs = resp.get("outputs", {})
            inputs_data = resp.get("inputs", {})
            station_info = resp.get("station_info", {})

            # KPIs
            st.markdown("## 📊 Key Performance Metrics")
            kcol1, kcol2, kcol3, kcol4 = st.columns(4)
            if "ac_annual" in outputs:
                kcol1.metric("Annual Energy (kWh)", fmt(outputs["ac_annual"], "{:.0f}"))
                kcol3.metric("Daily Average (kWh)", fmt(to_float(outputs["ac_annual"]) / 365.0, "{:.1f}"))
                kcol4.metric(
                    "Specific Yield (kWh/kWp)",
                    fmt(to_float(outputs["ac_annual"]) / max(to_float(system_capacity), 1e-9), "{:.0f}")
                )
            if "capacity_factor" in outputs:
                kcol2.metric("Capacity Factor (%)", fmt(outputs["capacity_factor"], "{:.2f}"))

            # Monthly outputs
            if "ac_monthly" in outputs:
                st.markdown("## 📈 Monthly Energy Production")
                df_month = list_to_df("AC (kWh)", outputs["ac_monthly"])
                fig_month = create_monthly_chart(df_month)
                st.plotly_chart(
                    fig_month,
                    use_container_width=True,
                    config={"scrollZoom": True, "displaylogo": False}
                )
                df_month["AC (kWh)"] = df_month["AC (kWh)"].round(1)
                st.dataframe(df_month, use_container_width=True, hide_index=True)
                # Download monthly CSV
                monthly_csv_bytes = create_monthly_csv(inputs_data | params, outputs, station_info)
                st.download_button(
                    label="💾 Download Monthly CSV",
                    data=monthly_csv_bytes,
                    file_name="pvwatts_monthly.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

            # Hourly outputs
            if timeframe == "hourly" and "ac" in outputs:
                st.markdown("## ⏱ Hourly AC (W)")
                df_hour = pd.DataFrame({
                    "hour_index": list(range(1, len(outputs["ac"]) + 1)),
                    "AC (W)": outputs["ac"],
                })
                st.line_chart(df_hour.set_index("hour_index"))
                # Show a preview of the first 100 rows to avoid overwhelming the interface
                st.dataframe(df_hour.head(100), use_container_width=True, hide_index=True)
                hourly_csv_bytes = create_hourly_csv(inputs_data | params, outputs, station_info)
                st.download_button(
                    label="💾 Download Hourly CSV",
                    data=hourly_csv_bytes,
                    file_name="pvwatts_hourly.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

            # System summary
            st.markdown("## ⚙️ System Configuration Summary")
            lat_v = to_float(inputs_data.get("lat", lat), lat)
            lon_v = to_float(inputs_data.get("lon", lon), lon)
            cap_v = to_float(inputs_data.get("system_capacity", system_capacity), system_capacity)
            tilt_v = to_float(inputs_data.get("tilt", tilt), tilt)
            azi_v = to_float(inputs_data.get("azimuth", azimuth), azimuth)
            st.markdown(
                f"""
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
                """,
                unsafe_allow_html=True,
            )

            # Raw JSON output
            with st.expander("🔍 Raw API Response"):
                st.json(resp)

        except requests.exceptions.RequestException as e:
            st.error(f"Network error: {str(e)}")
        except requests.HTTPError as e:
            st.error(f"HTTP error: {str(e)}")
        except Exception as e:
            st.error("Unexpected error while contacting Solar Analytics API.")
            st.exception(e)