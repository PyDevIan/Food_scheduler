import streamlit as st
import pandas as pd
from datetime import date, timedelta
from io import BytesIO
from textwrap import wrap
from PIL import Image, ImageDraw, ImageFont
import requests, json

# ========== CONFIG ==========
MEAL_SLOTS = [
    ("Breakfast", "08:00"),
    ("Snack", "12:00"),
    ("Lunch", "14:00"),
    ("Aft/Snack", "17:00"),
    ("Dinner", "20:00"),
]
PEOPLE = ["Orfeas", "Giannis/Emmy"]

BG = {"Orfeas": (204, 229, 255), "Giannis/Emmy": (247, 198, 199),
      "both": (240, 240, 240), "empty": (255, 255, 255)}
FONT_COLOR = {"Orfeas": (18, 64, 114), "Giannis/Emmy": (139, 0, 0), "header": (20, 20, 20)}

CANVAS_BASE_W, CANVAS_BASE_H = 1400, 880

# ========== GIST HELPERS ==========
def load_from_gist():
    """Fetch current meal plan JSON from GitHub Gist."""
    gist_id = st.secrets["GIST_ID"]
    url = f"https://api.github.com/gists/{gist_id}"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            content = data["files"]["meal_plan.json"]["content"]
            if content.strip():
                return pd.read_json(content)
    except Exception as e:
        st.warning(f"⚠️ Couldn't load data from Gist: {e}")
    return pd.DataFrame(columns=["date", "meal_type", "time", "person", "food"])

def save_to_gist(df):
    """Save updated meal plan to GitHub Gist."""
    token = st.secrets["GITHUB_TOKEN"]
    gist_id = st.secrets["GIST_ID"]
    url = f"https://api.github.com/gists/{gist_id}"
    content = df.to_json(orient="records", date_format="iso")
    payload = {"files": {"meal_plan.json": {"content": content}}}
    headers = {"Authorization": f"token {token}"}
    try:
        res = requests.patch(url, headers=headers, data=json.dumps(payload), timeout=10)
        if res.status_code == 200:
            st.toast("✅ Gist saved!", icon="💾")
        else:
            st.error(f"GitHub Gist save failed: {res.status_code}")
    except Exception as e:
        st.error(f"❌ Save failed: {e}")

# ========== GRAPHIC RENDER HELPERS ==========
def upcoming_days(n=8):
    return [date.today() + timedelta(days=i) for i in range(n)]

def normalize_text(s): return " ".join(s.strip().split())

def load_font(size=14):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size=size)
    except Exception:
        return ImageFont.load_default()

def measure_text(font, text: str):
    try:
        bbox = font.getbbox(text)
        return bbox[2]-bbox[0], bbox[3]-bbox[1]
    except Exception:
        return font.getsize(text)

def layout_text_in_box(draw, text, box_w, box_h, initial_font_size=16, min_font=8):
    """Auto shrink text to fit inside a cell box."""
    font_size = initial_font_size
    while font_size >= min_font:
        font = load_font(font_size)
        avg_char_w = max(4, draw.textlength("abcdefghijklmnopqrstuvwxyz", font=font)/26.0)
        max_chars = max(5, int(box_w/avg_char_w))
        lines = []
        for paragraph in text.split("\n"):
            wrapped = wrap(paragraph, width=max_chars)
            lines.extend(wrapped if wrapped else [""])
        line_h = measure_text(font, "Ay")[1]+2
        if line_h*len(lines) <= box_h:
            return font, lines, line_h
        font_size -= 1
    font = load_font(min_font)
    line_h = measure_text(font, "Ay")[1]+2
    lines = wrap(text, width=max(5, int(box_w/6)))
    return font, lines[:max(1, int(box_h/line_h))], line_h

def build_grid_from_df(df):
    days = upcoming_days(8)
    rows = MEAL_SLOTS
    mapping = {}
    if not df.empty:
        for _, r in df.iterrows():
            key = (r["date"], r["meal_type"])
            mapping.setdefault(key, {}).setdefault(r["person"], []).append(str(r["food"]))
    grid = []
    for meal, t in rows:
        row_cells = []
        for d in days:
            per = mapping.get((d, meal), {})
            orf, ge = per.get("Orfeas", []), per.get("Giannis/Emmy", [])
            bg = BG["both"] if orf and ge else BG["Orfeas"] if orf else BG["Giannis/Emmy"] if ge else BG["empty"]
            text = ""
            if orf: text += f"Orfeas: {', '.join(orf)}"
            if ge:
                if text: text += "\n"
                text += f"Giannis/Emmy: {', '.join(ge)}"
            row_cells.append({"bg": bg, "text": text})
        grid.append({"label": f"{meal} ({t})", "cells": row_cells})
    return days, grid

