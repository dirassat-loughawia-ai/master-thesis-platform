import re
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import os
import requests
import urllib.parse
import random
import string
from datetime import datetime
from io import BytesIO
import zipfile
from streamlit_gsheets import GSheetsConnection

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER
from reportlab.lib.utils import ImageReader

import arabic_reshaper
from bidi.algorithm import get_display
import qrcode

# --- 1. إعدادات الصفحة والـ RTL ---
st.set_page_config(
    page_title="منصة الإدارة البيداغوجية للقسم - جامعة الوادي",
    page_icon="🎓",
    layout="wide"
)

# رابط GitHub الخام الخاص بمستودعكم (يرجى استبدال USERNAME/REPOSITORY باسم المستودع والمستخدم لديك)
GITHUB_RAW_BASE_URL = "https://raw.githubusercontent.com/USERNAME/REPOSITORY/main/"

SPREADSHEET_ID = "1GvS4BE2WL18peY97GAfjRJz9LdZTCZYWlV7P-QsJpOQ"
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbwac5Pjjcp4g6shX03L2Kizo2vjDw4Mmn0DR5GxtT0E2zL0JAELU_ahbMdi5rbthKSsCA/exec"

SHEET_TEACHERS = "قائمة الأساتذة"
SHEET_ADMINS = "كلمات مرور المسؤولين"
SHEET_STUDENTS = "قوائم الطلبة"
SHEET_TITLES = "العناوين المسجلة"
SHEET_MOD_REQUESTS = "طلبات التعديل"
SHEET_FINAL_REGISTRATIONS = "التسجيلات النهائية"
SHEET_ATTEST_NUMBERS = "رقم الإفادة"
SHEET_PASS_REQUESTS = "طلب كلمات المرور"
SHEET_RASD_LOG = "سجل_رصد_النقاط"

SPECIALTIES = ["لسانيات عامة", "أدب عربي حديث ومعاصر", "نقد حديث معاصر", "شعبي"]
DAYS_OF_WEEK = ["السبت", "الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس"]

MASTER_SUPER_PASS = "0675604874"
ATTESTATION_PASS = "20262027"
SYS_ADMIN_PASS = "0675604874"
REGISTRATION_UNLOCK_PASS = "112026"
PV_UNLOCK_PASS = "20262027"

SPEC_SUFFIX_MAP = {
    "لسانيات عامة": "_ling",
    "أدب عربي حديث ومعاصر": "_hadith",
    "نقد حديث معاصر": "_nakd",
    "شعبي": "_chabi"
}

# --- 2. كود عداد الزوار ---
AMAZING_COUNTER_HTML = """
<div style="text-align: center; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; direction: rtl;">
    <div style="font-size: 1.15rem; font-weight: bold; color: #1e3a8a; margin-bottom: 8px;">
        أستاذنا الفاضل، مرحبا بك في منصتك... صل على النبي، أنت الزائر رقم:
    </div>
    <div style="pointer-events: none; cursor: default; display: inline-block;">
        <img border="0" src="http://cc.amazingcounters.com/counter.php?i=3202262&c=9607099" alt="AmazingCounters.com" style="pointer-events: none; cursor: default;">
    </div>
</div>
"""

def prevent_sleep_mode():
    st.markdown("""
        <script>
            function keepAlive() { fetch(window.location.href); }
            setInterval(keepAlive, 300000);
        </script>
    """, unsafe_allow_html=True)

prevent_sleep_mode()

try:
    conn = st.connection("gsheets", type=GSheetsConnection)
except Exception:
    conn = None

def clean_df_columns(df):
    if not df.empty:
        df = df.fillna("").astype(str)
        df.columns = [str(col).strip() for col in df.columns]
        for col in df.columns:
            df[col] = df[col].astype(str).str.strip()
    return df

def load_data_from_sheet(worksheet_name):
    st.cache_data.clear()
    if conn is not None:
        try:
            df = conn.read(worksheet=worksheet_name, ttl=0)
            if not df.empty:
                return clean_df_columns(df)
        except Exception:
            pass

    try:
        encoded_name = urllib.parse.quote(worksheet_name.strip())
        url = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq?tqx=out:csv&sheet={encoded_name}"
        df = pd.read_csv(url, encoding='utf-8')
        return clean_df_columns(df)
    except Exception:
        return pd.DataFrame()

def send_payload_to_script(payload):
    try:
        response = requests.post(WEB_APP_URL, json=payload, timeout=20, allow_redirects=True)
        st.cache_data.clear()
        if response.status_code == 200:
            try:
                res_j = response.json()
                if res_j.get("status") == "success":
                    return True
                else:
                    st.error(f"رد السيرفر: {res_j}")
                    return False
            except Exception:
                st.error("⚠️ السيرفر لم يُرجع استجابة JSON صحيحة. تأكد من نشر إصدار جديد (New Version) في Apps Script.")
                return False
        return False
    except Exception as e:
        st.error(f"خطأ في الاتصال السحابي: {e}")
        return False
def generate_random_code():
    letters = ''.join(random.choices(string.ascii_uppercase, k=4))
    digits = ''.join(random.choices(string.digits, k=4))
    return f"{letters}-{digits}"

def reshape_arabic(text):
    if text is None or pd.isna(text):
        return ""
    txt_str = str(text).strip()
    if txt_str == "" or txt_str.lower() in ["nan", "none", "null"]:
        return ""
    reshaped_text = arabic_reshaper.reshape(txt_str)
    return get_display(reshaped_text)

def extract_title_from_row(row_series):
    if len(row_series) >= 8:
        val_idx7 = str(row_series.iloc[7]).strip()
        if val_idx7 and val_idx7.lower() != 'nan':
            return val_idx7
            
    for col_name, val in row_series.items():
        col_str = str(col_name).strip()
        val_str = str(val).strip()
        if ("عنوان" in col_str or "العنوان" in col_str) and val_str and val_str.lower() != 'nan':
            return val_str

    return "عنوان المذكرة"

def extract_teacher_from_row(row_series):
    for col_name, val in row_series.items():
        col_str = str(col_name).strip()
        val_str = str(val).strip()
        if ("أستاذ" in col_str or "استاذ" in col_str or "المشرف" in col_str) and val_str and val_str.lower() != 'nan':
            return val_str
    if len(row_series) >= 2:
        return str(row_series.iloc[1]).strip()
    return "اسم الأستاذ"

def extract_spec_from_row(row_series):
    for col_name, val in row_series.items():
        col_str = str(col_name).strip()
        val_str = str(val).strip()
        if ("تخصص" in col_str or "التخصص" in col_str) and val_str and val_str.lower() != 'nan':
            return val_str
    if len(row_series) >= 3:
        return str(row_series.iloc[2]).strip()
    return "لسانيات عامة"

def extract_students_data_from_row(row_series):
    st1_val, reg1_val, st2_val, reg2_val = "", "", "", ""
    
    if len(row_series) >= 7:
        st1_val = str(row_series.iloc[3]).strip()
        reg1_val = str(row_series.iloc[4]).strip()
        st2_val = str(row_series.iloc[5]).strip()
        reg2_val = str(row_series.iloc[6]).strip()
    else:
        for col_name, val in row_series.items():
            c_str = str(col_name).strip()
            v_str = str(val).strip()
            if "طالب" in c_str and "1" in c_str:
                st1_val = v_str
            elif "تسجيل" in c_str and "1" in c_str:
                reg1_val = v_str
            elif "طالب" in c_str and "2" in c_str:
                st2_val = v_str
            elif "تسجيل" in c_str and "2" in c_str:
                reg2_val = v_str

    st1_cleaned = st1_val if st1_val.lower() not in ["nan", "none", "null"] else ""
    reg1_cleaned = reg1_val if reg1_val.lower() not in ["nan", "none", "null"] else ""
    st2_cleaned = st2_val if st2_val.lower() not in ["nan", "none", "null", "---", "لا يوجد / خيار فردي"] else ""
    reg2_cleaned = reg2_val if reg2_val.lower() not in ["nan", "none", "null"] else ""

    st1_full = f"{st1_cleaned} (رقم التسجيل: {reg1_cleaned})" if reg1_cleaned else st1_cleaned
    st2_full = f"{st2_cleaned} (رقم التسجيل: {reg2_cleaned})" if (st2_cleaned and reg2_cleaned) else st2_cleaned

    return st1_full, st2_full, st1_cleaned, reg1_cleaned, st2_cleaned, reg2_cleaned

def get_registered_titles_set():
    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
    reg_set = set()
    if not df_final.empty:
        for _, r in df_final.iterrows():
            t_val = extract_title_from_row(r)
            if t_val:
                reg_set.add(t_val.strip().lower())
    return reg_set

def get_requested_mod_titles_set(teacher_name):
    df_mod = load_data_from_sheet(SHEET_MOD_REQUESTS)
    mod_set = set()
    if not df_mod.empty:
        t_col = [c for c in df_mod.columns if "أستاذ" in c or "استاذ" in c or "الأستاذ" in c]
        orig_col = [c for c in df_mod.columns if "أصلي" in c or "اصلي" in c or "العنوان" in c]
        if t_col and orig_col:
            for _, r in df_mod.iterrows():
                if str(r[t_col[0]]).strip() == str(teacher_name).strip():
                    orig_val = str(r[orig_col[0]]).strip().lower()
                    if orig_val:
                        mod_set.add(orig_val)
    return mod_set

def get_teacher_titles_status(teacher_name, specialty):
    df_titles = load_data_from_sheet(SHEET_TITLES)
    registered_titles_set = get_registered_titles_set()
    
    all_titles_info = []
    approved_only = []
    unapproved_only = []
    
    if df_titles.empty:
        return all_titles_info, approved_only, unapproved_only

    for i in range(0, len(df_titles.columns) - 2, 3):
        t_col = df_titles.columns[i]
        tch_col = df_titles.columns[i+1]
        dec_col = df_titles.columns[i+2]
        
        col_lower = str(t_col).lower()
        spec_match = False
        if "لسانيات" in specialty and "لسانيات" in col_lower:
            spec_match = True
        elif "أدب" in specialty and "أدب" in col_lower:
            spec_match = True
        elif "نقد" in specialty and "نقد" in col_lower:
            spec_match = True
        elif "شعبي" in specialty and "شعبي" in col_lower:
            spec_match = True
        elif len(df_titles.columns) <= 6:
            spec_match = True

        if spec_match:
            for _, r in df_titles.iterrows():
                t_val = str(r[t_col]).strip()
                tch_val = str(r[tch_col]).strip()
                dec_val = str(r[dec_col]).strip()
                
                if tch_val == str(teacher_name).strip() and t_val and t_val.lower() != 'nan':
                    t_val_lower = t_val.lower()
                    dec_display = dec_val if dec_val else "قيد الدراسة"
                    
                    if dec_val.lower() == "مقبول":
                        status_tag = "🟢 مقبول"
                        if t_val_lower not in registered_titles_set:
                            approved_only.append(t_val)
                    else:
                        status_tag = f"🟡/🔴 {dec_display}"
                        unapproved_only.append(t_val)
                        
                    all_titles_info.append({
                        "عنوان المذكرة": t_val,
                        "قرار الخبرة": status_tag
                    })
                    
    return all_titles_info, list(set(approved_only)), list(set(unapproved_only))

def get_next_attestation_number(teacher_name):
    df_att = load_data_from_sheet(SHEET_ATTEST_NUMBERS)
    if not df_att.empty:
        t_col = [c for c in df_att.columns if "أستاذ" in c or "استاذ" in c]
        if t_col:
            matched = df_att[df_att[t_col[0]].astype(str).str.strip() == str(teacher_name).strip()]
            if not matched.empty and "رقم الإفادة" in matched.columns:
                return str(matched["رقم الإفادة"].values[0])

    att_code = generate_random_code()
    row_data = {"اسم الأستاذ": teacher_name, "رقم الإفادة": att_code, "تاريخ الإصدار": datetime.now().strftime("%Y-%m-%d %H:%M")}
    payload = {"action": "append", "sheet_name": SHEET_ATTEST_NUMBERS, "row_data": list(row_data.values())}
    send_payload_to_script(payload)
    return att_code

def save_data_to_sheet(row_data_dict, worksheet_name):
    if worksheet_name == SHEET_FINAL_REGISTRATIONS:
        ordered_keys = ["رمز الاستمارة", "اسم الأستاذ", "تخصص الطالب", "اسم الطالب 1", "رقم تسجيل 1", "اسم الطالب 2", "رقم تسجيل 2", "عنوان المذكرة", "تاريخ التسجيل", "كود التحقق"]
        row_values = [str(row_data_dict.get(k, "")).strip() for k in ordered_keys]
    else:
        row_values = [str(v).strip() for v in row_data_dict.values()]

    payload = {"action": "append", "sheet_name": worksheet_name, "row_data": row_values}
    return send_payload_to_script(payload)

def delete_registration_from_sheet(key_identifier):
    payload = {"action": "delete_row", "sheet_name": SHEET_FINAL_REGISTRATIONS, "key_val": str(key_identifier).strip()}
    return send_payload_to_script(payload)

def update_title_in_sheets_after_approval(teacher_name, orig_title, new_title):
    payload = {
        "action": "update_title_everywhere",
        "teacher": str(teacher_name).strip(),
        "orig_title": str(orig_title).strip(),
        "new_title": str(new_title).strip()
    }
    return send_payload_to_script(payload)

def update_mod_request_status_in_sheet(orig_title, status, handler, teacher_name="", new_title=""):
    payload = {
        "action": "update_status",
        "sheet_name": SHEET_MOD_REQUESTS,
        "orig_title": str(orig_title).strip(),
        "status": str(status).strip(),
        "handler": str(handler).strip()
    }
    success = send_payload_to_script(payload)
    if success and "مقبول" in status and teacher_name and new_title:
        update_title_in_sheets_after_approval(teacher_name, orig_title, new_title)
    return success

def update_teacher_password_in_sheet(teacher_name, new_password):
    payload = {
        "action": "update_teacher_password",
        "sheet_name": SHEET_TEACHERS,
        "teacher_name": str(teacher_name).strip(),
        "new_password": str(new_password).strip()
    }
    return send_payload_to_script(payload)

SHEET_SURVEILLANCE = "جدول_المراقبة"
SHEET_SURV_VIEWS = "الاطلاع_على_المراقبة"
SHEET_EXAMS_INFO = "بيانات_الامتحانات"
ADMIN_EXAM_PASS = "admin2027"  # كلمة مرور رئيس القسم لفتح لوحة المتابعة

TIME_SLOTS_MAP = {
    "1": "\u200e08:30 - 10:00\u200e",
    "2": "\u200e10:15 - 11:45\u200e",
    "3": "\u200e12:00 - 13:30\u200e"
}

import re

def normalize_room_key(room_str):
    """استخراج المعرّف الجوهري للقاعة أو المدرج بدون الخلط بين حرف الجيم في كلمة 'مدرج' وحرف المدرج"""
    s = str(room_str).strip()
    if not s or s == "—":
        return ""
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    # إزالة الأقواس والرموز الزائدة
    s_clean = s.replace("(", " ").replace(")", " ").replace("-", " ").replace(".", " ")

    # 1. إذا كان مدرجاً: نحذف كلمة 'مدرج' أولاً حتى لا يلتبس حرف 'ج' في آخر كلمة مدرج!
    if "مدرج" in s_clean:
        after_word = s_clean.replace("مدرج", "").strip()
        for letter in ["ا", "ب", "ج", "د", "ه", "و"]:
            if letter in after_word:
                return f"مدرج_{letter}"
        return f"مدرج_{after_word}"

    # 2. إذا كانت قاعة مرقمة: نستخرج الرقم المجرد (مثلاً 'قاعة 05' أو '05' -> '5')
    nums = re.findall(r'\d+', s_clean)
    if nums:
        return str(int(nums[0]))

    # 3. إذا كُتب حرف واحد فقط مثل 'أ' أو 'ج'
    if s_clean.strip() in ["ا", "ب", "ج", "د", "ه", "و"]:
        return f"مدرج_{s_clean.strip()}"

    return " ".join(s_clean.split())

def build_exams_lookup_dict(df_exams):
    """بناء قاموس مرن للبحث عن تفاصيل الامتحان مع معالجة صيغ الأفواج (1+2، 1-2) واستعادتها من التواريخ"""
    lookup = {}
    if df_exams.empty:
        return lookup

    df_exams = df_exams.copy()
    df_exams.columns = [str(c).strip() for c in df_exams.columns]

    def find_col(keywords, exact_fallbacks=None):
        for c in df_exams.columns:
            c_norm = c.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").lower()
            if any(k in c_norm for k in keywords):
                return c
        if exact_fallbacks:
            for c in df_exams.columns:
                if c.strip().lower() in exact_fallbacks:
                    return c
        return None

    col_day = find_col(["يوم"]) or "اليوم"
    col_slot = find_col(["حصه", "توقيت", "فتره"]) or "الحصة"
    col_room = find_col(["قاعه", "مدرج", "مكان"]) or "القاعة"
    col_level = find_col(["مستوي", "تخصص", "سنه"])
    col_group = find_col(["فوج", "افواج", "مجموعه", "مجموعات", "group", "groupe"], exact_fallbacks=["ف", "g", "gr"])
    col_subj = find_col(["مقياس", "ماده"])
    col_prof = find_col(["استاذ", "مسؤول"])

    def clean_group_val(val):
        if pd.isna(val):
            return "—"
        s = str(val).strip()
        # إزالة رموز الاتجاه الخفية التي يضيفها الإكسل/الشيت أحياناً
        for ch in ["\u200e", "\u200f", "\u202a", "\u202b", "\u202c"]:
            s = s.replace(ch, "")
        s = s.strip()
        if not s or s.lower() in ["nan", "none", ""]:
            return "—"
        if s.endswith(".0"):
            s = s[:-2]
        # إذا حوّل Google Sheets الصيغة "1-2" تلقائياً إلى تاريخ مثل "2026-02-01" أو "01/02/2026"
        m_date = re.match(r'^20\d{2}-0?(\d{1,2})-0?(\d{1,2})', s)
        if m_date:
            return f"{m_date.group(2)}-{m_date.group(1)}"
        m_slash = re.match(r'^0?(\d{1,2})/0?(\d{1,2})/20\d{2}$', s)
        if m_slash:
            return f"{m_slash.group(1)}-{m_slash.group(2)}"
        return s

    def clean_text_val(val):
        if pd.isna(val):
            return "—"
        s = str(val).strip()
        return s if s and s.lower() not in ["nan", "none"] else "—"

    for _, r in df_exams.iterrows():
        day_raw = str(r.get(col_day, "")).strip()
        day_base = day_raw.split()[0] if day_raw else ""

        slot_raw = str(r.get(col_slot, "")).strip().replace("أ", "ا").replace("إ", "ا")
        slot_nums = re.findall(r'\d+', slot_raw)
        if slot_nums:
            slot = slot_nums[0]
        elif "اول" in slot_raw:
            slot = "1"
        elif "ثان" in slot_raw:
            slot = "2"
        elif "ثالث" in slot_raw:
            slot = "3"
        else:
            slot = slot_raw

        room = normalize_room_key(r.get(col_room, ""))
        if not day_base or not slot or not room:
            continue

        key = (normalize_ar_day(day_base), slot, room)
        new_grp = clean_group_val(r.get(col_group)) if col_group else "—"
        new_lvl = clean_text_val(r.get(col_level)) if col_level else "—"
        new_subj = clean_text_val(r.get(col_subj)) if col_subj else "—"
        new_prof = clean_text_val(r.get(col_prof)) if col_prof else "—"

        # إذا تكررت نفس القاعة في نفس الحصة (مثلاً صف للفوج 1 وصف للفوج 2)، ندمج الفوجين تلقائياً
        if key in lookup:
            old_grp = lookup[key]["group"]
            if new_grp != "—" and old_grp != "—" and new_grp not in old_grp:
                lookup[key]["group"] = f"{old_grp} + {new_grp}"
            elif old_grp == "—" and new_grp != "—":
                lookup[key]["group"] = new_grp
        else:
            lookup[key] = {
                "level": new_lvl,
                "group": new_grp,
                "subject": new_subj,
                "prof": new_prof
            }

    return lookup
    
    def get_daily_invigilators_report(df_surv, target_period_num, target_day_base):
    """استخراج قائمة الأساتذة الحراس ليوم محدد بدون الخلط مع سنة 2027"""
    if df_surv.empty:
        return []

    df_surv = df_surv.copy()
    df_surv.columns = [str(c).strip() for c in df_surv.columns]

    guard_col = "الحارس" if "الحارس" in df_surv.columns else df_surv.columns[1]
    period_col = "الأسبوع" if "الأسبوع" in df_surv.columns else df_surv.columns[-1]

    day_clean = str(target_day_base).strip().split()[0]
    day_clean = day_clean.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    day_core = day_clean[2:] if day_clean.startswith("ال") else day_clean

    daily_list = []

    for _, row in df_surv.iterrows():
        t_name = str(row[guard_col]).strip() if pd.notna(row[guard_col]) else ""
        if not t_name or t_name.lower() in ["nan", "none"]:
            continue

        # إزالة سنة 2027 قبل فحص رقم الفترة حتى لا يلتبس الرقم 2 في 2027 مع الفترة الثانية
        raw_p = str(row[period_col]).strip() if pd.notna(row[period_col]) else ""
        raw_p_norm = raw_p.replace("2027", "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")

        if "ثاني" in raw_p_norm or "07" in raw_p_norm or "13" in raw_p_norm:
            row_p_num = "2"
        else:
            row_p_num = "1"

        if row_p_num != str(target_period_num):
            continue

        slots_rooms = {"1": "—", "2": "—", "3": "—"}
        has_duty = False

        for col in df_surv.columns:
            if col in ["الرقم", guard_col, period_col]:
                continue
            col_norm = col.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
            if col_norm and col_norm[-1] in ["1", "2", "3"]:
                slot_digit = col_norm[-1]
                col_day_part = col_norm[:-1].strip()
                col_day_core = col_day_part[2:] if col_day_part.startswith("ال") else col_day_part

                if col_day_core == day_core:
                    val = str(row[col]).strip() if pd.notna(row[col]) else ""
                    if val and val.lower() not in ["nan", "none", "-", "—", "/"]:
                        slots_rooms[slot_digit] = " ".join(val.split())
                        has_duty = True

        if has_duty:
            daily_list.append({
                "الأستاذ الحارس": t_name,
                "الحصة 1": slots_rooms["1"],
                "الحصة 2": slots_rooms["2"],
                "الحصة 3": slots_rooms["3"]
            })

    return daily_list
