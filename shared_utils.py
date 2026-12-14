import json
import pandas as pd
from datetime import datetime
import streamlit as st

def save_state(data):
    """Save valuation results for this browser session only."""
    st.session_state["valuation_state"] = {**st.session_state.get("valuation_state", {}), **data}
    return True

def load_state():
    """Load this session's valuation results."""
    return dict(st.session_state.get("valuation_state", {}))

def format_currency(value, suffix="M"):
    """Format number as currency"""
    return f"${value:,.0f}{suffix}"

def format_percentage(value):
    """Format number as percentage"""
    return f"{value:.2%}"

def calculate_growth_rate(current, previous):
    """Calculate growth rate between two values"""
    if previous == 0:
        return 0
    return (current - previous) / previous

def get_current_timestamp():
    """Get current timestamp as string"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")