def render_png(df, title="Meal Plan (Today + 7)", w=CANVAS_BASE_W, h=CANVAS_BASE_H):
    days, grid = build_grid_from_df(df)
    cols, rows = len(days), len(grid)
    margin, left_col_w = int(w*0.03), int(w*0.14)
    col_w = int((w - margin*2 - left_col_w)/cols)
    header_h = int(h*0.12)
    row_h = int((h - margin*2 - header_h)/rows)

    img = Image.new("RGB", (w, h), (255,255,255))
    draw = ImageDraw.Draw(img)

    # Title
    title_font = load_font(24)
    draw.text((w/2, margin//3), title, font=title_font, anchor="ma", fill=FONT_COLOR["header"])

    y0 = margin + int(margin*0.2)
    draw.rectangle([margin, y0, margin+left_col_w, y0+header_h], fill=(230,230,230), outline=(0,0,0))
    lh_font = load_font(14)
    draw.text((margin+left_col_w/2, y0+header_h/2), "Meal / Time", font=lh_font, anchor="mm")

    for idx, d in enumerate(days):
        hx = margin + left_col_w + idx*col_w
        draw.rectangle([hx, y0, hx+col_w, y0+header_h], fill=(230,230,230), outline=(0,0,0))
        lines = [d.strftime("%a"), d.strftime("%d %b")]
        header_font = load_font(14)
        total_h = sum(measure_text(header_font, l)[1] for l in lines)
        sy = y0+(header_h-total_h)/2
        for i,l in enumerate(lines):
            draw.text((hx+col_w/2, sy+i*measure_text(header_font,l)[1]), l, font=header_font, anchor="mm")

    for r_idx,row in enumerate(grid):
        ry = y0+header_h+r_idx*row_h
        draw.rectangle([margin, ry, margin+left_col_w, ry+row_h], fill=(242,242,242), outline=(0,0,0))
        label_font = load_font(12)
        draw.multiline_text((margin+left_col_w/2, ry+row_h/2), row["label"], font=label_font,
                            anchor="mm", align="center", fill=FONT_COLOR["header"])
        for c_idx,cell in enumerate(row["cells"]):
            cx = margin+left_col_w+c_idx*col_w
            draw.rectangle([cx, ry, cx+col_w, ry+row_h], fill=cell["bg"], outline=(200,200,200))
            if not cell["text"]: continue
            pad, box_w, box_h = 8, col_w-16, row_h-16
            font, lines, lh = layout_text_in_box(draw, cell["text"], box_w, box_h)
            sx, sy = cx+pad, ry+pad
            for li,ln in enumerate(lines):
                color = (20,20,20)
                if ln.startswith("Orfeas:"): color = FONT_COLOR["Orfeas"]
                elif ln.startswith("Giannis/Emmy:"): color = FONT_COLOR["Giannis/Emmy"]
                draw.text((sx, sy+li*lh), ln, font=font, fill=color)

    draw.rectangle([margin-2, y0-2, margin-2+left_col_w+cols*col_w+2,
                    y0-2+header_h+rows*row_h+2], outline=(0,0,0), width=2)
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

# ========== APP ==========
st.set_page_config(page_title="Weekly Meal Planner", layout="wide")
st.title("🥗 Weekly Meal Planner (GitHub Synced)")

# Load data from Gist
if "df" not in st.session_state:
    st.session_state.df = load_from_gist()

# Form
with st.form("add"):
    c1, c2 = st.columns(2)
    with c1: d = st.date_input("Date", value=date.today())
    with c2: meal_type = st.selectbox("Meal Type", [m for m,_ in MEAL_SLOTS])
    t = dict(MEAL_SLOTS)[meal_type]
    who = st.radio("For who?", PEOPLE, horizontal=True)
    food = st.text_input("Food", placeholder="e.g., Oats + milk")
    if st.form_submit_button("Add Meal"):
        if food.strip():
            new_row = {"date": d, "meal_type": meal_type, "time": t, "person": who, "food": normalize_text(food)}
            st.session_state.df = pd.concat([st.session_state.df, pd.DataFrame([new_row])], ignore_index=True)
            save_to_gist(st.session_state.df)
            st.success("✅ Meal added & saved to GitHub.")
        else:
            st.error("Please enter the food first.")

# Show table
if not st.session_state.df.empty:
    df = st.session_state.df.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    mask = df["date"].between(date.today(), date.today()+timedelta(days=7))
    df = df[mask].sort_values(["date", "time", "person"])
    st.dataframe(df, use_container_width=True)

# Export PNG
if st.button("📤 Export Weekly PNG"):
    buf = render_png(st.session_state.df, "Meal Plan (Today + 7)")
    st.image(buf, caption="Weekly Meal Plan", use_container_width=True)
    st.download_button("Download PNG", data=buf.getvalue(),
                       file_name="meal_plan_week.png", mime="image/png")
