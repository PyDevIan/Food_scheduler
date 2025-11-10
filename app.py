import streamlit as st
import pandas as pd
from datetime import date, timedelta
from io import BytesIO
from textwrap import wrap
from PIL import Image, ImageDraw, ImageFont

# ==================== CONFIG ====================
MEAL_SLOTS = [
    ("Breakfast", "08:00"),
    ("Snack", "12:00"),
    ("Lunch", "14:00"),
    ("Aft/Snack", "17:00"),
    ("Dinner", "20:00"),
]
PEOPLE = ["Orfeas", "Giannis/Emmy"]

BG = {
    "Orfeas": (204, 229, 255),
    "Giannis/Emmy": (247, 198, 199),
    "both": (240, 240, 240),
    "empty": (255, 255, 255),
}
FONT_COLOR = {
    "Orfeas": (18, 64, 114),
    "Giannis/Emmy": (139, 0, 0),
    "header": (20, 20, 20),
}

CANVAS_BASE_W = 1400
CANVAS_BASE_H = 880

# ==================== HELPERS ====================
def upcoming_days(n=8):
    today = date.today()
    return [today + timedelta(days=i) for i in range(n)]

def normalize_text(s):
    return " ".join(s.strip().split())

def load_font(size=14):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size=size)
    except Exception:
        try:
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size=size)
        except Exception:
            return ImageFont.load_default()

def measure_text(font, text: str):
    """Return (width, height) compatible with Pillow ≥10."""
    try:
        bbox = font.getbbox(text)
        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]
        return width, height
    except Exception:
        return font.getsize(text)

def layout_text_in_box(draw, text, box_w, box_h, initial_font_size=16, min_font=8):
    """Auto-shrink text to fit inside a cell box."""
    font_size = initial_font_size
    while font_size >= min_font:
        font = load_font(font_size)
        avg_char_w = max(4, draw.textlength("abcdefghijklmnopqrstuvwxyz", font=font) / 26.0)
        max_chars = max(5, int(box_w / avg_char_w))
        raw_lines = []
        for paragraph in text.split("\n"):
            wrapped = wrap(paragraph, width=max_chars)
            if not wrapped:
                wrapped = [""]
            raw_lines.extend(wrapped)
        line_h = measure_text(font, "Ay")[1] + 2
        total_h = line_h * len(raw_lines)
        if total_h <= box_h:
            return font, raw_lines, line_h
        font_size -= 1
    # fallback smallest font
    font = load_font(min_font)
    line_h = measure_text(font, "Ay")[1] + 2
    raw_lines = wrap(text, width=max(5, int(box_w / 6)))
    return font, raw_lines[:max(1, int(box_h / line_h))], line_h

def build_grid_from_df(df: pd.DataFrame):
    days = upcoming_days(8)
    rows = MEAL_SLOTS
    mapping = {}
    if df is not None and not df.empty:
        for _, r in df.iterrows():
            key = (r["date"], r["meal_type"])
            mapping.setdefault(key, {}).setdefault(r["person"], []).append(str(r["food"]))
    grid = []
    for meal, t in rows:
        row_cells = []
        for d in days:
            per = mapping.get((d, meal), {})
            orf = per.get("Orfeas", [])
            ge = per.get("Giannis/Emmy", [])
            if orf and ge:
                bg = BG["both"]
            elif orf:
                bg = BG["Orfeas"]
            elif ge:
                bg = BG["Giannis/Emmy"]
            else:
                bg = BG["empty"]
            text = ""
            if orf:
                text += f"Orfeas: {', '.join(orf)}"
            if ge:
                if text:
                    text += "\n"
                text += f"Giannis/Emmy: {', '.join(ge)}"
            row_cells.append({"bg": bg, "text": text})
        grid.append({"label": f"{meal} ({t})", "cells": row_cells})
    return days, grid