def generate_daily_followup_html(period_label, full_date_label, daily_list, slot_filter="جميع الحصص"):
    """توليد نسخة قابلة للطباعة (PDF) لجدول متابعة الحراسة اليومي حسب الحصة المختارة"""
    if slot_filter == "الحصة 1":
        cols_to_show = [("الحصة 1", "الحصة 1<br>\u200e08:30 - 10:00\u200e")]
    elif slot_filter == "الحصة 2":
        cols_to_show = [("الحصة 2", "الحصة 2<br>\u200e10:15 - 11:45\u200e")]
    elif slot_filter == "الحصة 3":
        cols_to_show = [("الحصة 3", "الحصة 3<br>\u200e12:00 - 13:30\u200e")]
    else:
        cols_to_show = [
            ("الحصة 1", "الحصة 1<br>\u200e08:30 - 10:00\u200e"),
            ("الحصة 2", "الحصة 2<br>\u200e10:15 - 11:45\u200e"),
            ("الحصة 3", "الحصة 3<br>\u200e12:00 - 13:30\u200e")
        ]

    dynamic_th = "".join([f"<th>{lbl}</th>" for _, lbl in cols_to_show])
    rows_html = ""
    for idx, item in enumerate(daily_list, start=1):
        dynamic_td = "".join([f"<td>{item[col_key]}</td>" for col_key, _ in cols_to_show])
        rows_html += f"""
        <tr>
            <td>{idx}</td>
            <td style="text-align:right; font-weight:bold;">{item['الأستاذ الحارس']}</td>
            {dynamic_td}
            <td style="width:20%;"></td>
        </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <title>متابعة الحراسة - {full_date_label}</title>
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&display=swap');
            body {{ font-family: 'Amiri', Arial, sans-serif; padding: 20px; direction: rtl; color: #000; }}
            .header {{ text-align: center; border-bottom: 2px solid #000; padding-bottom: 10px; margin-bottom: 15px; }}
            .header h3, .header h4 {{ margin: 2px 0; }}
            .title {{ text-align: center; font-size: 20px; font-weight: bold; margin: 10px 0; text-decoration: underline; }}
            .sub {{ text-align: center; font-size: 16px; margin-bottom: 15px; font-weight: bold; }}
            table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
            th, td {{ border: 1px solid #000; padding: 8px; text-align: center; }}
            th {{ background-color: #e2e8f0; }}
            .sign {{ margin-top: 30px; text-align: left; padding-left: 50px; font-weight: bold; font-size: 16px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h4>الجمهورية الجزائرية الديمقراطية الشعبية</h4>
            <h4>وزارة التعليم العالي والبحث العلمي</h4>
            <h3>جامعة الشهيد حمه لخضر - الوادي</h3>
            <h4>كلية الآداب واللغات - قسم اللغة والأدب العربي</h4>
        </div>
        <div class="title">ورقة متابعة وحضور الأساتذة الحراس للامتحانات النهائية</div>
        <div class="sub">{period_label} — اليوم: {full_date_label} — التصفية: {slot_filter} (العدد: {len(daily_list)})</div>
        <table>
            <thead>
                <tr>
                    <th style="width:6%;">الرقم</th>
                    <th style="width:28%;">اسم الأستاذ(ة) الحارس(ة)</th>
                    {dynamic_th}
                    <th style="width:20%;">التوقيع / ملاحظة</th>
                </tr>
            </thead>
            <tbody>{rows_html}</tbody>
        </table>
        <div class="sign">رئيس القسم</div>
    </body>
    </html>
    """
    return html.encode("utf-8")

