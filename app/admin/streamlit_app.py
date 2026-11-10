import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

st.set_page_config(page_title="Italy Program Tracker", layout="wide")


@st.cache_resource
def get_engine():
    return create_engine(os.environ["DATABASE_URL"])


@st.cache_data(ttl=60)
def load_catalog() -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql("SELECT * FROM catalog", conn)


st.title("Italy Program Tracker")

df = load_catalog()

# --- Фильтры в боковой панели ---
st.sidebar.header("Фильтры")

universities = st.sidebar.multiselect("University", sorted(df["university"].unique()))
levels = st.sidebar.multiselect("Level", sorted(df["level"].unique()))
statuses = st.sidebar.multiselect("Data status", sorted(df["data_status"].unique()))

if universities:
    df = df[df["university"].isin(universities)]
if levels:
    df = df[df["level"].isin(levels)]
if statuses:
    df = df[df["data_status"].isin(statuses)]

st.caption(f"Programs: {len(df)}")
st.dataframe(df, width="stretch", hide_index=True)