# ==================== RENDERER ====================
def render_png_pillow(df, title="Meal Plan (Today + 7)", canvas_w=CANVAS_BASE_W, canvas_h=CANVAS_BASE_H):
    days, grid = build_grid_from_df(df)
    cols = len(days)
    rows = len(grid)

    margin = int(canvas_w * 0.03)
    left_col_w = int(canvas_w * 0.14)
    remaining_w = canvas_w - margin * 2 - left_col_w
    col_w = int(remaining_w / cols)

    header_h = int(canvas_h * 0.12)
    remaining_h = canvas_h - margin * 2 - header_h
    row_h = int(remaining_h / rows)

    img = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Title
    title_font = load_font(24)
    draw.text((canvas_w / 2, margin // 3), title, font=title_font, anchor="ma", fill=FONT_COLOR["header"])

    y0 = margin + int(margin * 0.2)
    header_top = y0
    x = margin

    # Left header
    draw.rectangle([x, header_top, x + left_col_w, header_top + header_h], fill=(230, 230, 230), outline=(0, 0, 0))
    lh_font = load_font(14)
    draw.text((x + left_col_w / 2, header_top + header_h / 2), "Meal / Time",
              font=lh_font, anchor="mm", fill=FONT_COLOR["header"])

    # Day headers
    for idx, d in enumerate(days):
        hx = x + left_col_w + idx * col_w
        draw.rectangle([hx, header_top, hx + col_w, header_top + header_h],
                       fill=(230, 230, 230), outline=(0, 0, 0))
        lines = [d.strftime("%a"), d.strftime("%d %b")]
        header_font = load_font(14)
        total_h = sum([measure_text(header_font, ln)[1] for ln in lines])
        start_y = header_top + (header_h - total_h) / 2
        for i, ln in enumerate(lines):
            draw.text((hx + col_w / 2, start_y + i * measure_text(header_font, ln)[1]),
                      ln, font=header_font, anchor="mm", fill=FONT_COLOR["header"])

    # Table cells
    for r_idx, row in enumerate(grid):
        ry = header_top + header_h + r_idx * row_h
        # Row label
        draw.rectangle([x, ry, x + left_col_w, ry + row_h],
                       fill=(242, 242, 242), outline=(0, 0, 0))
        label_font = load_font(12)
        draw.multiline_text((x + left_col_w / 2, ry + row_h / 2),
                            row["label"], font=label_font, anchor="mm",
                            align="center", fill=FONT_COLOR["header"])
        # Cells
        for c_idx, cell in enumerate(row["cells"]):
            cx = x + left_col_w + c_idx * col_w
            draw.rectangle([cx, ry, cx + col_w, ry + row_h],
                           fill=cell["bg"], outline=(200, 200, 200))
            if not cell["text"]:
                continue
            pad = 8
            box_w = col_w - pad * 2
            box_h = row_h - pad * 2
            font, lines, line_h = layout_text_in_box(draw, cell["text"], box_w, box_h, initial_font_size=14)
            start_x = cx + pad
            start_y = ry + pad
            for li, ln in enumerate(lines):
                color = (20, 20, 20)
                if ln.startswith("Orfeas:"):
                    color = FONT_COLOR["Orfeas"]
                elif ln.startswith("Giannis/Emmy:"):
                    color = FONT_COLOR["Giannis/Emmy"]
                draw.text((start_x, start_y + li * line_h), ln, font=font, fill=color)

    # Outer border
    draw.rectangle([margin - 2, header_top - 2,
                    margin - 2 + left_col_w + cols * col_w + 2,
                    header_top - 2 + header_h + rows * row_h + 2],
                   outline=(0, 0, 0), width=2)

    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

# ==================== STREAMLIT APP ====================
st.set_page_config(page_title="Weekly Meal Planner", layout="wide")
st.title("🥗 Weekly Meal Planner")

if "df" not in st.session_state:
    st.session_state.df = pd.DataFrame(columns=["date", "meal_type", "time", "person", "food"])

with st.form("add_meal"):
    c1, c2 = st.columns(2)
    with c1:
        d = st.date_input("Date", value=date.today())
    with c2:
        meal_type = st.selectbox("Meal Type", [m for m, _ in MEAL_SLOTS], index=0)
    t = dict(MEAL_SLOTS)[meal_type]
    who = st.radio("For who?", PEOPLE, horizontal=True)
    food = st.text_input("Food", placeholder="e.g., Oats + milk")
    submitted = st.form_submit_button("Add Meal")

    if submitted:
        if food.strip():
            new_row = {"date": d, "meal_type": meal_type, "time": t, "person": who, "food": normalize_text(food)}
            st.session_state.df = pd.concat([st.session_state.df, pd.DataFrame([new_row])], ignore_index=True)
            st.success("Meal added!")
        else:
            st.error("Please enter the food description.")

# Display current plan
if not st.session_state.df.empty:
    df = st.session_state.df.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    mask = df["date"].between(date.today(), date.today() + timedelta(days=7))
    df = df[mask].sort_values(["date", "time", "person"])
    st.dataframe(df, use_container_width=True)

if st.button("📤 Export Weekly PNG"):
    buf = render_png_pillow(st.session_state.df, title="Meal Plan (Today + 7)")
    st.image(buf, caption="Weekly Meal Plan", use_column_width=True)
    st.download_button("Download PNG", data=buf.getvalue(),
                       file_name="meal_plan_week.png", mime="image/png")