def get_room_sort_key(room_str):
    """مفتاح ترتيب ذكي: المدرجات أولاً (أ، ب، ج، د...) ثم القاعات مرتبة رقمياً (5، 6، 7...)"""
    s = str(room_str).strip()
    if not s or s == "—":
        return (2, 9999, s)
    s_norm = s.replace("(", "").replace(")", "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    # 1. المدرجات أولاً
    if "مدرج" in s_norm:
        letters_order = {"ا": 1, "ب": 2, "ج": 3, "د": 4, "ه": 5, "و": 6}
        for ch, rank in letters_order.items():
            if ch in s_norm.replace("مدرج", ""):
                return (0, rank, s)
        return (0, 99, s)
    # 2. القاعات مرتبة رقمياً
    nums = re.findall(r'\d+', s_norm)
    if nums:
        return (1, int(nums[0]), s)
    return (1, 999, s)


def sort_daily_guards_by_venue(daily_list, slot_filter="جميع الحصص"):
    """ترتيب قائمة الحراس حسب المكان: المدرجات أولاً ثم القاعات مرتبة تصاعدياً"""
    def row_sort_key(item):
        if slot_filter in ["الحصة 1", "الحصة 2", "الحصة 3"]:
            return (get_room_sort_key(item[slot_filter]), item["الأستاذ الحارس"])
        # في حالة عرض جميع الحصص، نرتب حسب أول حصة يشغلها الأستاذ في اليوم
        for s_col in ["الحصة 1", "الحصة 2", "الحصة 3"]:
            if item[s_col] != "—":
                return (get_room_sort_key(item[s_col]), item["الأستاذ الحارس"])
        return ((2, 9999, "—"), item["الأستاذ الحارس"])

    return sorted(daily_list, key=row_sort_key)


def build_answer_sheets_handover_report(raw_daily_guards, target_day_base, slot_digit, exams_lookup):
    """بناء بيانات محضر استلام أوراق الإجابة مع دمج حراس المدرجات واستيراد بيانات الامتحان"""
    slot_col = f"الحصة {slot_digit}"
    day_clean = str(target_day_base).strip().split()[0]
    day_norm = normalize_ar_day(day_clean)

    # تجميع الحراس حسب المكان (القاعة أو المدرج)
    venue_groups = {}
    for g in raw_daily_guards:
        room_val = g.get(slot_col, "—")
        if not room_val or room_val == "—":
            continue
        r_key = normalize_room_key(room_val)
        if r_key not in venue_groups:
            venue_groups[r_key] = {
                "display_room": room_val,
                "guards": []
            }
        if g["الأستاذ الحارس"] not in venue_groups[r_key]["guards"]:
            venue_groups[r_key]["guards"].append(g["الأستاذ الحارس"])

    # ترتيب الأماكن: المدرجات أولاً ثم القاعات مرتبة
    sorted_keys = sorted(venue_groups.keys(), key=lambda k: get_room_sort_key(venue_groups[k]["display_room"]))

    handover_rows = []
    for r_key in sorted_keys:
        grp = venue_groups[r_key]
        disp_room = grp["display_room"]
        guards_list = grp["guards"]

        # دمج أسماء حراس المدرجات بفاصلة منقوطة، وإبقاء حارس القاعة منفرداً
        guards_formatted = " ؛ ".join(guards_list)

        # استيراد بيانات الامتحان من ورقة بيانات_الامتحانات
        exam_info = exams_lookup.get((day_norm, str(slot_digit), r_key), {})

        handover_rows.append({
            "المدرج / القاعة": disp_room,
            "المستوى والتخصص": exam_info.get("level", "—"),
            "الفوج": exam_info.get("group", "—"),
            "المقياس": exam_info.get("subject", "—"),
            "أستاذ المقياس": exam_info.get("prof", "—"),
            "الأساتذة الحراس": guards_formatted
        })

    return handover_rows


def generate_handover_printable_html(period_label, full_date_label, slot_label, handover_rows):
    """توليد نسخة قابلة للطباعة (PDF) لمحضر استلام أوراق الإجابة"""
    time_map = {
        "الحصة 1": "\u200e08:30 - 10:00\u200e",
        "الحصة 2": "\u200e10:15 - 11:45\u200e",
        "الحصة 3": "\u200e12:00 - 13:30\u200e"
    }
    slot_time = time_map.get(slot_label, "")

    rows_html = ""
    for idx, r in enumerate(handover_rows, start=1):
        rows_html += f"""
        <tr>
            <td>{idx}</td>
            <td style="font-weight:bold;">{r['المدرج / القاعة']}</td>
            <td>{r['المستوى والتخصص']}</td>
            <td>{r['الفوج']}</td>
            <td style="font-weight:bold;">{r['المقياس']}</td>
            <td>{r['أستاذ المقياس']}</td>
            <td style="text-align:right; line-height:1.6;">{r['الأساتذة الحراس']}</td>
            <td style="width:13%;"></td>
        </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <title>محضر استلام أوراق الإجابة - {full_date_label}</title>
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&display=swap');
            body {{ font-family: 'Amiri', Arial, sans-serif; padding: 18px; direction: rtl; color: #000; }}
            .header {{ text-align: center; border-bottom: 2px solid #000; padding-bottom: 8px; margin-bottom: 12px; }}
            .header h3, .header h4 {{ margin: 2px 0; }}
            .title {{ text-align: center; font-size: 20px; font-weight: bold; margin: 8px 0; text-decoration: underline; }}
            .sub {{ text-align: center; font-size: 15px; margin-bottom: 14px; font-weight: bold; }}
            table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
            th, td {{ border: 1px solid #000; padding: 7px 6px; text-align: center; }}
            th {{ background-color: #e2e8f0; }}
            .sign {{ margin-top: 25px; display: flex; justify-content: space-between; padding: 0 40px; font-weight: bold; font-size: 15px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h4>الجمهورية الجزائرية الديمقراطية الشعبية</h4>
            <h4>وزارة التعليم العالي والبحث العلمي</h4>
            <h3>جامعة الشهيد حمه لخضر - الوادي</h3>
            <h4>كلية الآداب واللغات - قسم اللغة والأدب العربي</h4>
        </div>
        <div class="title">محضر استلام أوراق الإجابة للامتحانات النهائية</div>
        <div class="sub">{period_label} — اليوم: {full_date_label} — {slot_label} ({slot_time})</div>
        <table>
            <thead>
                <tr>
                    <th style="width:4%;">الرقم</th>
                    <th style="width:10%;">المدرج / القاعة</th>
                    <th style="width:18%;">المستوى والتخصص</th>
                    <th style="width:7%;">الفوج</th>
                    <th style="width:15%;">المقياس</th>
                    <th style="width:12%;">أستاذ المقياس</th>
                    <th style="width:21%;">الأساتذة الحراس</th>
                    <th style="width:13%;">التوقيع / عدد الأوراق</th>
                </tr>
            </thead>
            <tbody>{rows_html}</tbody>
        </table>
        <div class="sign">
            <span>لجنة متابعة الامتحانات</span>
            <span>رئيس القسم</span>
        </div>
    </body>
    </html>
    """
    return html.encode("utf-8")
# ملاحظة: أضفنا علامة الاتجاه LRM (\u200e) لمنع انعكاس الأرقام في المتصفح العربي
TIME_SLOTS_MAP = {
    "1": "\u200e08:00 - 09:30\u200e",
    "2": "\u200e09:45 - 11:15\u200e",
    "3": "\u200e11:30 - 13:00\u200e"
}

# ترتيب الأيام وتواريخها حسب الفترة
PERIOD_1_DAYS = [
    ("الأحد", "الأحد 03 جانفي 2027م"),
    ("الاثنين", "الاثنين 04 جانفي 2027م"),
    ("الثلاثاء", "الثلاثاء 05 جانفي 2027م"),
    ("الأربعاء", "الأربعاء 06 جانفي 2027م")
]

PERIOD_2_DAYS = [
    ("الخميس", "الخميس 07 جانفي 2027م"),
    ("السبت", "السبت 09 جانفي 2027م"),
    ("الأحد", "الأحد 10 جانفي 2027م"),
    ("الاثنين", "الاثنين 11 جانفي 2027م"),
    ("الأربعاء", "الأربعاء 13 جانفي 2027م")
]

def normalize_ar_day(text):
    t = str(text).strip()
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    return t

def parse_teacher_surveillance(df_surv, teacher_name):
    if df_surv.empty:
        return []

    guard_col = None
    period_col = None
    for c in df_surv.columns:
        c_str = str(c).strip()
        if "حارس" in c_str or "أستاذ" in c_str or "استاذ" in c_str:
            guard_col = c
        if "فترة" in c_str or "أسبوع" in c_str or "اسبوع" in c_str:
            period_col = c

    # إذا لم يُسمَّ العمود الأخير بعنوان واضح، نأخذ آخر عمود في الجدول
    if not period_col and len(df_surv.columns) > 2:
        last_c = str(df_surv.columns[-1]).strip()
        if not any(last_c.endswith(d) for d in ["1", "2", "3"]):
            period_col = df_surv.columns[-1]

    if not guard_col:
        return []

    match_rows = df_surv[df_surv[guard_col].astype(str).str.strip() == str(teacher_name).strip()]
    if match_rows.empty:
        return []

    weeks_data = []

    for _, row in match_rows.iterrows():
        raw_period = str(row[period_col]).strip() if (period_col and pd.notna(row[period_col])) else ""
        is_period_2 = ("ثاني" in raw_period or "الثانية" in raw_period or "2" in raw_period)
        
        if is_period_2:
            period_label = raw_period if raw_period else "الفترة الثانية"
            target_days = PERIOD_2_DAYS
        else:
            period_label = raw_period if raw_period else "الفترة الأولى"
            target_days = PERIOD_1_DAYS

        # استخراج جميع الحصص من صف الأستاذ وتخزينها بمفتاح (اسم اليوم الموحد، رقم الحصة)
        extracted_slots = {}
        for col in df_surv.columns:
            col_str = str(col).strip()
            if col == guard_col or col == period_col or "رقم" in col_str:
                continue

            slot_num = ""
            day_part = col_str
            for digit in ["1", "2", "3"]:
                if col_str.endswith(digit):
                    slot_num = digit
                    day_part = col_str[:-1].strip()
                    break

            if not slot_num:
                continue

            room_val = str(row[col]).strip() if pd.notna(row[col]) else ""
            if room_val and room_val.lower() not in ["nan", "none", "-", "—", "/"]:
                room_clean = " ".join(room_val.split())
                extracted_slots[(normalize_ar_day(day_part), slot_num)] = room_clean

        grid_rows = []
        total_sessions = 0

        # بناء الجدول وفق الترتيب الزمني المحدد للفترة (الخميس أولاً في الفترة الثانية)
        for day_key, full_date_label in target_days:
            norm_k = normalize_ar_day(day_key)
            s1 = extracted_slots.get((norm_k, "1"), "—")
            s2 = extracted_slots.get((norm_k, "2"), "—")
            s3 = extracted_slots.get((norm_k, "3"), "—")

            for s in [s1, s2, s3]:
                if s != "—":
                    total_sessions += 1

            # عرض الأيام التي لدى الأستاذ فيها حراسة (أو كل أيام الفترة)
            if s1 != "—" or s2 != "—" or s3 != "—":
                grid_rows.append({
                    "اليوم والتاريخ": full_date_label,
                    "s1": s1,
                    "s2": s2,
                    "s3": s3
                })

        weeks_data.append({
            "week_label": period_label,
            "total_sessions": total_sessions,
            "grid_rows": grid_rows
        })

    return weeks_data


def generate_surveillance_printable_html(teacher_name, weeks_data):
    sections_html = ""
    grand_total = sum(w["total_sessions"] for w in weeks_data)

    for w_info in weeks_data:
        if not w_info["grid_rows"]:
            continue
        rows_html = ""
        for item in w_info["grid_rows"]:
            c1, c2, c3 = item["s1"], item["s2"], item["s3"]
            rows_html += f"""
            <tr>
                <td class="day-cell">{item['اليوم والتاريخ']}</td>
                <td class="{'active-cell' if c1 != '—' else 'empty-cell'}">{c1}</td>
                <td class="{'active-cell' if c2 != '—' else 'empty-cell'}">{c2}</td>
                <td class="{'active-cell' if c3 != '—' else 'empty-cell'}">{c3}</td>
            </tr>
            """

        sections_html += f"""
        <div class="week-title">📌 {w_info['week_label']} (عدد الحصص: {w_info['total_sessions']})</div>
        <table>
            <thead>
                <tr>
                    <th style="width: 28%;">اليوم والتاريخ</th>
                    <th style="width: 24%;">الحصة 1<br><span style="font-size:13px; font-weight:normal;">\u200e08:00 - 09:30\u200e</span></th>
                    <th style="width: 24%;">الحصة 2<br><span style="font-size:13px; font-weight:normal;">\u200e09:45 - 11:15\u200e</span></th>
                    <th style="width: 24%;">الحصة 3<br><span style="font-size:13px; font-weight:normal;">\u200e11:30 - 13:00\u200e</span></th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
        """

    html_content = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <title>جدول مراقبة - {teacher_name}</title>
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&display=swap');
            body {{ font-family: 'Amiri', 'Traditional Arabic', Arial, sans-serif; padding: 25px; color: #000; direction: rtl; }}
            .header {{ text-align: center; line-height: 1.6; border-bottom: 2px solid #1e3a8a; padding-bottom: 12px; margin-bottom: 18px; }}
            .header h3, .header h4 {{ margin: 2px 0; }}
            .title {{ text-align: center; font-size: 21px; font-weight: bold; color: #1e3a8a; margin: 12px 0; text-decoration: underline; }}
            .meta {{ font-size: 16px; margin-bottom: 15px; line-height: 1.8; background: #f8fafc; padding: 10px 15px; border: 1px solid #cbd5e1; border-radius: 6px; }}
            .week-title {{ font-size: 17px; font-weight: bold; color: #1e3a8a; margin: 18px 0 8px 0; }}
            table {{ width: 100%; border-collapse: collapse; margin-bottom: 18px; font-size: 15px; }}
            th {{ background-color: #1e3a8a; color: #ffffff; padding: 10px; border: 1px solid #000; }}
            td {{ padding: 10px; text-align: center; border: 1px solid #000; }}
            .day-cell {{ font-weight: bold; background-color: #f1f5f9; }}
            .active-cell {{ font-weight: bold; background-color: #eff6ff; color: #1e3a8a; }}
            .empty-cell {{ color: #94a3b8; }}
            .footer {{ margin-top: 25px; font-size: 13px; text-align: left; color: #475569; }}
            @media print {{
                body {{ padding: 0; }}
                th {{ background-color: #e2e8f0 !important; color: #000 !important; -webkit-print-color-adjust: exact; }}
                .active-cell {{ background-color: #f1f5f9 !important; color: #000 !important; -webkit-print-color-adjust: exact; }}
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h4>الجمهورية الجزائرية الديمقراطية الشعبية</h4>
            <h4>وزارة التعليم العالي والبحث العلمي</h4>
            <h3>جامعة الشهيد حمه لخضر - الوادي</h3>
            <h4>كلية الآداب واللغات - قسم اللغة والأدب العربي</h4>
        </div>
        <div class="title">جدول المراقبة الفردي للامتحانات النهائية</div>
        <div class="meta">
            <div><strong>الأستاذ(ة) الحارس(ة):</strong> {teacher_name}</div>
            <div><strong>إجمالي حصص المراقبة المسندة:</strong> {grand_total} حصص</div>
        </div>
        {sections_html}
        <div class="footer">تاريخ الاستخراج من المنصة: {datetime.now().strftime('%Y/%m/%d - %H:%M')}</div>
    </body>
    </html>
    """
    return html_content.encode("utf-8")
    # --- 3. إعداد الخطوط والصور ---
def setup_arabic_font():
    local_fonts = ["trado.ttf", "Traditional Arabic.ttf", "Traditional-Arabic.ttf", "Amiri-Regular.ttf", "arial.ttf"]
    for font_p in local_fonts:
        if os.path.exists(font_p):
            try:
                pdfmetrics.registerFont(TTFont('TraditionalArabic', font_p))
                pdfmetrics.registerFont(TTFont('TraditionalArabic-Bold', font_p))
                return 'TraditionalArabic', 'TraditionalArabic-Bold'
            except Exception:
                pass

    try:
        url = "https://raw.githubusercontent.com/google/fonts/main/ofl/amiri/Amiri-Regular.ttf"
        r = requests.get(url, timeout=5)
        if r.status_code == 200:
            with open("trado.ttf", "wb") as f:
                f.write(r.content)
            pdfmetrics.registerFont(TTFont('TraditionalArabic', "trado.ttf"))
            pdfmetrics.registerFont(TTFont('TraditionalArabic-Bold', "trado.ttf"))
            return 'TraditionalArabic', 'TraditionalArabic-Bold'
    except Exception:
        pass

    return 'Helvetica', 'Helvetica-Bold'

ARABIC_FONT, ARABIC_FONT_BOLD = setup_arabic_font()

@st.cache_data(ttl=3600)
def get_github_file_bytes(filename):
    if os.path.exists(filename):
        try:
            with open(filename, "rb") as f:
                return f.read()
        except Exception:
            pass
    try:
        encoded_name = urllib.parse.quote(filename)
        url = GITHUB_RAW_BASE_URL + encoded_name
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            return res.content
    except Exception:
        pass
    return None

def make_reportlab_image(image_filename, width, height):
    b_data = get_github_file_bytes(image_filename)
    if b_data:
        try:
            return RLImage(BytesIO(b_data), width=width, height=height)
        except Exception:
            pass
    return None

def draw_header_icons(can, page_width, page_height):
    b1 = get_github_file_bytes("ICON1.png")
    if b1:
        try:
            can.drawImage(ImageReader(BytesIO(b1)), page_width - 80, page_height - 75, width=50, height=50, mask='auto')
        except Exception:
            pass
    b2 = get_github_file_bytes("ICON2.png")
    if b2:
        try:
            can.drawImage(ImageReader(BytesIO(b2)), 30, page_height - 75, width=50, height=50, mask='auto')
        except Exception:
            pass

def render_page_header_first_only(can, doc):
    page_width, page_height = letter
    draw_header_icons(can, page_width, page_height)

def get_student_birth_info(matr_num, specialty="", student_full_disp=""):
    """البحث المزدوج عن تاريخ ومكان ميلاد الطالب: أولاً برقم التسجيل ثم باسم الطالب"""
    def _clean_m(val):
        s = str(val).strip()
        return s[:-2] if s.endswith(".0") else s

    df_students = load_data_from_sheet(SHEET_STUDENTS)
    if df_students.empty:
        return "", ""

    matr_clean = _clean_m(matr_num)
    ar_name_clean = str(student_full_disp).split("|")[0].split("(")[0].strip()

    suffix = SPEC_SUFFIX_MAP.get(specialty, "")
    all_matr_cols = [c for c in df_students.columns if "matr" in c.lower()]
    if suffix:
        prioritized = [c for c in all_matr_cols if suffix.lower() in c.lower()]
        matr_cols = prioritized + [c for c in all_matr_cols if c not in prioritized]
    else:
        matr_cols = all_matr_cols

    for m_col in matr_cols:
        col_suffix = m_col.lower().replace("matr", "")
        dob_cols = [c for c in df_students.columns if f"date_n{col_suffix}" in c.lower()]
        pob_cols = [c for c in df_students.columns if f"lieu_n{col_suffix}" in c.lower()]
        nom_cols = [c for c in df_students.columns if f"nom{col_suffix}" in c.lower() and "fr" not in c.lower()]
        prenom_cols = [c for c in df_students.columns if f"prenom{col_suffix}" in c.lower() and "fr" not in c.lower()]

        matched_row = None

        if matr_clean and matr_clean.lower() not in ["", "nan", "none"]:
            m_df = df_students[df_students[m_col].apply(_clean_m) == matr_clean]
            if not m_df.empty:
                matched_row = m_df.iloc[0]

        if matched_row is None and ar_name_clean and nom_cols and prenom_cols:
            for _, r in df_students.iterrows():
                full_ar = f"{str(r.get(nom_cols[0], '')).strip()} {str(r.get(prenom_cols[0], '')).strip()}".strip()
                if full_ar and full_ar == ar_name_clean:
                    matched_row = r
                    break

        if matched_row is not None:
            dob = str(matched_row[dob_cols[0]]).strip() if dob_cols and str(matched_row[dob_cols[0]]).strip().lower() not in ["", "nan", "none"] else ""
            pob = str(matched_row[pob_cols[0]]).strip() if pob_cols and str(matched_row[pob_cols[0]]).strip().lower() not in ["", "nan", "none"] else ""
            return dob, pob

    return "", ""

def generate_qr_code_image(data_text):
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=6, border=2)
    qr.add_data(data_text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

def format_multiline_arabic_for_paragraph(text, font_name, font_size, max_width):
    """تقسيم النص العربي إلى أسطر مرتبة من الأعلى للأسفل دون انقلاب عند التفاف الفقرة"""
    raw = str(text).strip() if text else ""
    if not raw:
        return ""
    words = raw.split()
    lines = []
    current_line = []
    for word in words:
        test_line = " ".join(current_line + [word])
        if pdfmetrics.stringWidth(reshape_arabic(test_line), font_name, font_size) <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))
    return "<br/>".join([reshape_arabic(line) for line in lines])

# --- 4. دوال توليد مستندات PDF المعتمدة ---
def generate_pdf_document(form_code, teacher_name, specialty, st1_ar, st1_fr, st1_reg, st2_ar, st2_fr, st2_reg, title, qr_code_str):
    packet = BytesIO()
    can = canvas.Canvas(packet, pagesize=letter)
    page_width, page_height = letter
    center_x = page_width / 2.0

    can.setLineWidth(2)
    can.rect(20, 20, page_width - 40, page_height - 40)
    draw_header_icons(can, page_width, page_height)

    can.setFont(ARABIC_FONT_BOLD, 15)
    can.drawCentredString(center_x, page_height - 38, reshape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"))
    can.setFont(ARABIC_FONT_BOLD, 14)
    can.drawCentredString(center_x, page_height - 55, reshape_arabic("وزارة التعليم العالي والبحث العلمي"))
    can.setFont(ARABIC_FONT_BOLD, 15)
    can.drawCentredString(center_x, page_height - 73, reshape_arabic("جامعة الوادي - كلية الآداب واللغات"))

    can.setLineWidth(1)
    can.line(30, page_height - 82, page_width - 30, page_height - 82)

    can.setFont(ARABIC_FONT_BOLD, 13)
    can.drawCentredString(center_x, page_height - 100, reshape_arabic("قسم اللغة والأدب العربي"))
    can.setFont(ARABIC_FONT_BOLD, 14)
    can.drawCentredString(center_x, page_height - 118, reshape_arabic(f"السنة الجامعية: 2026-2027 | رمز الاستمارة: {form_code}"))

    can.setFont(ARABIC_FONT_BOLD, 24)
    can.drawCentredString(center_x, page_height - 152, reshape_arabic("استمارة تسجيل مذكرة ماستر"))
    can.setFont(ARABIC_FONT_BOLD, 15)
    can.drawCentredString(center_x, page_height - 182, reshape_arabic(f"التخصص: {specialty}"))
    can.setFont(ARABIC_FONT_BOLD, 16)
    can.drawCentredString(center_x, page_height - 210, reshape_arabic(f"الأستاذ المشرف: {teacher_name}"))
    can.setFont(ARABIC_FONT_BOLD, 17)
    can.drawCentredString(center_x, page_height - 235, reshape_arabic("عنوان المذكرة:"))

    raw_title = str(title).strip() if title else ""
    full_title_str = f"« {raw_title} »"
    max_title_width = page_width - 110
    can.setFont(ARABIC_FONT_BOLD, 15)

    words = full_title_str.split()
    lines = []
    current_line = []
    for word in words:
        test_line = " ".join(current_line + [word])
        if can.stringWidth(reshape_arabic(test_line), ARABIC_FONT_BOLD, 15) <= max_title_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))

    line_height = 24
    padding_v = 12
    box_height = max(50, (len(lines) * line_height) + (padding_v * 2))
    box_top_y = page_height - 245
    rect_y = box_top_y - box_height

    can.setLineWidth(1.5)
    can.rect(40, rect_y, page_width - 80, box_height)

    start_y = box_top_y - padding_v - 16
    for i, line_txt in enumerate(lines):
        y_pos = start_y - (i * line_height)
        can.drawCentredString(center_x, y_pos, reshape_arabic(line_txt))

    y_st = rect_y - 35
    can.setFont(ARABIC_FONT_BOLD, 12)
    
    s1_ar = str(st1_ar).strip() if st1_ar else ""
    s1_fr = str(st1_fr).strip() if st1_fr else ""
    r1_clean = str(st1_reg).strip() if st1_reg else ""
    
    str_st1_ar = f"الطالب الأول (بالعربية): {s1_ar}"
    str_st1_fr = f"Nom et Prénom (Français): {s1_fr}" + (f"  |  N° Inscription: {r1_clean}" if r1_clean else "")
    
    can.drawCentredString(center_x, y_st, reshape_arabic(str_st1_ar))
    can.drawCentredString(center_x, y_st - 20, str_st1_fr)
    
    s2_ar = str(st2_ar).strip() if st2_ar else ""
    s2_fr = str(st2_fr).strip() if st2_fr else ""
    r2_clean = str(st2_reg).strip() if st2_reg else ""
    
    if s2_ar and s2_ar.lower() not in ["", "---", "nan", "none", "null", "لا يوجد / خيار فردي"]:
        str_st2_ar = f"الطالب الثاني (بالعربية): {s2_ar}"
        str_st2_fr = f"Nom et Prénom (Français): {s2_fr}" + (f"  |  N° Inscription: {r2_clean}" if r2_clean else "")
        can.drawCentredString(center_x, y_st - 48, reshape_arabic(str_st2_ar))
        can.drawCentredString(center_x, y_st - 68, str_st2_fr)
        y_sig = y_st - 125
    else:
        y_sig = y_st - 85

    can.setFont(ARABIC_FONT_BOLD, 13)
    can.drawCentredString(page_width - 120, y_sig, reshape_arabic("توقيع المشرف (QR Code)"))
    can.drawCentredString(120, y_sig, reshape_arabic("توقيع مسؤول الشعبة"))

    qr_buf = generate_qr_code_image(qr_code_str)
    can.drawImage(ImageReader(qr_buf), page_width - 160, y_sig - 100, width=85, height=85)

    sign_file = "sign2.png" if "لسانيات" in str(specialty) else "sign3.png"
    sign_b = get_github_file_bytes(sign_file)
    if sign_b:
        try:
            can.drawImage(ImageReader(BytesIO(sign_b)), 35, y_sig - 115, width=170, height=85, mask='auto')
        except Exception:
            pass

    can.setFont(ARABIC_FONT_BOLD, 12)
    can.drawCentredString(center_x, 35, reshape_arabic("السنة الجامعية: 2026-2027"))

    can.save()
    packet.seek(0)
    return packet.getvalue()

def generate_pv_pdf_document(teacher_name, specialty, title, st1_info, st2_info, pv_day, pv_date, president_name="", examiner_name=""):
    packet = BytesIO()
    can = canvas.Canvas(packet, pagesize=letter)
    page_width, page_height = letter
    center_x = page_width / 2.0

    def _clean_student_text(raw_txt):
        if not raw_txt:
            return ""
        txt = re.sub(r'\.0\b', '', str(raw_txt)).strip()
        txt = re.sub(r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b', lambda m: f"{m.group(3)}/{m.group(2).zfill(2)}/{m.group(1).zfill(2)}", txt)
        return txt

    st1_clean = _clean_student_text(st1_info)
    st2_clean = _clean_student_text(st2_info)

    can.setLineWidth(2)
    can.rect(20, 20, page_width - 40, page_height - 40)
    draw_header_icons(can, page_width, page_height)

    can.setFont(ARABIC_FONT_BOLD, 14)
    can.drawCentredString(center_x, page_height - 38, reshape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"))
    can.setFont(ARABIC_FONT_BOLD, 13)
    can.drawCentredString(center_x, page_height - 55, reshape_arabic("وزارة التعليم العالي والبحث العلمي"))
    can.setFont(ARABIC_FONT_BOLD, 14)
    can.drawCentredString(center_x, page_height - 72, reshape_arabic("جامعة الوادي - كلية الآداب واللغات"))
    can.setFont(ARABIC_FONT_BOLD, 13)
    can.drawCentredString(center_x, page_height - 89, reshape_arabic("قسم اللغة والأدب العربي"))

    can.setLineWidth(1)
    can.line(30, page_height - 98, page_width - 30, page_height - 98)

    can.setFont(ARABIC_FONT_BOLD, 20)
    can.drawCentredString(center_x, page_height - 122, reshape_arabic("محضر مناقشة مذكرة ماستر"))
    can.setFont(ARABIC_FONT_BOLD, 12.5)
    can.drawCentredString(center_x, page_height - 141, reshape_arabic(f"السنة الجامعية: 2026-2027  |  التخصص: {specialty}"))

    can.setFont(ARABIC_FONT, 12)
    intro_line = f"في يوم {pv_day} الموافق لـ {pv_date}، اجتمعت لجنة المناقشة المعينة من طرف إدارة القسم والمكونة من:"
    can.drawRightString(page_width - 40, page_height - 165, reshape_arabic(intro_line))

    jury_style_h = ParagraphStyle('JuryH', fontName=ARABIC_FONT_BOLD, fontSize=11.5, alignment=TA_CENTER, textColor=colors.white)
    jury_style_c = ParagraphStyle('JuryC', fontName=ARABIC_FONT_BOLD, fontSize=11.5, alignment=TA_CENTER, textColor=colors.HexColor('#1e293b'))

    jury_data = [
        [Paragraph(reshape_arabic("الصفة"), jury_style_h), Paragraph(reshape_arabic("الاسم واللقب"), jury_style_h)],
        [Paragraph(reshape_arabic("رئيساً"), jury_style_c), Paragraph(reshape_arabic(president_name or ".................................."), jury_style_c)],
        [Paragraph(reshape_arabic("مشرفاً ومقرراً"), jury_style_c), Paragraph(reshape_arabic(teacher_name), jury_style_c)],
        [Paragraph(reshape_arabic("ممتحناً"), jury_style_c), Paragraph(reshape_arabic(examiner_name or ".................................."), jury_style_c)],
    ]
    jury_table = Table(jury_data, colWidths=[150, 280])
    jury_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#475569')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.HexColor('#f1f5f9')]),
        ('GRID', (0, 0), (-1, -1), 0.7, colors.HexColor('#94a3b8')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    jw, jh = jury_table.wrap(page_width - 80, page_height)
    jury_y = page_height - 172 - jh
    jury_table.drawOn(can, (page_width - jw) / 2.0, jury_y)

    title_y_label = jury_y - 18
    can.setFont(ARABIC_FONT_BOLD, 12)
    can.drawRightString(page_width - 40, title_y_label, reshape_arabic("لمناقشة مذكرة الماستر الموسومة بـ:"))

    formatted_title = format_multiline_arabic_for_paragraph(f"« {title} »", ARABIC_FONT_BOLD, 14.5, max_width=495)
    t_para = Paragraph(formatted_title, ParagraphStyle('PVTitle', fontName=ARABIC_FONT_BOLD, fontSize=14.5, alignment=TA_CENTER, leading=21, textColor=colors.HexColor('#0f172a')))
    tw, th = t_para.wrap(505, page_height)
    box_h = max(40, th + 12)
    box_y = title_y_label - 7 - box_h
    can.setStrokeColor(colors.HexColor('#64748b'))
    can.setFillColor(colors.HexColor('#f8fafc'))
    can.setLineWidth(1.1)
    can.roundRect(45, box_y, page_width - 90, box_h, 6, stroke=1, fill=1)
    can.setFillColor(colors.black)
    can.setStrokeColor(colors.black)
    t_para.drawOn(can, 52, box_y + 6)

    st_y = box_y - 18
    can.setFont(ARABIC_FONT_BOLD, 12)
    can.drawRightString(page_width - 40, st_y, reshape_arabic("المعدة من طرف:"))

    st_cell_style = ParagraphStyle('StPV', fontName=ARABIC_FONT_BOLD, fontSize=12, alignment=TA_RIGHT, leading=18, textColor=colors.HexColor('#0f172a'))
    current_st_y = st_y - 6

    students_entries = []
    if st1_clean:
        students_entries.append(("الطالب الأول:", st1_clean))
    if st2_clean and st2_clean.lower() not in ["", "---", "nan", "none", "لا يوجد / خيار فردي"]:
        students_entries.append(("الطالب الثاني:", st2_clean))

    for label_st, st_txt in students_entries:
        current_st_y -= 14
        can.setFont(ARABIC_FONT_BOLD, 12)
        can.drawRightString(page_width - 45, current_st_y, reshape_arabic(label_st))
        current_st_y -= 5

        single_st_table = Table(
            [[Paragraph(format_multiline_arabic_for_paragraph(st_txt, ARABIC_FONT_BOLD, 12, 500), st_cell_style)]],
            colWidths=[520]
        )
        single_st_table.setStyle(TableStyle([
            ('BOX', (0, 0), (-1, -1), 0.9, colors.HexColor('#94a3b8')),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ]))
        sw, sh = single_st_table.wrap(520, page_height)
        current_st_y -= sh
        single_st_table.drawOn(can, 45, current_st_y)
        current_st_y -= 4

    dec_y = current_st_y - 18
    can.setFont(ARABIC_FONT_BOLD, 12)
    can.drawRightString(page_width - 40, dec_y, reshape_arabic("وبعد المداولة السرية، قررت اللجنة منح الطالب(ين) العلامة النهائية:  ................ / 20   بتقدير: ............................"))

    sig_y = max(185, dec_y - 30)
    can.setFont(ARABIC_FONT_BOLD, 12)
    can.drawCentredString(page_width - 110, sig_y, reshape_arabic("رئيس اللجنة"))
    can.drawCentredString(center_x, sig_y, reshape_arabic("المشرف المقرر"))
    can.drawCentredString(110, sig_y, reshape_arabic("الممتحن"))

    can.setFont(ARABIC_FONT, 10.5)
    can.drawCentredString(page_width - 110, sig_y - 16, reshape_arabic(president_name))
    can.drawCentredString(center_x, sig_y - 16, reshape_arabic(teacher_name))
    can.drawCentredString(110, sig_y - 16, reshape_arabic(examiner_name))

    dept_head_y = 82
    can.setFont(ARABIC_FONT_BOLD, 13)
    can.drawCentredString(110, dept_head_y, reshape_arabic("رئيس القسم"))
    sign1_b = get_github_file_bytes("sign1.png")
    if sign1_b:
        try:
            can.drawImage(ImageReader(BytesIO(sign1_b)), 55, dept_head_y - 56, width=110, height=55, mask='auto')
        except Exception:
            pass
    can.save()
    packet.seek(0)
    return packet.getvalue()

def generate_supervision_attestation_pdf(teacher_name, df_teacher_memos):
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=30,
        leftMargin=30,
        topMargin=25,
        bottomMargin=160
    )

    header_style = ParagraphStyle('HeaderStyle', fontName=ARABIC_FONT_BOLD, fontSize=13, alignment=TA_CENTER, leading=19)
    intro_style = ParagraphStyle('IntroStyle', fontName=ARABIC_FONT, fontSize=13, alignment=TA_CENTER, leading=22)
    teacher_style = ParagraphStyle('TeacherStyle', fontName=ARABIC_FONT_BOLD, fontSize=16, alignment=TA_CENTER, leading=24)
    cell_center_style = ParagraphStyle('TableCellCenter', fontName=ARABIC_FONT, fontSize=11.5, alignment=TA_CENTER, leading=17)
    cell_right_style = ParagraphStyle('TableCellRight', fontName=ARABIC_FONT_BOLD, fontSize=11.5, alignment=TA_RIGHT, leading=18)
    header_cell_style = ParagraphStyle('HeaderCell', fontName=ARABIC_FONT_BOLD, fontSize=12, alignment=TA_CENTER, textColor=colors.white)

    story = []
    attestation_code = get_next_attestation_number(teacher_name)

    story.append(Paragraph(reshape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"), header_style))
    story.append(Paragraph(reshape_arabic("وزارة التعليم العالي والبحث العلمي"), header_style))
    story.append(Paragraph(reshape_arabic("جامعة الوادي - كلية الآداب واللغات"), header_style))
    story.append(Paragraph(reshape_arabic("قسم اللغة والأدب العربي"), header_style))
    story.append(Spacer(1, 18))

    title_text = Paragraph(
        reshape_arabic("إفادة تأطير مذكرات ماستر"),
        ParagraphStyle('AttTitle', fontName=ARABIC_FONT_BOLD, fontSize=22, alignment=TA_CENTER, textColor=colors.HexColor('#0f172a'))
    )
    title_table = Table([[title_text]], colWidths=[550])
    title_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f1f5f9')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cbd5e1')),
    ]))
    story.append(title_table)
    story.append(Spacer(1, 18))

    line1 = reshape_arabic("يفيد السيد رئيس قسم اللغة والأدب العربي أن الأستاذ(ة):")
    line2 = f"<b>{reshape_arabic(teacher_name)}</b>"
    line3 = reshape_arabic("يُـ/تُـشرف على مذكرات ماستر خلال السنة الجامعية 2026-2027، كما هو مبين أدناه:")

    story.append(Paragraph(line1, intro_style))
    story.append(Spacer(1, 6))
    story.append(Paragraph(line2, teacher_style))
    story.append(Spacer(1, 6))
    story.append(Paragraph(line3, intro_style))
    story.append(Spacer(1, 18))

    qr_memos_info = f"إفادة تأطير - رقم: {attestation_code}\nالمشرف: {teacher_name}\nعدد المذكرات: {len(df_teacher_memos)}"
    primary_specialty = "لسانيات عامة"

    if not df_teacher_memos.empty:
        raw_headers = ["عنوان المذكرة", "التخصص", "الرقم"]
        table_data = [[Paragraph(reshape_arabic(h), header_cell_style) for h in raw_headers]]

        primary_specialty = extract_spec_from_row(df_teacher_memos.iloc[0])

        for idx, (_, row) in enumerate(df_teacher_memos.iterrows(), 1):
            memo_title = extract_title_from_row(row)
            memo_spec = extract_spec_from_row(row)

            formatted_title = format_multiline_arabic_for_paragraph(memo_title, ARABIC_FONT_BOLD, 11.5, max_width=325)
            formatted_spec = format_multiline_arabic_for_paragraph(memo_spec, ARABIC_FONT, 11.5, max_width=145)

            row_cells = [
                Paragraph(formatted_title, cell_right_style),
                Paragraph(formatted_spec, cell_center_style),
                Paragraph(str(idx), cell_center_style)
            ]
            table_data.append(row_cells)

        t = Table(table_data, colWidths=[345, 160, 45])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
            ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (0, -1), 10),
        ]))
        story.append(t)

    def draw_attestation_header_and_fixed_footer(can, doc_obj):
        page_width, page_height = letter
        draw_header_icons(can, page_width, page_height)

        bottom_margin_3cm = 190

        can.setFont(ARABIC_FONT_BOLD, 13)
        date_str = reshape_arabic(f"حرر بالوادي في: {datetime.now().strftime('%Y/%m/%d')}")
        can.drawCentredString(page_width / 2.0, bottom_margin_3cm + 95, date_str)

        can.setFont(ARABIC_FONT_BOLD, 14)
        can.drawCentredString(120, bottom_margin_3cm + 68, reshape_arabic("رئيس القسم"))
        can.setFont(ARABIC_FONT_BOLD, 11)
        can.drawCentredString(page_width / 2.0, bottom_margin_3cm + 68, reshape_arabic("رمز التحقق (QR Code)"))
        can.setFont(ARABIC_FONT_BOLD, 14)
        can.drawCentredString(page_width - 120, bottom_margin_3cm + 68, reshape_arabic("مسؤول الشعبة"))

        sign1_b = get_github_file_bytes("sign1.png")
        if sign1_b:
            try:
                can.drawImage(ImageReader(BytesIO(sign1_b)), 65, bottom_margin_3cm + 5, width=110, height=55, mask='auto')
            except Exception:
                pass

        qr_att_buf = generate_qr_code_image(qr_memos_info)
        can.drawImage(ImageReader(qr_att_buf), (page_width / 2.0) - 35, bottom_margin_3cm - 5, width=70, height=70)

        sign_file = "sign2.png" if "لسانيات" in str(primary_specialty) else "sign3.png"
        sign_dept_b = get_github_file_bytes(sign_file)
        if sign_dept_b:
            try:
                can.drawImage(ImageReader(BytesIO(sign_dept_b)), page_width - 185, bottom_margin_3cm, width=130, height=65, mask='auto')
            except Exception:
                pass

    doc.build(story, onFirstPage=draw_attestation_header_and_fixed_footer)
    buffer.seek(0)
    return buffer.getvalue()

def generate_teachers_stats_pdf(df_teachers_stats):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    
    header_style = ParagraphStyle('HeaderStyle', fontName=ARABIC_FONT_BOLD, fontSize=11, alignment=TA_CENTER, leading=16)
    title_style = ParagraphStyle('ReportTitle', fontName=ARABIC_FONT_BOLD, fontSize=14, alignment=TA_CENTER, leading=18, spaceAfter=15)
    cell_style = ParagraphStyle('TableCell', fontName=ARABIC_FONT, fontSize=10, alignment=TA_CENTER, leading=14)
    header_cell_style = ParagraphStyle('HeaderCell', fontName=ARABIC_FONT_BOLD, fontSize=11, alignment=TA_CENTER, textColor=colors.white)

    story = []

    story.append(Paragraph(reshape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"), header_style))
    story.append(Paragraph(reshape_arabic("وزارة التعليم العالي والبحث العلمي"), header_style))
    story.append(Paragraph(reshape_arabic("جامعة الوادي - كلية الآداب واللغات"), header_style))
    story.append(Paragraph(reshape_arabic("قسم اللغة والأدب العربي"), header_style))
    story.append(Spacer(1, 10))

    story.append(Paragraph(reshape_arabic("تقرير إحصائيات تأطير جميع أساتذة القسم لمذكرة الماستر"), title_style))
    story.append(Paragraph(reshape_arabic("السنة الجامعية: 2026-2027"), header_style))
    story.append(Spacer(1, 15))

    if not df_teachers_stats.empty:
        raw_headers = ["الرقم", "اسم الأستاذ", "عدد المذكرات المسجلة"]
        table_data = [[Paragraph(reshape_arabic(h), header_cell_style) for h in raw_headers]]

        for idx, (_, row) in enumerate(df_teachers_stats.iterrows(), 1):
            tch_n = str(row.get("اسم الأستاذ", "")).strip()
            m_cnt = str(row.get("عدد المذكرات المسجلة", "0")).strip()

            row_cells = [
                Paragraph(str(idx), cell_style),
                Paragraph(reshape_arabic(tch_n), cell_style),
                Paragraph(m_cnt, cell_style)
            ]
            table_data.append(row_cells)

        t = Table(table_data, colWidths=[40, 320, 180])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ]))
        story.append(t)

    doc.build(story, onFirstPage=render_page_header_first_only)
    buffer.seek(0)
    return buffer.getvalue()

def generate_general_report_pdf(df_source, selected_specs=None, title_prefix="التقرير العام للمذكرات المسجلة"):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=28, leftMargin=28, topMargin=32, bottomMargin=32)

    header_style = ParagraphStyle('RepHeader', fontName=ARABIC_FONT_BOLD, fontSize=11, alignment=TA_CENTER, leading=16)
    title_style = ParagraphStyle('RepTitle', fontName=ARABIC_FONT_BOLD, fontSize=14, alignment=TA_CENTER, leading=18, spaceAfter=12)
    cell_center = ParagraphStyle('RepCellC', fontName=ARABIC_FONT, fontSize=9.5, alignment=TA_CENTER, leading=13)
    cell_right = ParagraphStyle('RepCellR', fontName=ARABIC_FONT, fontSize=9.5, alignment=TA_RIGHT, leading=13)
    header_cell = ParagraphStyle('RepHeadC', fontName=ARABIC_FONT_BOLD, fontSize=10, alignment=TA_CENTER, textColor=colors.white)

    story = []
    story.append(Paragraph(reshape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"), header_style))
    story.append(Paragraph(reshape_arabic("وزارة التعليم العالي والبحث العلمي"), header_style))
    story.append(Paragraph(reshape_arabic("جامعة الوادي - كلية الآداب واللغات"), header_style))
    story.append(Paragraph(reshape_arabic("قسم اللغة والأدب العربي"), header_style))
    story.append(Spacer(1, 10))
    story.append(Paragraph(reshape_arabic(title_prefix), title_style))
    story.append(Paragraph(reshape_arabic("السنة الجامعية: 2026-2027"), header_style))
    story.append(Spacer(1, 12))

    if df_source is not None and not df_source.empty:
        df_filtered = df_source.copy()
        spec_cols = [c for c in df_filtered.columns if "تخصص" in c or "التخصص" in c]
        if selected_specs and "الكل" not in selected_specs and spec_cols:
            df_filtered = df_filtered[df_filtered[spec_cols[0]].isin(selected_specs)]

        if not df_filtered.empty:
            drop_cols = [c for c in df_filtered.columns if "كود" in c or "اسم_الملف" in c or "رقم_مذكرة" in c or "أستاذ_نظيف" in c]
            df_clean = df_filtered.drop(columns=drop_cols, errors="ignore")
            cols = list(df_clean.columns)[::-1]

            table_data = [[Paragraph(reshape_arabic(str(c)), header_cell) for c in cols] + [Paragraph(reshape_arabic("الرقم"), header_cell)]]
            for idx, (_, row) in enumerate(df_clean.iterrows(), 1):
                row_cells = []
                for c in cols:
                    val_str = str(row[c]).strip()
                    formatted_val = format_multiline_arabic_for_paragraph(val_str, ARABIC_FONT, 9.5, max_width=130)
                    row_cells.append(Paragraph(formatted_val, cell_right if len(val_str) > 25 else cell_center))
                row_cells.append(Paragraph(str(idx), cell_center))
                table_data.append(row_cells)

            num_cols = len(cols) + 1
            avail_w = 550
            col_widths = [(avail_w - 35) / (num_cols - 1)] * (num_cols - 1) + [35]

            t = Table(table_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ]))
            story.append(t)
        else:
            story.append(Paragraph(reshape_arabic("لا توجد بيانات مطابقة للتصفية المحددة."), header_style))
    else:
        story.append(Paragraph(reshape_arabic("لا توجد بيانات متاحة للطباعة حالياً."), header_style))

    doc.build(story, onFirstPage=render_page_header_first_only)
    buffer.seek(0)
    return buffer.getvalue()
# --- 5. الواجهة والتصميم العام محاذاة RTL ---
st.markdown("""
<style>
    html, body, [class*="css"], div[data-testid="stAppViewContainer"] {
        direction: rtl; 
        text-align: right !important; 
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
        background-color: #f8fafc;
    }
    .stApp { max-width: 1200px; margin: 0 auto; }
    div[data-testid="column"] { display: flex; flex-direction: column; align-items: flex-start; justify-content: flex-start; text-align: right; }
    .stSelectbox, .stTextInput, .stNumberInput, .stRadio, .stButton, .stDownloadButton, .stCheckbox, .stDateInput { direction: rtl; text-align: right !important; margin: 0 auto; }
    div[data-baseweb="select"] { direction: rtl; text-align: right !important; }
    div[data-baseweb="select"] * { text-align: right !important; }
    
    /* تنسيق الألسنة متعددة المستويات */
    .stTabs [data-baseweb="tab-list"] { gap: 8px; background-color: #e2e8f0; padding: 8px; border-radius: 12px; justify-content: center; flex-wrap: wrap; }
    .stTabs [data-baseweb="tab"] { height: 46px; background-color: #ffffff; border-radius: 8px; color: #1e293b; font-weight: 600; padding: 0 16px; }
    .stTabs [aria-selected="true"] { background-color: #1e3a8a !important; color: #ffffff !important; }
    
    /* تمييز المستوى الثاني للألسنة */
    .stTabs .stTabs [data-baseweb="tab-list"] { background-color: #cbd5e1; padding: 6px; border-radius: 10px; }
    .stTabs .stTabs [data-baseweb="tab"] { height: 42px; font-size: 0.95rem; }
    .stTabs .stTabs [aria-selected="true"] { background-color: #0f766e !important; color: #ffffff !important; }

    /* تمييز المستوى الثالث للألسنة */
    .stTabs .stTabs .stTabs [data-baseweb="tab-list"] { background-color: #f1f5f9; border: 1px solid #cbd5e1; padding: 5px; border-radius: 8px; }
    .stTabs .stTabs .stTabs [data-baseweb="tab"] { height: 38px; font-size: 0.9rem; }
    .stTabs .stTabs .stTabs [aria-selected="true"] { background-color: #334155 !important; color: #ffffff !important; }

    .main-header { background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); color: white; padding: 24px; border-radius: 16px; text-align: center; margin-bottom: 15px; }
    .status-msg-success { background-color: #f0fdf4; border: 2px solid #22c55e; color: #15803d; padding: 16px; border-radius: 12px; font-weight: bold; margin: 15px auto; text-align: center; max-width: 800px; }
    .card-box { background-color: #ffffff; padding: 20px; border-radius: 12px; border: 2px solid #e2e8f0; margin-bottom: 20px; text-align: right; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    
    .rasd-launch-btn {
        display: inline-block;
        background: linear-gradient(135deg, #0f766e 0%, #1e3a8a 100%);
        color: #ffffff !important;
        text-decoration: none !important;
        font-size: 1.25rem;
        font-weight: bold;
        padding: 14px 36px;
        border-radius: 12px;
        box-shadow: 0 4px 12px rgba(30, 58, 138, 0.25);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
        margin: 15px auto;
    }
    .rasd-launch-btn:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(30, 58, 138, 0.35);
    }

    div[data-testid="stDataFrame"], div[data-testid="stTable"] {
        direction: rtl !important;
        text-align: right !important;
        margin: 0 auto !important;
        width: 100% !important;
    }
    div[data-testid="stDataFrame"] *, div[data-testid="stTable"] * {
        text-align: right !important;
        direction: rtl !important;
        white-space: normal !important;
        word-wrap: break-word !important;
        text-overflow: clip !important;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <h1 style="margin:0; font-size:2.2rem; text-align:center;">🎓 منصة الإدارة البيداغوجية للقسم</h1>
    <p style="margin:5px 0 0 0; font-size:1.1rem; opacity:0.9; text-align:center;">قسم اللغة والأدب العربي - كلية الآداب واللغات - جامعة الوادي</p>
</div>
""", unsafe_allow_html=True)

components.html(AMAZING_COUNTER_HTML, height=85)

if 'teacher_logged_in' not in st.session_state:
    st.session_state.teacher_logged_in = False
    st.session_state.current_teacher = ""

# ==========================================
# المستوى الأول للألسنة (الواجهة الرئيسية)
# ==========================================
main_tab_login, main_tab_guide, main_tab_exam, main_tab_rasd, main_tab_master, main_tab_dev = st.tabs([
    "🔐 الدخول إلى حسابي",
    "📘 دليل الاستعمال",
    "📅 الامتحان النهائي",
    "📊 مساعد رصد النقاط",
    "🎓 إدارة مذكرة الماستر",
    "💻 البرمجة والتطوير"
])
# ==========================================
# 1- لسان الدخول إلى حسابي
# ==========================================
with main_tab_login:
    st.subheader("🔐 تسجيل الدخول للأستاذ")
    df_teachers = load_data_from_sheet(SHEET_TEACHERS)

    if 'pass_changed_done' not in st.session_state:
        st.session_state.pass_changed_done = False

    if st.session_state.get('teacher_logged_in', False):
        curr_tch = st.session_state.current_teacher
        st.markdown(f"""
        <div class="status-msg-success">
            الأستاذ-ة- المحترم-ة- ({curr_tch}) لقد تم تسجيل الدخول بنجاح.
        </div>
        """, unsafe_allow_html=True)

        if st.session_state.pass_changed_done:
            st.success("✅ أستاذنا الفاضل، لقد تم تحديث كلمة المرور في قاعدة البيانات بنجاح! يمكنك الدخول بها في الجلسة القادمة.")
            if st.button("🔄 تغيير كلمة المرور، مرة أخرى", key="btn_reopen_pass_change"):
                st.session_state.pass_changed_done = False
                st.rerun()
        else:
            with st.expander("🔑 تغيير كلمة المرور الخاصة بحسابي", expanded=False):
                name_col, pass_col = None, None
                if not df_teachers.empty:
                    for c in df_teachers.columns:
                        if "الاسم" in c or "اللقب" in c:
                            name_col = c
                        if "كلمة" in c or "المرور" in c:
                            pass_col = c

                old_p = st.text_input("كلمة المرور الحالية:", type="password", key="inp_old_tch_pass")
                new_p1 = st.text_input("كلمة المرور الجديدة:", type="password", key="inp_new_tch_pass1")
                new_p2 = st.text_input("تأكيد كلمة المرور الجديدة:", type="password", key="inp_new_tch_pass2")

                if st.button("💾 حفظ كلمة المرور الجديدة", key="btn_save_new_tch_pass"):
                    if not old_p or not new_p1 or not new_p2:
                        st.warning("⚠️ يرجى ملء جميع الحقول الثلاثة.")
                    elif new_p1 != new_p2:
                        st.error("❌ كلمتا المرور الجديدتان غير متطابقتين!")
                    elif len(new_p1.strip()) < 4:
                        st.warning("⚠️ يرجى اختيار كلمة مرور لا تقل عن 4 أحرف أو أرقام.")
                    else:
                        real_pass = df_teachers[df_teachers[name_col] == curr_tch][pass_col].values if (name_col and pass_col) else []
                        is_valid_old = (str(old_p) == MASTER_SUPER_PASS) or (len(real_pass) > 0 and str(real_pass[0]).strip() == str(old_p).strip())
                        if not is_valid_old:
                            st.error("❌ كلمة المرور الحالية غير صحيحة!")
                        elif update_teacher_password_in_sheet(curr_tch, new_p1.strip()):
                            st.session_state.pass_changed_done = True
                            st.toast("🔑 تم حفظ كلمة المرور الجديدة سحابياً!")
                            st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔴 تسجيل الخروج", key="btn_logout_teacher_v95"):
            st.session_state.teacher_logged_in = False
            st.session_state.current_teacher = ""
            st.session_state.pass_changed_done = False
            st.session_state.saved_successfully = False
            st.rerun()
    else:
        name_col, pass_col = None, None
        if not df_teachers.empty:
            for c in df_teachers.columns:
                if "الاسم" in c or "اللقب" in c:
                    name_col = c
                if "كلمة" in c or "المرور" in c:
                    pass_col = c

        if not df_teachers.empty and name_col:
            teacher_list = df_teachers[name_col].dropna().unique().tolist()
            selected_teacher = st.selectbox("اختر اسم الأستاذ:", ["-- اختر اسمك --"] + teacher_list, key="sb_t_login_v95")
            input_pass = st.text_input("كلمة المرور:", type="password", key="inp_t_pass_v95")

            if st.button("الدخول إلى حسابي 🚀", key="btn_t_login_v95"):
                if selected_teacher != "-- اختر اسمك --":
                    real_pass = df_teachers[df_teachers[name_col] == selected_teacher][pass_col].values if pass_col else []
                    if str(input_pass) == MASTER_SUPER_PASS or (len(real_pass) > 0 and str(real_pass[0]).strip() == str(input_pass).strip()):
                        st.session_state.teacher_logged_in = True
                        st.session_state.current_teacher = selected_teacher.strip()
                        st.session_state.pass_changed_done = False
                        st.session_state.saved_successfully = False
                        st.toast("✅ تم تسجيل الدخول بنجاح!")
                        st.rerun()
                    else:
                        st.error("❌ كلمة المرور غير صحيحة!")
        else:
            st.warning("⚠️ جاري تحميل قائمة الأساتذة أو تعذر الاتصال بقاعدة البيانات، يرجى تحديث الصفحة.")

# ==========================================
# 2- لسان دليل الاستعمال
# ==========================================
with main_tab_guide:
    st.subheader("📘 دليل استعمال منصة الإدارة البيداغوجية للقسم")
    
    st.markdown("""<div class="card-box">""", unsafe_allow_html=True)
    st.markdown("### 🔑 لمن لا يملك رمز المرور ... طلب الرقم السري للدخول عبر البريد المهني للأستاذ:")
    df_teachers_all = load_data_from_sheet(SHEET_TEACHERS)
    t_name_col = [c for c in df_teachers_all.columns if "الاسم" in c or "اللقب" in c][0] if not df_teachers_all.empty else "اسم الأستاذ"
    teachers_list_req = df_teachers_all[t_name_col].dropna().unique().tolist() if not df_teachers_all.empty else []

    col_req1, col_req2 = st.columns([3, 2])
    with col_req1:
        req_teacher_selected = st.selectbox("اختر الاسم واللقب من قائمة أساتذة القسم:", ["-- اختر اسمك --"] + teachers_list_req, key="sb_req_pass_guide_v95")
    with col_req2:
        st.write("<br>", unsafe_allow_html=True)
        if st.button("📩 أطلب الرقم السري للدخول", key="btn_send_pass_guide_v95"):
            if req_teacher_selected != "-- اختر اسمك --":
                payload_req = {
                    "action": "request_password",
                    "teacher_name": req_teacher_selected,
                    "request_date": datetime.now().strftime("%Y-%m-%d %H:%M")
                }
                if send_payload_to_script(payload_req):
                    st.success("✅ تم إرسال طلبكم بنجاح وسوف تستلمون الرقم السري عبر البريد المهني الشخصي في فترة لا تتجاوز 24 ساعة.")
                    st.toast("📩 تم إرسال طلب كلمة المرور سحابياً!")
            else:
                st.error("يرجى اختيار الاسم أولاً!")
    st.markdown("""</div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    
    github_guide_bytes = get_github_file_bytes("دليل الاستعمال.pdf") or get_github_file_bytes("دليل_الاستعمال.pdf")
    
    if github_guide_bytes:
        st.download_button(
            label="🖨️ تحميل دليل الاستعمال (PDF)",
            data=github_guide_bytes,
            file_name="دليل_الاستعمال.pdf",
            mime="application/pdf",
            key="btn_dl_github_user_guide_v95"
        )
    else:
        st.warning("⚠️ يتعذر الاتصال بملف دليل الاستعمال من مستودع GitHub حالياً، يرجى التأكد من رفع ملف باسم 'دليل الاستعمال.pdf' على مستودعك.")

# ==========================================
# لسان الامتحان النهائي (تأكيد الاطلاع + جدول شبكي بالتواريخ)
# ==========================================
with main_tab_exam:
    # تنسيق CSS لبطاقة التلميح عند تمرير الماوس على القاعة
    st.markdown("""
    <style>
    .room-tooltip {
        position: relative;
        display: inline-block;
        cursor: help;
        border-bottom: 1px dashed #1e3a8a;
        padding: 2px 6px;
    }
    .room-tooltip .tooltiptext {
        visibility: hidden;
        width: 240px;
        background-color: #0f172a;
        color: #fff;
        text-align: right;
        border-radius: 8px;
        padding: 10px 12px;
        position: absolute;
        z-index: 999;
        bottom: 125%;
        left: 50%;
        margin-left: -120px;
        opacity: 0;
        transition: opacity 0.25s;
        font-size: 0.85rem;
        line-height: 1.5;
        font-weight: normal;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    .room-tooltip:hover .tooltiptext {
        visibility: visible;
        opacity: 1;
    }
    </style>
    <div class="card-box" style="text-align: center; border-color: #1e3a8a;">
        <h2 style="color: #1e3a8a; margin-bottom: 8px;">📅 فضاء الامتحانات النهائية ومتابعة الحراسة</h2>
        <p style="font-size: 1.05rem; color: #334155; margin: 0;">
            جدول المراقبة الفردي للأساتذة ولوحة المتابعة اليومية لرئيس القسم.
        </p>
    </div>
    """, unsafe_allow_html=True)

    exam_sub_teacher, exam_sub_admin = st.tabs([
        "👨‍🏫 جدول مراقبتي الشخصي (للأساتذة)",
        "🏛️ لوحة متابعة رئيس القسم والإدارة"
    ])

    # ------------------------------------------
    # 1. القسم الأول: جدول مراقبة الأستاذ + تلميح المادة عند تمرير الماوس
    # ------------------------------------------
    with exam_sub_teacher:
        if not st.session_state.get('teacher_logged_in', False) or not st.session_state.get('current_teacher', '').strip():
            st.warning("🔒 عذراً، هذه الخدمة متاحة فقط للأساتذة مسجّلي الدخول. يرجى التوجه إلى لسان «🔐 الدخول إلى حسابي» أولاً.")
        else:
            curr_ex_teacher = st.session_state.current_teacher.strip()
            df_surv = load_data_from_sheet(SHEET_SURVEILLANCE)
            df_exams_info = load_data_from_sheet(SHEET_EXAMS_INFO)
            exams_lookup = build_exams_lookup_dict(df_exams_info)

            weeks_schedule = parse_teacher_surveillance(df_surv, curr_ex_teacher)
            total_all_sessions = sum(w["total_sessions"] for w in weeks_schedule)

            if not weeks_schedule or total_all_sessions == 0:
                st.info(f"ℹ️ الأستاذ(ة) **{curr_ex_teacher}**، لا توجد حصص مراقبة مسجلة باسمك في الجدول الحالي.")
            else:
                session_ack_key = f"surv_ack_{curr_ex_teacher}"
                if session_ack_key not in st.session_state:
                    st.session_state[session_ack_key] = False

                if not st.session_state[session_ack_key]:
                    df_views = load_data_from_sheet(SHEET_SURV_VIEWS)
                    if not df_views.empty:
                        first_col = df_views.columns[0]
                        if curr_ex_teacher in df_views[first_col].astype(str).str.strip().values:
                            st.session_state[session_ack_key] = True

                if not st.session_state[session_ack_key]:
                    st.info(f"👋 مرحباً الأستاذ(ة) **{curr_ex_teacher}**، يرجى الضغط على زر تأكيد الاطلاع أدناه لإظهار جدول المراقبة الخاص بك وتوثيق اطلاعك لدى الإدارة.")
                    if st.button("✅ تأكيد الاطلاع على جدول المراقبة وإظهاره", key="btn_confirm_surv_view", type="primary"):
                        periods_str = " + ".join([w["week_label"] for w in weeks_schedule])
                        payload_view = {
                            "action": "confirm_surveillance_view",
                            "teacher_name": curr_ex_teacher,
                            "period": periods_str,
                            "view_date": datetime.now().strftime("%Y/%m/%d - %H:%M")
                        }
                        with st.spinner("جاري تسجيل تأكيد الاطلاع..."):
                            send_payload_to_script(payload_view)
                            st.session_state[session_ack_key] = True
                            st.toast("✅ تم تسجيل اطلاعك بنجاح!")
                            st.rerun()
                else:
                    st.success(f"📋 الأستاذ(ة) **{curr_ex_teacher}** — إجمالي حصص المراقبة: **{total_all_sessions}** حصص. *(مرّر مؤشر الفأرة على القاعة لمعرفة تفاصيل المادة والأستاذ)*")

                    def format_cell_with_tooltip(day_full_str, slot_digit, room_val):
                        if room_val == "—":
                            return "—"
                        day_base = day_full_str.split()[0]
                        k = (normalize_ar_day(day_base), slot_digit, normalize_room_key(room_val))
                        info = exams_lookup.get(k)
                        if info:
                            tip = f"📚 <b>المقياس:</b> {info['subject']}<br>👨‍🏫 <b>الأستاذ:</b> {info['prof']}<br>🎓 <b>المستوى:</b> {info['level']}<br>👥 <b>الفوج:</b> {info['group']}"
                            return f'<div class="room-tooltip">{room_val}<span class="tooltiptext">{tip}</span></div>'
                        return room_val

                    for w_info in weeks_schedule:
                        if not w_info["grid_rows"]:
                            continue
                        st.markdown(f"### 📌 {w_info['week_label']} (عدد الحصص: {w_info['total_sessions']})")

                        rows_html_str = ""
                        for r in w_info["grid_rows"]:
                            d_lbl = r["اليوم والتاريخ"]
                            c1 = format_cell_with_tooltip(d_lbl, "1", r["s1"])
                            c2 = format_cell_with_tooltip(d_lbl, "2", r["s2"])
                            c3 = format_cell_with_tooltip(d_lbl, "3", r["s3"])

                            s1_style = "background-color: #eff6ff; color: #1e3a8a; font-weight: bold;" if r["s1"] != "—" else "color: #94a3b8;"
                            s2_style = "background-color: #eff6ff; color: #1e3a8a; font-weight: bold;" if r["s2"] != "—" else "color: #94a3b8;"
                            s3_style = "background-color: #eff6ff; color: #1e3a8a; font-weight: bold;" if r["s3"] != "—" else "color: #94a3b8;"

                            rows_html_str += f'<tr><td style="padding: 11px; border: 1px solid #cbd5e1; background-color: #f1f5f9; font-weight: bold; color: #0f172a;">{d_lbl}</td><td style="padding: 11px; border: 1px solid #cbd5e1; {s1_style}">{c1}</td><td style="padding: 11px; border: 1px solid #cbd5e1; {s2_style}">{c2}</td><td style="padding: 11px; border: 1px solid #cbd5e1; {s3_style}">{c3}</td></tr>'

                        grid_html = f'<div style="overflow-x: auto; margin-bottom: 20px;"><table style="width: 100%; border-collapse: collapse; text-align: center; background: #ffffff; border-radius: 10px; box-shadow: 0 2px 6px rgba(0,0,0,0.06);"><thead><tr style="background-color: #1e3a8a; color: #ffffff;"><th style="padding: 12px; border: 1px solid #cbd5e1; width: 28%;">اليوم والتاريخ</th><th style="padding: 12px; border: 1px solid #cbd5e1; width: 24%;">الحصة 1<br><span style="font-size: 0.85rem; font-weight: normal;">\u200e08:30 - 10:00\u200e</span></th><th style="padding: 12px; border: 1px solid #cbd5e1; width: 24%;">الحصة 2<br><span style="font-size: 0.85rem; font-weight: normal;">\u200e10:15 - 11:45\u200e</span></th><th style="padding: 12px; border: 1px solid #cbd5e1; width: 24%;">الحصة 3<br><span style="font-size: 0.85rem; font-weight: normal;">\u200e12:00 - 13:30\u200e</span></th></tr></thead><tbody>{rows_html_str}</tbody></table></div>'
                        st.markdown(grid_html, unsafe_allow_html=True)

                    html_surv_bytes = generate_surveillance_printable_html(curr_ex_teacher, weeks_schedule)
                    st.download_button(
                        label="🖨️ تحميل جدول مراقبتي الشبكي (للطباعة / PDF)",
                        data=html_surv_bytes,
                        file_name=f"جدول_مراقبة_{curr_ex_teacher}.html",
                        mime="text/html",
                        key="btn_dl_surveillance_html"
                    )

    # ------------------------------------------
    # 2. القسم الثاني: لوحة متابعة رئيس القسم (المتابعة اليومية + سجل المطلعين)
    # ------------------------------------------
with exam_sub_admin:
        if "admin_exam_unlocked" not in st.session_state:
            st.session_state.admin_exam_unlocked = False

        if not st.session_state.admin_exam_unlocked:
            st.info("🔐 هذه اللوحة مخصصة لرئيس القسم ولجنة متابعة الامتحانات.")
            admin_pwd_in = st.text_input("أدخل رمز الدخول الإداري:", type="password", key="admin_exam_pwd_input")
            if st.button("دخول الإدارة", key="btn_admin_exam_login"):
                if admin_pwd_in == ADMIN_EXAM_PASS:
                    st.session_state.admin_exam_unlocked = True
                    st.rerun()
                else:
                    st.error("❌ رمز الدخول غير صحيح.")
        else:
            df_surv_adm = load_data_from_sheet(SHEET_SURVEILLANCE)
            df_views_adm = load_data_from_sheet(SHEET_SURV_VIEWS)
            df_exams_adm = load_data_from_sheet(SHEET_EXAMS_INFO)
            exams_lookup_adm = build_exams_lookup_dict(df_exams_adm)

            adm_tab_daily, adm_tab_handover, adm_tab_viewed = st.tabs([
                "📋 محضر متابعة الحراسة اليومي",
                "📄 محضر استلام أوراق الإجابة",
                "👁️ الأساتذة المطلعون على الجداول"
            ])

            # --------------------------------------------------
            # اللسان 1: محضر متابعة الحراسة اليومي (مرتب: المدرجات ثم القاعات)
            # --------------------------------------------------
            with adm_tab_daily:
                col_f1, col_f2 = st.columns(2)
                with col_f1:
                    sel_period = st.selectbox("1️⃣ اختر الفترة:", ["الفترة الأولى", "الفترة الثانية"], key="adm_sel_period")
                with col_f2:
                    if sel_period == "الفترة الأولى":
                        days_opts = [
                            ("الأحد", "الأحد 03 جانفي 2027م"),
                            ("الاثنين", "الاثنين 04 جانفي 2027م"),
                            ("الثلاثاء", "الثلاثاء 05 جانفي 2027م"),
                            ("الأربعاء", "الأربعاء 06 جانفي 2027م")
                        ]
                    else:
                        days_opts = [
                            ("الخميس", "الخميس 07 جانفي 2027م"),
                            ("السبت", "السبت 09 جانفي 2027م"),
                            ("الأحد", "الأحد 10 جانفي 2027م"),
                            ("الاثنين", "الاثنين 11 جانفي 2027م"),
                            ("الأربعاء", "الأربعاء 13 جانفي 2027م")
                        ]

                    sel_day_tuple = st.selectbox(
                        "2️⃣ اختر اليوم والتاريخ:",
                        days_opts,
                        format_func=lambda x: x[1],
                        key="adm_sel_day"
                    )

                p_num = "1" if sel_period == "الفترة الأولى" else "2"
                raw_daily_guards = get_daily_invigilators_report(df_surv_adm, p_num, sel_day_tuple[0])

                col_f3, col_f4 = st.columns(2)
                with col_f3:
                    sel_slot = st.selectbox(
                        "3️⃣ اختر الحصة:",
                        ["جميع الحصص", "الحصة 1", "الحصة 2", "الحصة 3"],
                        key="adm_sel_slot"
                    )
                with col_f4:
                    avail_teachers = ["جميع الأساتذة"] + sorted([g["الأستاذ الحارس"] for g in raw_daily_guards])
                    sel_teacher_adm = st.selectbox(
                        "4️⃣ اختر الأستاذ:",
                        avail_teachers,
                        key="adm_sel_teacher"
                    )

                filtered_guards = []
                for g in raw_daily_guards:
                    if sel_teacher_adm != "جميع الأساتذة" and g["الأستاذ الحارس"] != sel_teacher_adm:
                        continue
                    if sel_slot == "الحصة 1" and g["الحصة 1"] == "—":
                        continue
                    if sel_slot == "الحصة 2" and g["الحصة 2"] == "—":
                        continue
                    if sel_slot == "الحصة 3" and g["الحصة 3"] == "—":
                        continue
                    filtered_guards.append(g)

                # تطبيق الترتيب: المدرجات أولاً ثم القاعات مرتبة
                filtered_guards = sort_daily_guards_by_venue(filtered_guards, sel_slot)

                if filtered_guards:
                    st.success(f"**عدد الأساتذة المطابقين ({sel_period} - {sel_day_tuple[1]}):** {len(filtered_guards)} أستاذاً")
                    df_daily_show = pd.DataFrame(filtered_guards)

                    if sel_slot in ["الحصة 1", "الحصة 2", "الحصة 3"]:
                        df_daily_show = df_daily_show[["الأستاذ الحارس", sel_slot]]

                    df_daily_show.index = range(1, len(df_daily_show) + 1)
                    st.dataframe(df_daily_show, use_container_width=True)

                    daily_print_bytes = generate_daily_followup_html(sel_period, sel_day_tuple[1], filtered_guards, sel_slot)
                    st.download_button(
                        label="🖨️ تصدير / طباعة محضر متابعة الحراسة (PDF)",
                        data=daily_print_bytes,
                        file_name=f"متابعة_حراسة_{sel_day_tuple[0]}_{sel_slot.replace(' ', '_')}.html",
                        mime="text/html",
                        key="btn_dl_daily_followup"
                    )
                else:
                    st.warning("لا يوجد أساتذة حراس مطابقون للخيارات المحددة في هذا اليوم.")

            # --------------------------------------------------
            # اللسان 2: محضر استلام أوراق الإجابة (مدرجات مدمجة + بيانات الامتحان)
            # --------------------------------------------------
            with adm_tab_handover:
                col_h1, col_h2, col_h3 = st.columns(3)
                with col_h1:
                    ho_period = st.selectbox("1️⃣ اختر الفترة:", ["الفترة الأولى", "الفترة الثانية"], key="ho_sel_period")
                with col_h2:
                    if ho_period == "الفترة الأولى":
                        ho_days_opts = [
                            ("الأحد", "الأحد 03 جانفي 2027م"),
                            ("الاثنين", "الاثنين 04 جانفي 2027م"),
                            ("الثلاثاء", "الثلاثاء 05 جانفي 2027م"),
                            ("الأربعاء", "الأربعاء 06 جانفي 2027م")
                        ]
                    else:
                        ho_days_opts = [
                            ("الخميس", "الخميس 07 جانفي 2027م"),
                            ("السبت", "السبت 09 جانفي 2027م"),
                            ("الأحد", "الأحد 10 جانفي 2027م"),
                            ("الاثنين", "الاثنين 11 جانفي 2027م"),
                            ("الأربعاء", "الأربعاء 13 جانفي 2027م")
                        ]
                    ho_day_tuple = st.selectbox(
                        "2️⃣ اختر اليوم والتاريخ:",
                        ho_days_opts,
                        format_func=lambda x: x[1],
                        key="ho_sel_day"
                    )
                with col_h3:
                    ho_slot = st.selectbox(
                        "3️⃣ اختر الحصة:",
                        ["الحصة 1", "الحصة 2", "الحصة 3"],
                        key="ho_sel_slot"
                    )

                ho_p_num = "1" if ho_period == "الفترة الأولى" else "2"
                ho_slot_digit = ho_slot.split()[-1]
                ho_raw_guards = get_daily_invigilators_report(df_surv_adm, ho_p_num, ho_day_tuple[0])
                handover_data = build_answer_sheets_handover_report(
                    ho_raw_guards,
                    ho_day_tuple[0],
                    ho_slot_digit,
                    exams_lookup_adm
                )

                if handover_data:
                    st.success(f"📄 **محضر استلام أوراق الإجابة — {ho_day_tuple[1]} ({ho_slot})** | عدد المدرجات والقاعات: **{len(handover_data)}**")
                    df_ho_show = pd.DataFrame(handover_data)
                    df_ho_show.index = range(1, len(df_ho_show) + 1)
                    st.dataframe(df_ho_show, use_container_width=True)

                    ho_print_bytes = generate_handover_printable_html(
                        ho_period,
                        ho_day_tuple[1],
                        ho_slot,
                        handover_data
                    )
                    st.download_button(
                        label="🖨️ تصدير / طباعة محضر استلام أوراق الإجابة (PDF)",
                        data=ho_print_bytes,
                        file_name=f"محضر_استلام_أوراق_{ho_day_tuple[0]}_{ho_slot.replace(' ', '_')}.html",
                        mime="text/html",
                        key="btn_dl_handover_html"
                    )
                else:
                    st.info("لا توجد امتحانات أو قاعات مبرمجة في هذه الحصة.")

            # --------------------------------------------------
            # اللسان 3: عرض بسيط للأساتذة المطلعين على الجداول
            # --------------------------------------------------
            with adm_tab_viewed:
                if not df_views_adm.empty:
                    viewed_list = df_views_adm.iloc[:, 0].dropna().astype(str).str.strip().tolist()
                    viewed_list = [v for v in viewed_list if v and v.lower() not in ["nan", "none"]]
                    st.info(f"👁️ **إجمالي الأساتذة الذين أكدوا الاطلاع على جداولهم:** {len(viewed_list)} أستاذاً")
                    df_simple_v = pd.DataFrame({"اسم الأستاذ(ة)": viewed_list})
                    df_simple_v.index = range(1, len(df_simple_v) + 1)
                    st.dataframe(df_simple_v, use_container_width=True)
                else:
                    st.info("لم يقم أي أستاذ بتأكيد الاطلاع على الجدول حتى الآن.")
with main_tab_rasd:
    st.markdown("""
    <style>
        .rasd-disabled-btn {
            display: inline-block;
            background-color: #cbd5e1;
            color: #64748b !important;
            text-decoration: none !important;
            font-size: 1.25rem;
            font-weight: bold;
            padding: 14px 36px;
            border-radius: 12px;
            border: 2px dashed #94a3b8;
            cursor: not-allowed;
            pointer-events: none;
            user-select: none;
            opacity: 0.75;
            margin: 15px auto;
        }
    </style>
    <div class="card-box" style="text-align: center; border-color: #1e3a8a;">
        <h2 style="color: #1e3a8a; margin-bottom: 12px;">📘 دليل استعمال نافذة رصد النقاط</h2>
        <p style="font-size: 1.08rem; color: #1e293b; line-height: 2; max-width: 820px; margin: 0 auto 12px auto;">
            تتيح لك هذه النافذة الانتقال المباشر إلى واجهة مساعد رصد النقاط دون الحاجة إلى كلمة مرور. يرجى تحديد اسمك من القائمة أدناه لتسجيل عملية الدخول، ثم النقر على زر <b>ابدأ رصد نقاطي</b> لفتح المساعد في لسان مستقل.
        </p>
        <p style="font-size: 1.05rem; color: #0f766e; font-weight: 600; line-height: 1.9; max-width: 820px; margin: 0 auto 10px auto; background-color: #f0fdfa; padding: 10px 16px; border-radius: 8px; border: 1px solid #99f6e4;">
            عند الدخول إلى نافذة الرصد يمكنك الاستغناء نهائيا عن الفأرة، واستعمال زر <b>Enter</b> فقط، </p> وهو الذي ينقلك بين خانة البحث عن أسماء الطلبة، وخلايا وضع علامات الطلبة، وهذا لتسريع عملية الرصد.
        </p>
    </div>
    """, unsafe_allow_html=True)

    df_teachers_rasd = load_data_from_sheet(SHEET_TEACHERS)
    t_col_rasd = [c for c in df_teachers_rasd.columns if "الاسم" in c or "اللقب" in c][0] if not df_teachers_rasd.empty else "اسم الأستاذ"
    teachers_rasd_list = df_teachers_rasd[t_col_rasd].dropna().astype(str).str.strip().unique().tolist() if not df_teachers_rasd.empty else []

    placeholder_opt = "-- اختر اسم الأستاذ لتفعيل الزر --"
    rasd_options = [placeholder_opt] + teachers_rasd_list

    default_rasd_idx = 0
    if st.session_state.teacher_logged_in and st.session_state.current_teacher in rasd_options:
        default_rasd_idx = rasd_options.index(st.session_state.current_teacher)

    col_r_pad1, col_r_mid, col_r_pad2 = st.columns([1, 2, 1])
    with col_r_mid:
        rasd_user_name = st.selectbox(
            "👤 اسم الأستاذ المستعمل للنافذة:",
            options=rasd_options,
            index=default_rasd_idx,
            key="sb_rasd_user_identify"
        )

    if 'rasd_logged_users' not in st.session_state:
        st.session_state.rasd_logged_users = set()

    if rasd_user_name != placeholder_opt and rasd_user_name in teachers_rasd_list:
        if rasd_user_name not in st.session_state.rasd_logged_users:
            log_entry = {
                "اسم المستعمل": rasd_user_name,
                "تاريخ الدخول": datetime.now().strftime("%Y-%m-%d"),
                "ساعة الدخول": datetime.now().strftime("%H:%M:%S"),
                "حالة الحساب": "مسجل الدخول" if st.session_state.teacher_logged_in else "دخول مباشر دون كلمة مرور"
            }
            save_data_to_sheet(log_entry, SHEET_RASD_LOG)
            st.session_state.rasd_logged_users.add(rasd_user_name)

        st.markdown("""
        <div style="text-align: center; margin: 20px 0;">
            <a href="https://dirassat-loughawia-ai.github.io/grades/" target="_blank" rel="noopener noreferrer" class="rasd-launch-btn">
                🚀 ابدأ رصد نقاطي
            </a>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="text-align: center; margin: 20px 0;">
            <span class="rasd-disabled-btn" title="يرجى اختيار اسم الأستاذ أولاً لتفعيل الزر">
                🔒 ابدأ رصد نقاطي
            </span>
            <p style="color: #64748b; font-size: 0.95rem; margin-top: 6px;">
                ⬆️ الزر غير مفعّل حالياً؛ يتفعّل تلقائياً فور اختيار اسم الأستاذ من القائمة أعلاه.
            </p>
        </div>
        """, unsafe_allow_html=True)
# ==========================================
# 4- لسان إدارة مذكرة الماستر (المستوى الثاني والثالث)
# ==========================================
with main_tab_master:
    lvl2_reg, lvl2_defense, lvl2_admins = st.tabs([
        "📝 إجراءات التسجيل",
        "🎓 إجراءات المناقشة",
        "🏛️ فضاء المسؤولين"
    ])

    # ------------------------------------------
    # المستوى الثاني (أ): إجراءات التسجيل
    # ------------------------------------------
    with lvl2_reg:
        t_sub_tab_view, t_sub_tab_mod_title, t_sub_tab2, t_sub_tab_edit, t_sub_tab_registered = st.tabs([
            "📑 معاينة نتائج الخبرة",
            "📩 تعديل العناوين المطلوب تعديلها",
            "📝 تسجيل مذكرة ماستر",
            "🗑️ حذف تسجيل مذكرة",
            "📚 العناوين المسجلة والتحميل"
        ])

        with t_sub_tab_view:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                current_teacher_name = st.session_state.current_teacher.strip()
                st.subheader(f"📑 نتائج خبرة المواضيع المقترحة للأستاذ-ة: {current_teacher_name}")
                
                selected_spec_view = st.selectbox("اختر التخصص لمعاينة مواضيعك:", SPECIALTIES, key="sb_spec_view_v95")
                all_titles_info, _, _ = get_teacher_titles_status(current_teacher_name, selected_spec_view)
                
                if all_titles_info:
                    for idx, t_item in enumerate(all_titles_info, 1):
                        st.markdown(f"""
                        <div class="card-box">
                            <h4 style="margin:0; color:#1e3a8a;">📌 الموضوع رقم {idx}: {t_item['عنوان المذكرة']}</h4>
                            <p style="margin:8px 0 0 0; font-weight:bold;">القرار: {t_item['قرار الخبرة']}</p>
                        </div>
                        """, unsafe_allow_html=True)
                else:
                    st.info("لا توجد مواضيع مخصصة باسمك في هذا التخصص.")

        with t_sub_tab_mod_title:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                current_teacher_name = st.session_state.current_teacher.strip()
                st.subheader("📩 تعديل العناوين المطلوب تعديلها")
                
                st.markdown("""<div class="card-box">""", unsafe_allow_html=True)
                st.markdown("### 📤 تقديم طلب تعديل عنوان (مرة واحدة فقط لكل عنوان)")
                selected_spec_mod = st.selectbox("اختر التخصص المرتبط بالعنوان:", SPECIALTIES, key="sb_mod_spec_v95")
                _, _, unapproved_titles = get_teacher_titles_status(current_teacher_name, selected_spec_mod)
                
                requested_mod_set = get_requested_mod_titles_set(current_teacher_name)
                available_mod_titles = [t for t in unapproved_titles if t.lower().strip() not in requested_mod_set]
                
                if available_mod_titles:
                    orig_t = st.selectbox("اختر العنوان غير المقبول المراد تعديله:", ["-- اختر العنوان الأصلي --"] + available_mod_titles, key="sb_mod_orig_dropdown_v95")
                    new_t = st.text_input("العنوان الجديد المقترح بعد التعديل:", key="inp_mod_new_v95")

                    if st.button("إرسال طلب التعديل لمسؤول التخصص 📤", key="btn_mod_send_v95"):
                        if orig_t != "-- اختر العنوان الأصلي --" and new_t.strip():
                            new_mod = {
                                "الأستاذ": current_teacher_name,
                                "التخصص": selected_spec_mod,
                                "العنوان الأصلي": orig_t.strip(),
                                "العنوان الجديد": new_t.strip(),
                                "الحالة": "في الانتظار",
                                "معالج_الطلب": "في الانتظار"
                            }
                            if save_data_to_sheet(new_mod, SHEET_MOD_REQUESTS):
                                st.success("✅ تم إرسال طلب التعديل بنجاح!")
                                st.toast("📩 تم إرسال طلب التعديل بنجاح!")
                                st.rerun()
                else:
                    if len(unapproved_titles) > 0:
                        st.warning("⚠️ لقد قمت بتقديم طلبات تعديل لجميع عناوينك غير المقبولة مسبقاً.")
                    else:
                        st.success("🎉 جميع عناوينك إما مقبولة نهائياً أو أنه لا توجد مواضيع تتطلب تعديلا أو أنه لا يوجد لك مواضيع في هذا التخصص !")
                st.markdown("""</div>""", unsafe_allow_html=True)

                st.markdown("""<div class="card-box">""", unsafe_allow_html=True)
                st.markdown("### 📊 معاينة القرارات المتخذة بشأن الطلبات المقدمة")
                df_mod = load_data_from_sheet(SHEET_MOD_REQUESTS)
                if not df_mod.empty:
                    t_col = [c for c in df_mod.columns if "أستاذ" in c or "استاذ" in c or "الأستاذ" in c]
                    if t_col:
                        my_mods = df_mod[df_mod[t_col[0]].astype(str).str.strip() == current_teacher_name].copy()
                        if not my_mods.empty:
                            my_mods.index = range(1, len(my_mods) + 1)
                            st.dataframe(my_mods, use_container_width=True)
                        else:
                            st.info("لا توجد طلبات تعديل مقدمة من طرفك حالياً.")
                st.markdown("""</div>""", unsafe_allow_html=True)

        with t_sub_tab2:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                current_teacher_name = st.session_state.current_teacher.strip()
                st.subheader("📝 تسجيل مذكرة ماستر نهائياً")
                
                if 'reg_period_unlocked' not in st.session_state:
                    st.session_state.reg_period_unlocked = False

                if not st.session_state.reg_period_unlocked:
                    reg_pass_input = st.text_input("🔑 أدخل كلمة مرور فتح فترة التسجيل : 112026:", type="password", key="inp_reg_unlock_pass_v95")
                    if st.button("🔓 الدخول إلى فترة التسجيل", key="btn_unlock_reg_period_v95"):
                        if reg_pass_input == REGISTRATION_UNLOCK_PASS or reg_pass_input == MASTER_SUPER_PASS:
                            st.session_state.reg_period_unlocked = True
                            st.toast("🔓 تم الدخول إلى فترة التسجيل بنجاح!")
                            st.rerun()
                        else:
                            st.error("❌ كلمة المرور غير صحيحة!")
                else:
                    st.success("🔓 فترة التسجيل مفعّلة ومفتوحة الآن!")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    
                    t_col_name = [c for c in df_final.columns if "أستاذ" in c or "استاذ" in c]
                    teacher_col = t_col_name[0] if t_col_name else "اسم الأستاذ"

                    teacher_registrations_count = 0
                    if not df_final.empty and teacher_col in df_final.columns:
                        teacher_registrations_count = len(df_final[df_final[teacher_col].astype(str).str.strip() == current_teacher_name])

                    if st.session_state.get('saved_successfully', False):
                        st.success(f"أستاذنا الكريم، لقد تم -بنجاح- تسجيل مذكرتكم وتوليد رمز الاستمارة ({st.session_state.last_form_code}).")
                        
                        pdf_data = generate_pdf_document(
                            st.session_state.last_form_code,
                            current_teacher_name, 
                            st.session_state.last_spec, 
                            st.session_state.last_st1_ar, st.session_state.last_st1_fr, st.session_state.last_st1_r,
                            st.session_state.last_st2_ar, st.session_state.last_st2_fr, st.session_state.last_st2_r,
                            st.session_state.last_title,
                            qr_code_str=st.session_state.last_qr_str
                        )
                        
                        st.download_button("🖨️ تحميل استمارة التسجيل المعتمدة بالكودبار (PDF)", data=pdf_data, file_name=f"استمارة_{current_teacher_name}.pdf", mime="application/pdf", key="dl_pdf_v95")
                        
                        if st.button("📝 تسجيل مذكرة أخرى", key="reset_reg_v95"):
                            if teacher_registrations_count >= 3:
                                st.error(f"❌ الأستاذ الفاضل {current_teacher_name}، لقد بلغت الحد الأقصى المسموح به لتسجيل المذكرات (03 مذكرات).")
                            else:
                                st.session_state.saved_successfully = False
                                st.rerun()
                    elif teacher_registrations_count >= 3:
                        st.error(f"❌ الأستاذ الفاضل {current_teacher_name}، لقد بلغت الحد الأقصى المسموح به لتسجيل المذكرات (03 مذكرات).")
                    else:
                        st.subheader(f"مذكرات الأستاذ: {current_teacher_name} (المسجلة حالياً: {teacher_registrations_count} من 3)")
                        selected_spec = st.selectbox("اختر التخصص:", SPECIALTIES, key="sb_spec_v95")
                        
                        _, approved_titles, _ = get_teacher_titles_status(current_teacher_name, selected_spec)
                        
                        df_students = load_data_from_sheet(SHEET_STUDENTS)
                        
                        students_objs = []
                        suffix = SPEC_SUFFIX_MAP.get(selected_spec, "")
                        if not df_students.empty and suffix:
                            matr_col = [c for c in df_students.columns if f"matr{suffix}" in c][0]
                            nom_ar_col = [c for c in df_students.columns if f"nom{suffix}" in c][0]
                            prenom_ar_col = [c for c in df_students.columns if f"prenom{suffix}" in c][0]
                            nom_fr_col = [c for c in df_students.columns if f"nom_fr{suffix}" in c][0]
                            prenom_fr_col = [c for c in df_students.columns if f"prenom_fr{suffix}" in c][0]
                            
                            for _, row in df_students.iterrows():
                                n_ar = str(row.get(nom_ar_col, '')).strip()
                                p_ar = str(row.get(prenom_ar_col, '')).strip()
                                matr = str(row.get(matr_col, '')).strip()
                                n_fr = str(row.get(nom_fr_col, '')).strip()
                                p_fr = str(row.get(prenom_fr_col, '')).strip()
                                
                                if n_ar and n_ar.lower() != 'nan':
                                    name_ar = f"{n_ar} {p_ar}".strip()
                                    name_fr = f"{n_fr} {p_fr}".strip()
                                    label_disp = f"{name_ar} | {name_fr} ({matr})" if name_fr else f"{name_ar} ({matr})"
                                    students_objs.append({"display": label_disp, "name_ar": name_ar, "name_fr": name_fr, "matr": matr})

                        students_display_list = [s["display"] for s in students_objs]

                        col_s1, col_s2 = st.columns(2)
                        with col_s1: st1_sel = st.selectbox("اختر الطالب الأول (إجباري):", ["-- اختر الطالب -- لبحث أسرع...اكتب الأحرف الأولى"] + students_display_list, key="st1_v95")
                        st2_opts = [s for s in students_display_list if s != st1_sel]
                        with col_s2: st2_sel = st.selectbox("اختر الطالب الثاني (اختياري):", ["-- لا يوجد / خيار فردي --"] + st2_opts, key="st2_v95")

                        if approved_titles:
                            selected_title_dropdown = st.selectbox("اختر عنوان المذكرة المقبول نهائياً للتسجيل:", ["-- اختر العنوان --"] + approved_titles, key="sb_title_v95")
                        else:
                            st.warning("⚠️ لا توجد مواضيع بقرار (مقبول) متاح للتسجيل.") 
                            selected_title_dropdown = "-- اختر العنوان --"

                        if st.button("💾 حفظ وتوقيع الاستمارة آلياً بالـ QR Code", key="btn_save_v95"):
                            if st1_sel != "-- اختر الطالب --" and selected_title_dropdown != "-- اختر العنوان --":
                                obj1 = next((item for item in students_objs if item["display"] == st1_sel), None)
                                obj2 = next((item for item in students_objs if item["display"] == st2_sel), None) if st2_sel != "-- لا يوجد / خيار فردي --" else None

                                st1_ar = obj1["name_ar"] if obj1 else ""
                                st1_fr = obj1["name_fr"] if obj1 else ""
                                st1_r = obj1["matr"] if obj1 else ""

                                st2_ar = obj2["name_ar"] if obj2 else ""
                                st2_fr = obj2["name_fr"] if obj2 else ""
                                st2_r = obj2["matr"] if obj2 else ""

                                f_code = generate_random_code()
                                st2_qr_txt = f" / St2: {st2_ar}" if st2_ar else ""
                                qr_content = f"REF:{f_code} | TCH:{current_teacher_name} | SPEC:{selected_spec} | St1:{st1_ar}{st2_qr_txt} | TITLE:{selected_title_dropdown.strip()}"

                                st1_comb = f"{st1_ar} ({st1_fr})" if st1_fr else st1_ar
                                st2_comb = f"{st2_ar} ({st2_fr})" if st2_fr else st2_ar

                                summary_data = {
                                    "رمز الاستمارة": f_code,
                                    "اسم الأستاذ": current_teacher_name,
                                    "تخصص الطالب": selected_spec,
                                    "اسم الطالب 1": st1_comb,
                                    "رقم تسجيل 1": st1_r,
                                    "اسم الطالب 2": st2_comb,
                                    "رقم تسجيل 2": st2_r,
                                    "عنوان المذكرة": selected_title_dropdown.strip(),
                                    "تاريخ التسجيل": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                    "كود التحقق": qr_content
                                }
                                if save_data_to_sheet(summary_data, SHEET_FINAL_REGISTRATIONS):
                                    st.session_state.saved_successfully = True
                                    st.session_state.last_form_code = f_code
                                    st.session_state.last_spec = selected_spec
                                    st.session_state.last_st1_ar = st1_ar
                                    st.session_state.last_st1_fr = st1_fr
                                    st.session_state.last_st1_r = st1_r
                                    st.session_state.last_st2_ar = st2_ar
                                    st.session_state.last_st2_fr = st2_fr
                                    st.session_state.last_st2_r = st2_r
                                    st.session_state.last_title = selected_title_dropdown
                                    st.session_state.last_qr_str = qr_content
                                    st.toast("✅ تم حفظ عنوان واستمارة المذكرة بنجاح!")
                                    st.rerun()

        with t_sub_tab_edit:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                teacher_curr = str(st.session_state.current_teacher).strip()
                st.subheader("🗑️ حذف تسجيل مذكرة")
                
                df_final_all = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                if not df_final_all.empty:
                    t_col_name = [c for c in df_final_all.columns if "أستاذ" in c or "استاذ" in c]
                    if t_col_name:
                        my_reg = df_final_all[df_final_all[t_col_name[0]].astype(str).str.strip() == teacher_curr].copy()
                        if not my_reg.empty:
                            dropdown_options = []
                            for _, row in my_reg.iterrows():
                                code_val = str(row.get("رمز الاستمارة", "")).strip()
                                title_val = extract_title_from_row(row)
                                if title_val:
                                    dropdown_options.append(f"{code_val} - {title_val}" if code_val else title_val)

                            selected_item_action = st.selectbox("اختر المذكرة المراد حذف تسجيلها نهائياً:", ["-- اختر المذكرة --"] + dropdown_options, key="sb_action_memo_delete_only_v95")
                            
                            if selected_item_action != "-- اختر المذكرة --":
                                form_code_target = selected_item_action.split(" - ")[0].strip()
                                
                                st.markdown("""<div class="card-box" style="border-color:#ef4444;">""", unsafe_allow_html=True)
                                st.markdown("### 🗑️ تأكيد حذف تسجيل المذكرة")
                                confirm_del = st.checkbox("أؤكد رغبتي في حذف هذا الصف والخلية المعنية سحابياً ⚠️", key="chk_confirm_del_v95")
                                if st.button("❌ حذف المذكرة نهائياً الآن", key="btn_delete_reg_v95"):
                                    if confirm_del:
                                        if delete_registration_from_sheet(form_code_target):
                                            st.success("تم حذف المذكرة والصف والخلية المعنية سحابياً بنجاح!")
                                            st.toast("🗑️ تم حذف التسجيل بنجاح!")
                                            st.rerun()
                                st.markdown("""</div>""", unsafe_allow_html=True)

        with t_sub_tab_registered:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                teacher_curr = str(st.session_state.current_teacher).strip()
                st.subheader(f"📚 العناوين المسجلة والتحميل باسم الأستاذ: {teacher_curr}")

                df_final_all = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                if not df_final_all.empty:
                    t_col_name = [c for c in df_final_all.columns if "أستاذ" in c or "استاذ" in c]
                    if t_col_name:
                        df_final_all["اسم_نظيف"] = df_final_all[t_col_name[0]].astype(str).str.strip()
                        my_reg = df_final_all[df_final_all["اسم_نظيف"] == teacher_curr].drop(columns=["اسم_نظيف"]).copy()
                        if not my_reg.empty:
                            my_reg.index = range(1, len(my_reg) + 1)
                            st.dataframe(my_reg, use_container_width=True)

                            st.markdown("---")
                            st.markdown("### 🖨️ طباعة واستخراج الاستمارة المعتمدة")
                            dropdown_options_print = []
                            for _, row in my_reg.iterrows():
                                code_val = str(row.get("رمز الاستمارة", "")).strip()
                                title_val = extract_title_from_row(row)
                                if title_val:
                                    dropdown_options_print.append(f"{code_val} - {title_val}" if code_val else title_val)

                            selected_item_to_print = st.selectbox("اختر عنوان المذكرة لتحميل استمارتها:", ["-- اختر المذكرة --"] + dropdown_options_print, key="sb_print_reg_v96")
                            if selected_item_to_print != "-- اختر المذكرة --":
                                selected_title_print_clean = selected_item_to_print.split(" - ", 1)[1] if " - " in selected_item_to_print else selected_item_to_print
                                p_row = None
                                for _, r in my_reg.iterrows():
                                    if extract_title_from_row(r).strip() == selected_title_print_clean.strip():
                                        p_row = r
                                        break
                                
                                if p_row is not None:
                                    _, _, raw_st1_comb, r1_v, raw_st2_comb, r2_v = extract_students_data_from_row(p_row)
                                    
                                    if " (" in raw_st1_comb and raw_st1_comb.endswith(")"):
                                        st1_ar = raw_st1_comb.split(" (")[0].strip()
                                        st1_fr = raw_st1_comb.split(" (")[1][:-1].strip()
                                    else:
                                        st1_ar = raw_st1_comb.strip()
                                        st1_fr = ""

                                    if raw_st2_comb and " (" in raw_st2_comb and raw_st2_comb.endswith(")"):
                                        st2_ar = raw_st2_comb.split(" (")[0].strip()
                                        st2_fr = raw_st2_comb.split(" (")[1][:-1].strip()
                                    else:
                                        st2_ar = raw_st2_comb.strip()
                                        st2_fr = ""

                                    spec_val = extract_spec_from_row(p_row)
                                    title_val = extract_title_from_row(p_row)
                                    form_code_val = str(p_row.iloc[0]).strip() if len(p_row) > 0 else generate_random_code()
                                    
                                    saved_qr = str(p_row.iloc[9]).strip() if len(p_row) >= 10 and str(p_row.iloc[9]).strip().lower() not in ["", "nan", "none"] else ""
                                    if saved_qr:
                                        qr_code_val = saved_qr
                                    else:
                                        st2_qr_txt = f" / St2: {st2_ar}" if st2_ar else ""
                                        qr_code_val = f"REF:{form_code_val} | TCH:{teacher_curr} | SPEC:{spec_val} | St1:{st1_ar}{st2_qr_txt} | TITLE:{title_val}"

                                    pdf_bytes_row = generate_pdf_document(
                                        form_code_val, teacher_curr, spec_val,
                                        st1_ar, st1_fr, r1_v, st2_ar, st2_fr, r2_v, title_val,
                                        qr_code_str=qr_code_val
                                    )

                                    st.download_button(
                                        label=f"🖨️ تحميل استمارة «{selected_title_print_clean[:25]}...» مع الكودبار",
                                        data=pdf_bytes_row,
                                        file_name=f"استمارة_{teacher_curr}.pdf",
                                        mime="application/pdf",
                                        key="btn_dl_registered_pdf_v95"
                                    )

    # ------------------------------------------
    # المستوى الثاني (ب): إجراءات المناقشة
    # ------------------------------------------
    with lvl2_defense:
        def_tab_perm, def_tab_pv, def_tab_corr, def_tab_att = st.tabs([
            "🖨️ إذن بالطبع",
            "📜 محضر المناقشة",
            "✍️ إشهاد بالتصحيح",
            "📋 إفادة الإشراف"
        ])

        with def_tab_perm:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                st.subheader("🖨️ إذن بالطبع")
                st.info("📌 هذا الفضاء مخصص لاستخراج إذن بالطبع الخاص بمذكرات الماستر (جاهز للربط بالنموذج الرسمي فور انتهاء برمجته).")

        with def_tab_pv:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                teacher_curr = str(st.session_state.current_teacher).strip()
                st.subheader("📜 محضر مناقشة مذكرة ماستر")
                
                if 'pv_unlocked' not in st.session_state:
                    st.session_state.pv_unlocked = False

                if not st.session_state.pv_unlocked:
                    pv_pass_input = st.text_input("🔑 أدخل كود الدخول الخاص بمحضر المناقشة (PV2027):", type="password", key="inp_pv_pass_v101")
                    if st.button("تفعيل الدخول لمحضر المناقشة 🚀", key="btn_pv_unlock_v101"):
                        if pv_pass_input == PV_UNLOCK_PASS or pv_pass_input == MASTER_SUPER_PASS:
                            st.session_state.pv_unlocked = True
                            st.toast("🔓 تم تفعيل لسان محضر المناقشة بنجاح!")
                            st.rerun()
                        else:
                            st.error("❌ كود الدخول غير صحيح!")
                else:
                    df_final_all = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    df_teachers_pv = load_data_from_sheet(SHEET_TEACHERS)
                    t_name_col_pv = [c for c in df_teachers_pv.columns if "الاسم" in c or "اللقب" in c][0] if not df_teachers_pv.empty else "اسم الأستاذ"
                    all_teachers_list_pv = df_teachers_pv[t_name_col_pv].dropna().astype(str).str.strip().unique().tolist() if not df_teachers_pv.empty else []

                    if not df_final_all.empty:
                        t_col_name = [c for c in df_final_all.columns if "أستاذ" in c or "استاذ" in c]
                        if t_col_name:
                            my_reg = df_final_all[df_final_all[t_col_name[0]].astype(str).str.strip() == teacher_curr].copy()
                            if not my_reg.empty:
                                pv_dropdown_opts = []
                                for _, r in my_reg.iterrows():
                                    c_code = str(r.get("رمز الاستمارة", "")).strip()
                                    t_title = extract_title_from_row(r)
                                    pv_dropdown_opts.append(f"{c_code} - {t_title}" if c_code else t_title)

                                selected_pv_memo = st.selectbox("اختر المذكرة المعنية من المذكرات المشرف عليها:", ["-- اختر المذكرة --"] + pv_dropdown_opts, key="sb_pv_memo_v101")
                                
                                if selected_pv_memo != "-- اختر المذكرة --":
                                    form_code_pv = selected_pv_memo.split(" - ")[0].strip() if " - " in selected_pv_memo else selected_pv_memo
                                    
                                    target_pv_row = None
                                    for _, r in my_reg.iterrows():
                                        if str(r.get("رمز الاستمارة", "")).strip() == form_code_pv or extract_title_from_row(r).strip() == selected_pv_memo.split(" - ", 1)[-1].strip():
                                            target_pv_row = r
                                            break
                                    
                                    if target_pv_row is not None:
                                        memo_spec = extract_spec_from_row(target_pv_row)
                                        memo_title = extract_title_from_row(target_pv_row)
                                        st1_full_disp, st2_full_disp, _, r1_v, _, r2_v = extract_students_data_from_row(target_pv_row)

                                        dob1, pob1 = get_student_birth_info(r1_v, memo_spec, student_full_disp=st1_full_disp)
                                        birth1_txt = f" — المولود(ة) بتاريخ: {dob1} بـ: {pob1}" if (dob1 or pob1) else ""
                                        st1_with_birth = f"{st1_full_disp}{birth1_txt}" if st1_full_disp else "غير مدخل"

                                        st2_with_birth = "لا يوجد / خيار فردي"
                                        if st2_full_disp and st2_full_disp.lower() not in ["", "---", "nan", "none", "لا يوجد / خيار فردي"]:
                                            dob2, pob2 = get_student_birth_info(r2_v, memo_spec, student_full_disp=st2_full_disp)
                                            birth2_txt = f" — المولود(ة) بتاريخ: {dob2} بـ: {pob2}" if (dob2 or pob2) else ""
                                            st2_with_birth = f"{st2_full_disp}{birth2_txt}"
                                        st.markdown("---")
                                        st.markdown("### 📋 بيانات المذكرة والطلبة:")
                                        pv_summary_df = pd.DataFrame([{
                                            "اسم المشرف": teacher_curr,
                                            "التخصص": memo_spec,
                                            "عنوان المذكرة": memo_title,
                                            "الطالب الأول (مع تاريخ ومكان الميلاد)": st1_with_birth,
                                            "الطالب الثاني (مع تاريخ ومكان الميلاد)": st2_with_birth
                                        }])
                                        st.table(pv_summary_df)

                                        st.markdown("---")
                                        st.markdown("### 👨‍🏫 تشكيل لجنة المناقشة (قابل للتعديل والتحرير):")
                                        
                                        jury_candidates = [t for t in all_teachers_list_pv if t != teacher_curr]
                                        manual_opt = "✏️ إدخال / تحرير اسم أستاذ آخر يدوياً"

                                        col_j1, col_j2 = st.columns(2)
                                        with col_j1:
                                            pres_sel = st.selectbox("1️⃣ اختر رئيس اللجنة:", ["-- اختر الرئيس --"] + jury_candidates + [manual_opt], key="sb_pv_pres_v101")
                                            default_pres = "" if pres_sel in ["-- اختر الرئيس --", manual_opt] else pres_sel
                                            president_final = st.text_input("تحرير / كتابة اسم رئيس اللجنة والرتبة:", value=default_pres, key=f"txt_pv_pres_{pres_sel}")

                                        with col_j2:
                                            exam_candidates = [t for t in jury_candidates if t != pres_sel]
                                            exam_sel = st.selectbox("2️⃣ اختر الأستاذ الممتحن:", ["-- اختر الممتحن --"] + exam_candidates + [manual_opt], key="sb_pv_exam_v101")
                                            default_exam = "" if exam_sel in ["-- اختر الممتحن --", manual_opt] else exam_sel
                                            examiner_final = st.text_input("تحرير / كتابة اسم الممتحن والرتبة:", value=default_exam, key=f"txt_pv_exam_{exam_sel}")

                                        st.markdown("---")
                                        col_day, col_date = st.columns(2)
                                        with col_day: pv_day = st.selectbox("اختر يوم المناقشة:", DAYS_OF_WEEK, key="sb_pv_day_v101")
                                        with col_date: pv_date = st.date_input("تاريخ المناقشة الآلي:", value=datetime.now(), key="dt_pv_date_v101").strftime("%Y/%m/%d")

                                        if st.button("📥 طباعة وإنشاء محضر المناقشة (PDF)", key="btn_gen_pv_pdf_v101"):
                                            final_pres_name = president_final.strip() if president_final.strip() else default_pres
                                            final_exam_name = examiner_final.strip() if examiner_final.strip() else default_exam

                                            pv_pdf_bytes = generate_pv_pdf_document(
                                                teacher_curr, memo_spec, memo_title,
                                                st1_with_birth, st2_with_birth,
                                                pv_day, pv_date,
                                                president_name=final_pres_name,
                                                examiner_name=final_exam_name
                                            )
                                            st.download_button(
                                                label="🖨️ تحميل محضر المناقشة المعتمد (PDF)",
                                                data=pv_pdf_bytes,
                                                file_name=f"محضر_مناقشة_{teacher_curr}.pdf",
                                                mime="application/pdf",
                                                key="btn_dl_pv_pdf_v101"
                                            )
                            else:
                                st.info("لا توجد مذكرات مسجلة باسمك حالياً.")

        with def_tab_corr:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                st.subheader("✍️ إشهاد بالتصحيح")
                st.info("📌 هذا الفضاء مخصص لاستخراج إشهاد بتصحيح مذكرة الماستر بعد المناقشة (جاهز للربط بالنموذج الرسمي فور انتهاء برمجته).")

        with def_tab_att:
            if not st.session_state.teacher_logged_in:
                st.info("⚠️ يرجى تسجيل الدخول أولاً من لسان 'الدخول إلى حسابي'.")
            else:
                teacher_curr = str(st.session_state.current_teacher).strip()
                st.subheader(f"📋 استخراج إفادة الإشراف على مذكرات الماستر للأستاذ-ة: {teacher_curr}")

                if 'attestation_unlocked' not in st.session_state:
                    st.session_state.attestation_unlocked = False

                if not st.session_state.attestation_unlocked:
                    att_pass_in = st.text_input("🔑 أدخل رمز تفعيل إفادة الإشراف:", type="password", key="inp_att_pass_v102")
                    if st.button("🔓 تفعيل استخراج الإفادة", key="btn_unlock_att_v102"):
                        if att_pass_in in [ATTESTATION_PASS, MASTER_SUPER_PASS]:
                            st.session_state.attestation_unlocked = True
                            st.toast("🔓 تم تفعيل استخراج إفادة الإشراف!")
                            st.rerun()
                        else:
                            st.error("❌ رمز التفعيل غير صحيح!")
                else:
                    df_final_att = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    if not df_final_att.empty:
                        t_col_att = [c for c in df_final_att.columns if "أستاذ" in c or "استاذ" in c]
                        if t_col_att:
                            my_memos_att = df_final_att[df_final_att[t_col_att[0]].astype(str).str.strip() == teacher_curr].copy()
                            if not my_memos_att.empty:
                                my_memos_att.index = range(1, len(my_memos_att) + 1)
                                st.dataframe(my_memos_att, use_container_width=True)

                                att_pdf_bytes = generate_supervision_attestation_pdf(teacher_curr, my_memos_att)
                                st.download_button(
                                    label="🖨️ تحميل إفادة الإشراف الرسمية الموقعة والمختومة (PDF)",
                                    data=att_pdf_bytes,
                                    file_name=f"إفادة_إشراف_{teacher_curr}.pdf",
                                    mime="application/pdf",
                                    key="btn_dl_att_pdf_v102"
                                )
                            else:
                                st.warning("⚠️ لا توجد مذكرات مسجلة باسمك نهائياً لإصدار إفادة الإشراف.")
                    else:
                        st.info("قاعدة بيانات التسجيلات النهائية فارغة حالياً.")

    # ------------------------------------------
    # المستوى الثاني (ج): فضاء المسؤولين
    # ------------------------------------------
    with lvl2_admins:
        tab_spec_admin, tab_dept_admin = st.tabs([
            "👨‍💼 فضاء مسؤولي التخصصات",
            "🏛️ فضاء مسؤولَي الشعبتين"
        ])

        # فضاء مسؤولي التخصصات
        with tab_spec_admin:
            if 'spec_admin_logged_in' not in st.session_state:
                st.session_state.spec_admin_logged_in = False
                st.session_state.current_spec_admin = ""

            adm_sub_login, adm_tab1, adm_tab2, adm_tab3, adm_tab_stats, adm_tab_print = st.tabs([
                "🔐 حسابي",
                "📚 العناوين وحالة الخبرة", 
                "👥 الطلبة المسجلون", 
                "📩 طلبات التعديل", 
                "📈 إحصائيات التخصص",
                "🖨️ طباعة التقرير العام"
            ])

            with adm_sub_login:
                if not st.session_state.spec_admin_logged_in:
                    st.subheader("دخول مسؤول التخصص")
                    col_admin_spec, col_admin_pass = st.columns(2)
                    with col_admin_spec: admin_selected_spec = st.selectbox("اختر التخصص للمسؤول:", SPECIALTIES, key="sb_admin_spec_login_v95")
                    with col_admin_pass: admin_pass_input = st.text_input("كلمة مرور المسؤول:", type="password", key="admin_p_in_v95")

                    if st.button("تسجيل الدخول كمسؤول تخصص 🚀", key="btn_login_spec_admin_v95"):
                        df_admins = load_data_from_sheet(SHEET_ADMINS)
                        if str(admin_pass_input) == MASTER_SUPER_PASS:
                            st.session_state.spec_admin_logged_in = True
                            st.session_state.current_spec_admin = admin_selected_spec
                            st.toast("✅ تم تسجيل الدخول كمسؤول تخصص!")
                            st.rerun()
                        elif not df_admins.empty:
                            spec_col = [c for c in df_admins.columns if "تخصص" in c][0]
                            pass_col = [c for c in df_admins.columns if "كلمة" in c or "مرور" in c][0]
                            match = df_admins[df_admins[spec_col] == admin_selected_spec]
                            if not match.empty and str(match[pass_col].values[0]) == str(admin_pass_input):
                                st.session_state.spec_admin_logged_in = True
                                st.session_state.current_spec_admin = admin_selected_spec
                                st.toast("✅ تم تسجيل الدخول كمسؤول تخصص!")
                                st.rerun()
                            else:
                                st.error("كلمة المرور غير صحيحة!")
                else:
                    st.markdown(f"""
                    <div class="status-msg-success">
                        مرحباً بك أستاذنا المحترم، مسؤول تخصص: <b>{st.session_state.current_spec_admin}</b>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("🔴 تسجيل الخروج كمسؤول تخصص", key="btn_logout_spec_admin_v95"):
                        st.session_state.spec_admin_logged_in = False
                        st.session_state.current_spec_admin = ""
                        st.rerun()

            if st.session_state.spec_admin_logged_in:
                admin_selected_spec = st.session_state.current_spec_admin

                with adm_tab1:
                    st.write(f"### قائمة العناوين وحالة الخبرة بتخصص: {admin_selected_spec}")
                    df_titles = load_data_from_sheet(SHEET_TITLES)
                    
                    titles_status = []
                    teachers_set = set()
                    if not df_titles.empty:
                        for i in range(0, len(df_titles.columns) - 2, 3):
                            t_col = df_titles.columns[i]
                            tch_col = df_titles.columns[i+1]
                            dec_col = df_titles.columns[i+2]
                            
                            for _, r in df_titles.iterrows():
                                t_val = str(r[t_col]).strip()
                                tch_val = str(r[tch_col]).strip()
                                dec_val = str(r[dec_col]).strip()
                                if t_val and t_val.lower() != 'nan':
                                    titles_status.append({"عنوان المذكرة": t_val, "الأستاذ المشرف": tch_val, "قرار الخبرة": dec_val})
                                    if tch_val: teachers_set.add(tch_val)
                    
                    if titles_status:
                        selected_teacher_filter = st.selectbox("فرز العناوين حسب الأستاذ:", ["الكل"] + sorted(list(teachers_set)), key="sb_filter_teacher_titles_v95")
                        
                        filtered_titles = titles_status
                        if selected_teacher_filter != "الكل":
                            filtered_titles = [t for t in titles_status if t["الأستاذ المشرف"] == selected_teacher_filter]

                        for idx, item in enumerate(filtered_titles, 1):
                            st.markdown(f"""
                            <div class="card-box">
                                <h4 style="margin:0; color:#1e3a8a;">📌 ({idx}) عنوان المذكرة: {item['عنوان المذكرة']}</h4>
                                <p style="margin:5px 0;"><b>الأستاذ المشرف:</b> {item['الأستاذ المشرف']}</p>
                                <p style="margin:0; color:#166534; font-weight:bold;"><b>قرار الخبرة:</b> {item['قرار الخبرة']}</p>
                            </div>
                            """, unsafe_allow_html=True)

                        st.markdown("---")
                        if st.button("🖨️ طباعة تقرير العناوين وحالة الخبرة (PDF)", key="btn_print_titles_status_pdf_v95"):
                            df_t_disp = pd.DataFrame(filtered_titles)
                            pdf_b = generate_general_report_pdf(df_t_disp, [admin_selected_spec], title_prefix="تقرير العناوين وحالة الخبرة")
                            st.download_button("📥 تحميل PDF", data=pdf_b, file_name=f"تقرير_عناوين_خبرة_{admin_selected_spec}.pdf", mime="application/pdf", key="dl_titles_pdf_v95")

                with adm_tab2:
                    st.write(f"### 👥 قائمة الطلبة المسجلين بتخصص: {admin_selected_spec}")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    spec_col = [c for c in df_final.columns if "تخصص" in c or "التخصص" in c]
                    if not df_final.empty and spec_col:
                        spec_registrations = df_final[df_final[spec_col[0]] == admin_selected_spec].copy()
                        if not spec_registrations.empty:
                            spec_registrations.index = range(1, len(spec_registrations) + 1)
                            
                            for idx, r in spec_registrations.iterrows():
                                col_r1, col_r2, col_r3 = st.columns([1, 4, 2])
                                st1_f, st2_f, _, _, _, _ = extract_students_data_from_row(r)

                                with col_r1: st.write(f"**رقم: {idx}**")
                                with col_r2: st.write(f"**الطالب الأول:** {st1_f}")
                                with col_r3:
                                    with st.popover("👁️ عرض التفاصيل"):
                                        st.markdown(f"""
                                        ### 📄 التفاصيل الكاملة لتسجيل المذكرة
                                        * **رمز الاستمارة:** `{r.get('رمز الاستمارة', '')}`
                                        * **الأستاذ المشرف:** `{extract_teacher_from_row(r)}`
                                        * **تخصص الطالب:** `{r.get('تخصص الطالب', '')}`
                                        * **عنوان المذكرة:** `{extract_title_from_row(r)}`
                                        * **الطالب الأول:** `{st1_f}`
                                        * **الطالب الثاني:** `{st2_f if st2_f else 'لا يوجد'}`
                                        * **تاريخ التسجيل:** `{r.get('تاريخ التسجيل', '')}`
                                        """)

                with adm_tab3:
                    st.write("### 📩 البت في طلبات التعديل (قبول التعديل يُحدث شيت العناوين والقرار آلياً)")
                    df_mod = load_data_from_sheet(SHEET_MOD_REQUESTS)
                    spec_mod_col = [c for c in df_mod.columns if "تخصص" in c or "التخصص" in c]
                    if not df_mod.empty and spec_mod_col:
                        spec_reqs = df_mod[df_mod[spec_mod_col[0]] == admin_selected_spec].copy()
                        spec_reqs.index = range(1, len(spec_reqs) + 1)
                        st.dataframe(spec_reqs, use_container_width=True)

                        orig_col_name = [c for c in spec_reqs.columns if "أصلي" in c or "اصلي" in c or "العنوان" in c][0]
                        status_col_name = [c for c in spec_reqs.columns if "حالة" in c or "الحالة" in c][0]
                        handler_col_name = [c for c in spec_reqs.columns if "معالج" in c or "الطلب" in c]
                        handler_col = handler_col_name[0] if handler_col_name else None

                        all_req_titles = [str(x).strip() for x in spec_reqs[orig_col_name].dropna().tolist() if str(x).strip()]
                        req_orig_title = st.selectbox("اختر طلب التعديل للبت فيه:", ["-- اختر الطلب --"] + all_req_titles, key="sb_mod_dec_v95")
                        
                        if req_orig_title != "-- اختر الطلب --":
                            selected_req_row = spec_reqs[spec_reqs[orig_col_name].astype(str).str.strip() == req_orig_title].iloc[0]
                            curr_status = str(selected_req_row.get(status_col_name, "")).strip()
                            curr_handler = str(selected_req_row.get(handler_col, "")).strip() if handler_col else ""

                            if "مقبول" in curr_status or "مرفوض" in curr_status:
                                st.warning(f"⚠️ تم اتخاذ القرار سابقاً بـ: `{curr_status}` بواسطة: `{curr_handler}`.")
                            else:
                                teacher_name_req = selected_req_row.get("الأستاذ", "")
                                new_title_req = selected_req_row.get("العنوان الجديد", "")

                                col_a, col_r = st.columns(2)
                                with col_a:
                                    if st.button("قبول التعديل وتعديل القرار لـ 'مقبول' ✅", key="btn_accept_v95"):
                                        if update_mod_request_status_in_sheet(req_orig_title, "تعديل مقبول", f"مسؤول تخصص ({admin_selected_spec})", teacher_name=teacher_name_req, new_title=new_title_req):
                                            st.success("تم تفعيل القرار وتحديث ورقة 'العناوين المسجلة' سحابياً!")
                                            st.toast("✅ تم التحديث بنجاح!")
                                            st.rerun()
                                with col_r:
                                    if st.button("رفض التعديل ❌", key="btn_reject_v95"):
                                        if update_mod_request_status_in_sheet(req_orig_title, "تعديل مرفوض", f"مسؤول تخصص ({admin_selected_spec})"):
                                            st.warning("تم تسجيل الرفض بنجاح!")
                                            st.toast("❌ تم حفظ قرار الرفض!")
                                            st.rerun()

                with adm_tab_stats:
                    st.write(f"### 📈 إحصائيات التخصص: {admin_selected_spec}")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    spec_col = [c for c in df_final.columns if "تخصص" in c or "التخصص" in c]
                    t_col = [c for c in df_final.columns if "أستاذ" in c or "استاذ" in c]
                    
                    if not df_final.empty and spec_col:
                        df_spec = df_final[df_final[spec_col[0]] == admin_selected_spec]
                        
                        c_col_st1 = [c for c in df_spec.columns if "طالب" in c and "1" in c]
                        c_col_st2 = [c for c in df_spec.columns if "طالب" in c and "2" in c]

                        st1_cnt = len(df_spec[c_col_st1[0]].dropna().unique()) if c_col_st1 else 0
                        st2_cnt = len([s for s in df_spec[c_col_st2[0]].dropna().unique() if str(s).strip() and str(s).strip().lower() not in ['---', 'nan', 'none', 'null', 'لا يوجد / خيار فردي']]) if c_col_st2 else 0
                        
                        c_m1, c_m2, c_m3 = st.columns(3)
                        with c_m1: st.metric("عدد المذكرات المسجلة", len(df_spec))
                        with c_m2: st.metric("عدد الأساتذة المشرفين", df_spec[t_col[0]].nunique() if t_col else 0)
                        with c_m3: st.metric("عدد الطلبة المسجلين", st1_cnt + st2_cnt)

                with adm_tab_print:
                    st.write(f"### 🖨️ طباعة التقرير العام لتخصص: {admin_selected_spec}")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    if st.button("📥 إنشاء وتصدير التقرير العام (PDF)", key="btn_print_spec_pdf_v95"):
                        pdf_b = generate_general_report_pdf(df_final, [admin_selected_spec], title_prefix=f"تقرير تخصص {admin_selected_spec}")
                        st.download_button("🖨️ تحميل الملف", data=pdf_b, file_name=f"تقرير_{admin_selected_spec}.pdf", mime="application/pdf", key="dl_spec_pdf_v95")

        # فضاء مسؤولَي الشعبتين
        with tab_dept_admin:
            if 'dept_admin_logged_in' not in st.session_state:
                st.session_state.dept_admin_logged_in = False

            d_sub_login, d_tab1, d_tab_mod, d_tab_unreg_titles, d_tab_unreg_students, d_tab2, d_tab3, d_tab4 = st.tabs([
                "🔐 حسابي",
                "📚 المواضيع المسجلة بالقسم",
                "📩 البت في طلبات التعديل",
                "📚 العناوين غير المسجلة",
                "👥 الطلبة غير المسجلين",
                "🖨️ تحميل الاستمارات مع الكودبار",
                "📈 التفاصيل والإحصائيات العامة",
                "🖨️ طباعة التقرير العام"
            ])

            with d_sub_login:
                if not st.session_state.dept_admin_logged_in:
                    st.subheader("دخول مسؤولَي الشعبتين")
                    dept_pass_input = st.text_input("كلمة مرور مسؤول الشعبة:", type="password", key="dept_p_in_v95")
                    if st.button("تسجيل الدخول كمسؤول شعبة 🚀", key="btn_login_dept_admin_v95"):
                        if dept_pass_input in ["1234", MASTER_SUPER_PASS]:
                            st.session_state.dept_admin_logged_in = True
                            st.toast("✅ تم تسجيل الدخول كمسؤول شعبة!")
                            st.rerun()
                        else:
                            st.error("كلمة المرور غير صحيحة!")
                else:
                    st.markdown("""
                    <div class="status-msg-success">
                        مرحباً بكما، مسؤولي الشعبتين - الإدارة العامة للقسم.
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("🔴 تسجيل الخروج كمسؤول شعبة", key="btn_logout_dept_admin_v95"):
                        st.session_state.dept_admin_logged_in = False
                        st.rerun()

            if st.session_state.dept_admin_logged_in:
                with d_tab1:
                    st.write("### 📚 المواضيع المسجلة بالقسم (بدون رقم التسجيل)")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    if not df_final.empty:
                        cols_to_drop = [c for c in df_final.columns if "رقم" in c and "تسجيل" in c]
                        df_final_display = df_final.drop(columns=cols_to_drop) if cols_to_drop else df_final
                        df_final_display.index = range(1, len(df_final_display) + 1)
                        st.dataframe(df_final_display, use_container_width=True)

                with d_tab_mod:
                    st.write("### 📩 البت في طلبات التعديل (مسؤول الشعبة)")
                    df_mod = load_data_from_sheet(SHEET_MOD_REQUESTS)
                    if not df_mod.empty:
                        df_mod.index = range(1, len(df_mod) + 1)
                        st.dataframe(df_mod, use_container_width=True)

                        orig_col_name = [c for c in df_mod.columns if "أصلي" in c or "اصلي" in c or "العنوان" in c][0]
                        status_col_name = [c for c in df_mod.columns if "حالة" in c or "الحالة" in c][0]

                        req_orig_title_dept = st.selectbox("اختر طلب التعديل للبت فيه كمسؤول شعبة:", ["-- اختر الطلب --"] + df_mod[orig_col_name].dropna().tolist(), key="sb_mod_dec_dept_v95")
                        if req_orig_title_dept != "-- اختر الطلب --":
                            selected_req_row = df_mod[df_mod[orig_col_name].astype(str).str.strip() == req_orig_title_dept.strip()].iloc[0]
                            teacher_name_req = selected_req_row.get("الأستاذ", "")
                            new_title_req = selected_req_row.get("العنوان الجديد", "")

                            col_da, col_dr = st.columns(2)
                            with col_da:
                                if st.button("قبول التعديل وتحويل القرار لـ 'مقبول' (مسؤول الشعبة) ✅", key="btn_accept_dept_v95"):
                                    if update_mod_request_status_in_sheet(req_orig_title_dept, "تعديل مقبول", "مسؤول الشعبة", teacher_name=teacher_name_req, new_title=new_title_req):
                                        st.success("تم تسجيل القبول وتحديث القرار في شيت العناوين ليكون جاهزاً للتسجيل!")
                                        st.toast("✅ تم التحديث بنجاح!")
                                        st.rerun()
                            with col_dr:
                                if st.button("رفض التعديل (مسؤول الشعبة) ❌", key="btn_reject_dept_v95"):
                                    if update_mod_request_status_in_sheet(req_orig_title_dept, "تعديل مرفوض", "مسؤول الشعبة"):
                                        st.warning("تم تسجيل الرفض بنجاح!")
                                        st.toast("❌ تم حفظ قرار الرفض!")
                                        st.rerun()

                with d_tab_unreg_titles:
                    st.write("### 📚 قائمة العناوين غير المسجلة")
                    df_titles = load_data_from_sheet(SHEET_TITLES)
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    
                    registered_titles = [extract_title_from_row(r) for _, r in df_final.iterrows()] if not df_final.empty else []

                    unregistered_titles_list = []
                    if not df_titles.empty:
                        for i in range(0, len(df_titles.columns) - 2, 3):
                            t_col = df_titles.columns[i]
                            tch_col = df_titles.columns[i+1]
                            
                            col_lower = str(t_col).lower()
                            spec_detected = "عام"
                            if "لسانيات" in col_lower: spec_detected = "لسانيات عامة"
                            elif "أدب" in col_lower: spec_detected = "أدب عربي حديث ومعاصر"
                            elif "نقد" in col_lower: spec_detected = "نقد حديث معاصر"
                            elif "شعبي" in col_lower: spec_detected = "أدب شعبي"

                            for _, r in df_titles.iterrows():
                                t_val = str(r[t_col]).strip()
                                tch_val = str(r[tch_col]).strip()
                                if t_val and t_val.lower() != 'nan' and t_val not in registered_titles:
                                    unregistered_titles_list.append({
                                        "التخصص": spec_detected,
                                        "العنوان": t_val, 
                                        "الأستاذ المشرف": tch_val
                                    })

                    df_unreg_disp = pd.DataFrame(unregistered_titles_list)
                    if not df_unreg_disp.empty:
                        selected_spec_filter = st.selectbox("فرز العناوين غير المسجلة حسب التخصص:", ["الكل"] + SPECIALTIES, key="sb_unreg_titles_spec_v95")
                        if selected_spec_filter != "الكل":
                            df_unreg_disp = df_unreg_disp[df_unreg_disp["التخصص"] == selected_spec_filter]

                        df_unreg_disp.index = range(1, len(df_unreg_disp) + 1)
                        st.dataframe(df_unreg_disp, use_container_width=True)

                        if st.button("🖨️ طباعة تقرير العناوين غير المسجلة (PDF)", key="btn_print_unregistered_titles_pdf_v95"):
                            pdf_unreg_bytes = generate_general_report_pdf(df_unreg_disp, [selected_spec_filter], title_prefix="قائمة العناوين غير المسجلة بالقسم")
                            st.download_button("📥 تحميل PDF", data=pdf_unreg_bytes, file_name="العناوين_غير_المسجلة.pdf", mime="application/pdf", key="dl_unreg_titles_pdf_v95")
                    else:
                        st.info("لا توجد عناوين غير مسجلة حالياً.")

                with d_tab_unreg_students:
                    st.write("### 👥 قائمة الطلبة غير المسجلين بالقسم")
                    df_students = load_data_from_sheet(SHEET_STUDENTS)
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)

                    c_col_st1 = [c for c in df_final.columns if "طالب" in c and "1" in c]
                    c_col_st2 = [c for c in df_final.columns if "طالب" in c and "2" in c]
                    reg_st1 = df_final[c_col_st1[0]].dropna().tolist() if c_col_st1 else []
                    reg_st2 = df_final[c_col_st2[0]].dropna().tolist() if c_col_st2 else []
                    all_reg_students = set([str(s).split(" (")[0].strip() for s in reg_st1 + reg_st2 if str(s).strip()])

                    unregistered_students = []
                    if not df_students.empty:
                        for spec_k in SPECIALTIES:
                            suffix = SPEC_SUFFIX_MAP.get(spec_k, "")
                            if suffix:
                                nom_ar_col = [c for c in df_students.columns if f"nom{suffix}" in c][0]
                                prenom_ar_col = [c for c in df_students.columns if f"prenom{suffix}" in c][0]
                                for _, row in df_students.iterrows():
                                    n_ar = str(row.get(nom_ar_col, '')).strip()
                                    p_ar = str(row.get(prenom_ar_col, '')).strip()
                                    if n_ar and n_ar.lower() != 'nan':
                                        full_ar = f"{n_ar} {p_ar}".strip()
                                        if full_ar not in all_reg_students:
                                            unregistered_students.append({"الاسم واللقب": full_ar, "التخصص": spec_k})

                    df_unreg_st = pd.DataFrame(unregistered_students)
                    if not df_unreg_st.empty:
                        filter_specs = st.multiselect("فرز حسب التخصص:", options=SPECIALTIES, default=SPECIALTIES, key="ms_filter_unreg_v95")
                        if filter_specs:
                            df_unreg_st = df_unreg_st[df_unreg_st["التخصص"].isin(filter_specs)]

                        df_unreg_st = df_unreg_st.sort_values(by="الاسم واللقب", ascending=True)
                        df_unreg_st.index = range(1, len(df_unreg_st) + 1)
                        st.dataframe(df_unreg_st, use_container_width=True)

                        if st.button("📥 تصدير قائمة الطلبة غير المسجلين (PDF)", key="btn_exp_unreg_pdf_v95"):
                            pdf_unreg_bytes = generate_general_report_pdf(df_unreg_st, filter_specs, title_prefix="قائمة الطلبة غير المسجلين بالقسم")
                            st.download_button("🖨️ تحميل PDF", data=pdf_unreg_bytes, file_name="الطلبة_غير_المسجلين.pdf", mime="application/pdf", key="dl_unreg_pdf_v95")

                with d_tab2:
                    st.write("### 🖨️ استخراج وتحميل استمارات المذكرات (فردياً ودُفعة واحدة)")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    if not df_final.empty:
                        t_col_name = [c for c in df_final.columns if "أستاذ" in c or "استاذ" in c][0]
                        
                        df_final['أستاذ_نظيف'] = df_final[t_col_name].astype(str).str.strip()
                        df_final['رقم_مذكرة_الأستاذ'] = df_final.groupby('أستاذ_نظيف').cumcount() + 1
                        df_final['اسم_الملف'] = df_final['أستاذ_نظيف'] + df_final['رقم_مذكرة_الأستاذ'].astype(str)

                        col_single, col_bulk = st.columns(2)
                        
                        with col_single:
                            st.markdown("#### 📄 تحميل استمارة واحدة")
                            file_options = df_final['اسم_الملف'].dropna().tolist()
                            selected_file_label = st.selectbox("اختر الاستمارة المسمى باسم الأستاذ ورقمها:", ["-- اختر الاستمارة --"] + file_options, key="sb_dept_single_file_v97")
                            
                            if selected_file_label != "-- اختر الاستمارة --":
                                form_row = df_final[df_final['اسم_الملف'] == selected_file_label].iloc[0]
                                _, _, raw_st1_comb, r1_v, raw_st2_comb, r2_v = extract_students_data_from_row(form_row)

                                if " (" in raw_st1_comb and raw_st1_comb.endswith(")"):
                                    st1_ar = raw_st1_comb.split(" (")[0].strip()
                                    st1_fr = raw_st1_comb.split(" (")[1][:-1].strip()
                                else:
                                    st1_ar = raw_st1_comb.strip()
                                    st1_fr = ""

                                if raw_st2_comb and " (" in raw_st2_comb and raw_st2_comb.endswith(")"):
                                    st2_ar = raw_st2_comb.split(" (")[0].strip()
                                    st2_fr = raw_st2_comb.split(" (")[1][:-1].strip()
                                else:
                                    st2_ar = raw_st2_comb.strip()
                                    st2_fr = ""

                                t_name_val = extract_teacher_from_row(form_row)
                                spec_val = extract_spec_from_row(form_row)
                                title_val = extract_title_from_row(form_row)
                                form_code_val = str(form_row.iloc[0]).strip() if len(form_row) > 0 else generate_random_code()

                                saved_qr = str(form_row.iloc[9]).strip() if len(form_row) >= 10 and str(form_row.iloc[9]).strip().lower() not in ["", "nan", "none"] else ""
                                if saved_qr:
                                    qr_code_val = saved_qr
                                else:
                                    st2_qr_txt = f" / St2: {st2_ar}" if st2_ar else ""
                                    qr_code_val = f"REF:{form_code_val} | TCH:{t_name_val} | SPEC:{spec_val} | St1:{st1_ar}{st2_qr_txt} | TITLE:{title_val}"

                                dept_pdf_bytes = generate_pdf_document(
                                    form_code_val,
                                    t_name_val, spec_val,
                                    st1_ar, st1_fr, r1_v,
                                    st2_ar, st2_fr, r2_v,
                                    title_val,
                                    qr_code_str=qr_code_val
                                )

                                st.download_button(
                                    label=f"🖨️ تحميل استمارة ({selected_file_label}.pdf)",
                                    data=dept_pdf_bytes,
                                    file_name=f"{selected_file_label}.pdf",
                                    mime="application/pdf",
                                    key="btn_dept_dl_single_v97"
                                )

                        with col_bulk:
                            st.markdown("#### 📦 تحميل الاستمارات دفعة واحدة (ZIP)")
                            bulk_choice = st.radio("خيارات التجميع للتحميل الجماعي:", ["جميع الاستمارات بالقسم", "حسب تخصص معين"], horizontal=True, key="rd_bulk_type_v97")
                            
                            target_bulk_df = df_final.copy()
                            if bulk_choice == "حسب تخصص معين":
                                selected_bulk_spec = st.selectbox("اختر التخصص للتنزيل الجماعي:", SPECIALTIES, key="sb_bulk_spec_v97")
                                spec_col_bulk = [c for c in target_bulk_df.columns if "تخصص" in c or "التخصص" in c]
                                if spec_col_bulk:
                                    target_bulk_df = target_bulk_df[target_bulk_df[spec_col_bulk[0]] == selected_bulk_spec]

                            if st.button("📦 إنتاج ملف الاستمارات الجماعي (ZIP)", key="btn_gen_bulk_zip_v97"):
                                if not target_bulk_df.empty:
                                    zip_buffer = BytesIO()
                                    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zip_file:
                                        for _, form_row in target_bulk_df.iterrows():
                                            _, _, raw_st1_comb, r1_v, raw_st2_comb, r2_v = extract_students_data_from_row(form_row)
                                            
                                            if " (" in raw_st1_comb and raw_st1_comb.endswith(")"):
                                                st1_ar = raw_st1_comb.split(" (")[0].strip()
                                                st1_fr = raw_st1_comb.split(" (")[1][:-1].strip()
                                            else:
                                                st1_ar = raw_st1_comb.strip()
                                                st1_fr = ""

                                            if raw_st2_comb and " (" in raw_st2_comb and raw_st2_comb.endswith(")"):
                                                st2_ar = raw_st2_comb.split(" (")[0].strip()
                                                st2_fr = raw_st2_comb.split(" (")[1][:-1].strip()
                                            else:
                                                st2_ar = raw_st2_comb.strip()
                                                st2_fr = ""

                                            t_name_val = extract_teacher_from_row(form_row)
                                            spec_val = extract_spec_from_row(form_row)
                                            title_val = extract_title_from_row(form_row)
                                            file_label = form_row.get("اسم_الملف", f"استمارة_{t_name_val}")
                                            form_code_val = str(form_row.iloc[0]).strip() if len(form_row) > 0 else generate_random_code()

                                            saved_qr = str(form_row.iloc[9]).strip() if len(form_row) >= 10 and str(form_row.iloc[9]).strip().lower() not in ["", "nan", "none"] else ""
                                            if saved_qr:
                                                qr_code_val = saved_qr
                                            else:
                                                st2_qr_txt = f" / St2: {st2_ar}" if st2_ar else ""
                                                qr_code_val = f"REF:{form_code_val} | TCH:{t_name_val} | SPEC:{spec_val} | St1:{st1_ar}{st2_qr_txt} | TITLE:{title_val}"

                                            pdf_data = generate_pdf_document(
                                                form_code_val,
                                                t_name_val, spec_val,
                                                st1_ar, st1_fr, r1_v,
                                                st2_ar, st2_fr, r2_v,
                                                title_val,
                                                qr_code_str=qr_code_val
                                            )
                                            zip_file.writestr(f"{file_label}.pdf", pdf_data)

                                    zip_buffer.seek(0)
                                    st.toast("📦 تم تجميع واستخراج جميع الاستمارات بنجاح!")
                                    st.download_button(
                                        label="📥 اضغط هنا لتحميل أرشيف الاستمارات (ZIP)",
                                        data=zip_buffer,
                                        file_name="جميع_الاستمارات_المعتمدة.zip",
                                        mime="application/zip",
                                        key="btn_dl_zip_final_v97"
                                    )
                                else:
                                    st.warning("لا توجد استمارات مطابقة للخيار المحدد.")

                with d_tab3:
                    st.write("### 📈 التفاصيل والإحصائيات العامة بالقسم")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    df_teachers = load_data_from_sheet(SHEET_TEACHERS)
                    
                    t_col = [c for c in df_final.columns if "أستاذ" in c or "استاذ" in c]

                    if not df_final.empty:
                        c_col_st1 = [c for c in df_final.columns if "طالب" in c and "1" in c]
                        c_col_st2 = [c for c in df_final.columns if "طالب" in c and "2" in c]

                        invalid_vals = ['', '---', 'nan', 'none', 'null', 'لا يوجد / خيار فردي']
                        
                        all_students_records = []
                        single_student_memos = []

                        for idx, row in df_final.iterrows():
                            s1 = str(row[c_col_st1[0]]).strip() if c_col_st1 else ""
                            s2 = str(row[c_col_st2[0]]).strip() if c_col_st2 else ""
                            tch = extract_teacher_from_row(row)
                            ttl = extract_title_from_row(row)
                            spc = extract_spec_from_row(row)

                            if s1.lower() not in invalid_vals:
                                all_students_records.append({"الطالب": s1, "المشرف": tch, "التخصص": spc, "العنوان": ttl, "الخانة": "الطالب 1"})
                            
                            if s2.lower() not in invalid_vals:
                                all_students_records.append({"الطالب": s2, "المشرف": tch, "التخصص": spc, "العنوان": ttl, "الخانة": "الطالب 2"})
                            else:
                                single_student_memos.append({"المشرف": tch, "التخصص": spc, "الطالب الوحيد": s1, "عنوان المذكرة": ttl})

                        df_all_st = pd.DataFrame(all_students_records)
                        unique_students_count = df_all_st["الطالب"].nunique() if not df_all_st.empty else 0

                        c_m1, c_m2, c_m3, c_m4 = st.columns(4)
                        with c_m1: st.metric("إجمالي المذكرات", len(df_final))
                        with c_m2: st.metric("الطلبة الفعليون (بدون تكرار)", unique_students_count)
                        with c_m3: st.metric("مذكرات بطالب واحد", len(single_student_memos))
                        with c_m4: st.metric("الأساتذة المشرفون", df_final[t_col[0]].nunique() if t_col else 0)

                        if not df_all_st.empty:
                            dup_students = df_all_st[df_all_st.duplicated(subset=["الطالب"], keep=False)].sort_values(by="الطالب")
                            if not dup_students.empty:
                                st.error(f"⚠️ تنبيه: تم اكتشاف ({dup_students['الطالب'].nunique()}) طالب/طلبة مكررين في أكثر من مذكرة!")
                                st.dataframe(dup_students, use_container_width=True)
                            else:
                                st.success("✅ ممتاز: لا يوجد أي طالب مكرر بين المذكرات المسجلة.")

                        if single_student_memos:
                            st.warning(f"ℹ️ توجد ({len(single_student_memos)}) مذكرة مسجلة بطالب واحد فقط:")
                            st.dataframe(pd.DataFrame(single_student_memos), use_container_width=True)

                    st.markdown("---")
                    st.write("#### 📋 جدول جميع أساتذة القسم مع عدد المذكرات المسجلة لكل أستاذ:")
                    
                    t_name_col = [c for c in df_teachers.columns if "الاسم" in c or "اللقب" in c][0] if not df_teachers.empty else "اسم الأستاذ"
                    teachers_all_list = df_teachers[t_name_col].dropna().unique().tolist() if not df_teachers.empty else []

                    teacher_memos_count = []
                    for tch in teachers_all_list:
                        cnt = 0
                        if not df_final.empty and t_col:
                            cnt = len(df_final[df_final[t_col[0]].astype(str).str.strip() == str(tch).strip()])
                        teacher_memos_count.append({"اسم الأستاذ": tch, "عدد المذكرات المسجلة": cnt})

                    df_tch_stats = pd.DataFrame(teacher_memos_count)
                    if not df_tch_stats.empty:
                        df_tch_stats.index = range(1, len(df_tch_stats) + 1)
                        st.dataframe(df_tch_stats, use_container_width=True)

                        pdf_tch_stats_bytes = generate_teachers_stats_pdf(df_tch_stats)
                        st.download_button(
                            label="🖨️ طباعة تقرير إحصائيات الأساتذة الشامل مع الترويسة (PDF)",
                            data=pdf_tch_stats_bytes,
                            file_name="تقرير_إحصائيات_أساتذة_القسم.pdf",
                            mime="application/pdf",
                            key="btn_dl_tch_stats_pdf_v98"
                        )

                with d_tab4:
                    selected_specs_report = st.multiselect("حدد التخصصات المطلوب طباعتها:", options=SPECIALTIES, default=SPECIALTIES, key="ms_dept_v95")
                    df_final = load_data_from_sheet(SHEET_FINAL_REGISTRATIONS)
                    if st.button("📥 تصدير التقرير العام (PDF)", key="btn_print_dept_pdf_v95"):
                        pdf_b = generate_general_report_pdf(df_final, selected_specs_report)
                        st.download_button("🖨️ تحميل الملف", data=pdf_b, file_name="التقرير_العام.pdf", mime="application/pdf", key="dl_dept_pdf_v95")

# ==========================================
# 5- لسان البرمجة والتطوير وإدارة النظام
# ==========================================
with main_tab_dev:
    st.subheader("💻 البرمجة والتطوير")
    
    st.markdown("""
    <div class="dev-box" style="background-color: #ffffff; padding: 25px; border-radius: 16px; border: 2px solid #1e3a8a; text-align: center;">
        <h3 style="color:#1e3a8a; margin-top:0; font-size: 1.4rem;">حول المنصة السحابية:</h3>
        <p style="font-size: 1.15rem; line-height: 2.2; margin: 0; color: #1e293b;">
            هذه المنصة مصممة لأساتذة قسم اللغة والأدب العربي<br>
            لإدارة كافة العمليات البيداغوجية ومذكرات التخرج بدءاً باختيار العناوين وإيداع الاستمارات<br>
            وانتهاءً بمناقشة المذكرة وإصدار محضر المناقشة.<br><br>
            <b>تطوير:</b> أ.د/ عبد الكريم خليل – قسم اللغة والأدب العربي<br>
            كلية الآداب واللغات – جامعة الوادي<br>
            <b>لغات البرمجة المستعملة:</b> Python – Java – PHP<br>
            <b>السنة الجامعية:</b> 2026/2027
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("### 🔐 حيز إدارة النظام")
    
    sys_pass_input = st.text_input("أدخل كلمة المرور لدخول إدارة النظام:", type="password", key="inp_sys_pass_v95")
    
    if sys_pass_input == SYS_ADMIN_PASS:
        st.success("✅ تم الدخول إلى إدارة النظام بنجاح!")
        st.markdown("""<div class="card-box">""", unsafe_allow_html=True)
        st.markdown("### 🔑 سجل كلمات المرور الرسمية المعتمدة في المنصة (خاصة بمدير النظام):")
        
        st.markdown(f"""
        * **🔑 كلمة مرور تفعيل فترة التسجيل للأستاذ:** `{REGISTRATION_UNLOCK_PASS}`
        * **🔑 كلمة مرور تفعيل لسان محضر المناقشة (PV):** `{PV_UNLOCK_PASS}`
        * **🔑 كلمة مرور تفعيل إفادة الإشراف:** `{ATTESTATION_PASS}`
        * **🔑 كلمة مرور المسؤول العام (Master Super Pass):** `{MASTER_SUPER_PASS}`
        * **🔑 كلمة مرور مسؤولَي الشعبتين (الإدارة العامة):** `1234`
        * **🔑 كلمة مرور إدارة النظام الحالية:** `{SYS_ADMIN_PASS}`
        """)
        
        st.markdown("---")
        st.markdown("#### 🔒 كلمات مرور مسؤولي التخصصات:")
        df_admins = load_data_from_sheet(SHEET_ADMINS)
        if not df_admins.empty:
            st.dataframe(df_admins, use_container_width=True)
        else:
            st.info("لم يتم العثور على كلمات مرور مخصصة للمسؤولين في الشيت، يُستخدم الماستر pass (0000).")

        st.markdown("---")
        st.markdown("#### 📩 الطلبات المقدمة للرقم السري للدخول:")
        df_pass_reqs = load_data_from_sheet(SHEET_PASS_REQUESTS)
        if not df_pass_reqs.empty:
            st.dataframe(df_pass_reqs, use_container_width=True)
        else:
            st.info("لا توجد طلبات جديدة لكلمات المرور حالياً.")

        st.markdown("---")
        st.markdown("#### 📊 سجل مستعملي نافذة مساعد رصد النقاط:")
        df_rasd_logs = load_data_from_sheet(SHEET_RASD_LOG)
        if not df_rasd_logs.empty:
            st.dataframe(df_rasd_logs, use_container_width=True)
        else:
            st.info("لم يتم تسجيل أي دخول لنافذة رصد النقاط بعد.")
            
        st.markdown("""</div>""", unsafe_allow_html=True)
    elif sys_pass_input != "":
        st.error("🔴 ليس لديك صلاحية الدخول لإدارة النظام - كلمة المرور غير صحيحة.")
