"""
Aplikasi Booking Meeting Room
Versi: 4 – Calendar View
Penulis: kunz
Deskripsi:
Aplikasi Streamlit untuk melakukan booking ruang meeting dengan tampilan daftar
booking berbasis kalender (menggunakan streamlit-calendar) serta form input,
admin panel, dan validasi lengkap.
"""

import base64
import hmac
import logging
import streamlit as st
import pandas as pd
from datetime import datetime, date, time, timedelta
import calendar as calendar_module
import re
from supabase import create_client, Client
import bcrypt
from typing import Callable, Tuple
import os
import uuid
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

if __name__ == "__main__":
    # Harus di-import saat halaman dibuka. Kalau ter-import lebih dulu saat API
    # dimuat, komponennya tidak terdaftar di Streamlit dan kalender kosong (404).
    from streamlit_calendar import calendar

# ─────────────────────────────────────────────────────────────
# GLOBAL BOOKING CONFIG
# ─────────────────────────────────────────────────────────────
#BOOKING_START_DATE = date(2026, 1, 1)


def add_months(source_date: date, months: int) -> date:
    month_index = source_date.month - 1 + months
    year = source_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(source_date.day, calendar_module.monthrange(year, month)[1])
    return date(year, month, day)


BOOKING_START_DATE = date.today()
BOOKING_END_DATE = add_months(BOOKING_START_DATE, 6)
MEETING_ROOMS = (
    "Breakout Traction",
    "Breakout Dastech",
    "Dedication 1",
    "Dedication 2",
    "Dedication 3",
    "Dedication 5",
    "Dedication 6",
    "Coordination",
    "Cozy 19.2",
    "Cozy 19.3",
    "Cozy 19.4",
    "Sangkar Burung",
)

# ──────────────────────────────────────────────────────────────────────────────
# 1. KONFIGURASI HALAMAN & CSS
# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":  # hanya saat halaman dibuka, bukan saat API dimuat
    st.set_page_config(
        page_title="Online Booking Meeting Room Warga PnT TSO 19th Floor",
        page_icon="🏢",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

def load_css() -> None:
    """Memuat custom CSS bergaya minimalis Apple-like dengan font Poppins & Inter."""
    st.markdown(
        """
        <style>
        /* Import Google Fonts */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Poppins:wght@500;600;700&display=swap');

        /* Reset & base */
        .stApp {
            background-color: #ffffff;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #333;
        }

        /* Header utama */
        .main-header {
            background: linear-gradient(135deg, #f8f8f8 0%, #e8e8e8 50%, #d8d8d8 100%);
            border: 1px solid #e0e0e0;
            border-radius: 14px;
            margin-bottom: 1.5rem;
            text-align: center;
            color: #222;
            box-shadow: 0 1px 3px rgba(0,0,0,.05);
            padding: 1rem 0.5rem;
        }

        .main-header h1 {
            font-family: 'Poppins', sans-serif;
            font-size: 1.8rem !important;
            font-weight: 600;
            margin: 0;
            letter-spacing: 0.3px;
            background: linear-gradient(90deg, #4DA3FF, #4ECDC4);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        /* Calendar overrides */
        .fc-event {
            border-radius: 5px;
            padding: 2px 5px;
            font-size: 12px;
            font-family: 'Inter', sans-serif;
        }

        .fc-event-title {
            font-weight: 600;
        }

        .fc-daygrid-event {
            margin: 1px 0;
        }

        .fc-toolbar-title {
            font-family: 'Poppins', sans-serif;
            font-size: 1.4rem;
            font-weight: 600;
            color: #333;
        }

        .fc-button {
            background: #4ECDC4;
            border-color: #4ECDC4;
            font-family: 'Inter', sans-serif;
            font-weight: 500;
        }

        .fc-button:hover {
            background: #45B7AA;
            border-color: #45B7AA;
        }

        .fc-today {
            background: #FFF3CD !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    load_css()

# ──────────────────────────────────────────────────────────────────────────────
# 2. INISIALISASI SUPABASE
# ──────────────────────────────────────────────────────────────────────────────
#@st.cache_resource(show_spinner=False)
def init_supabase() -> Client | None:
    """Membuat koneksi Supabase dan melakukan pengecekan."""
    try:
        if "supabase" not in st.secrets:
            st.error("⚠️ Konfigurasi Supabase tidak ditemukan dalam secrets")
            return None
        url: str = st.secrets["supabase"]["url"]
        key: str = st.secrets["supabase"]["key"]

        if not url.startswith("https://"):
            st.error("⚠️ URL Supabase tidak valid")
            return None
        if len(key) < 100:
            st.error("⚠️ API Key Supabase tidak valid")
            return None

        supabase: Client = create_client(url, key)
        supabase.table("bookings19").select("id").limit(1).execute()  # quick test
        return supabase
    except Exception as err:
        st.error(f"⚠️ Gagal terhubung ke Supabase: {err}")
        return None

# ──────────────────────────────────────────────────────────────────────────────
# 3. VALIDASI INPUT
# ──────────────────────────────────────────────────────────────────────────────
def validate_name(name: str) -> Tuple[bool, str]:
    if not name or len(name.strip()) < 2:
        return False, "Nama harus diisi minimal 2 karakter"
    if not re.match(r"^[A-Za-zÀ-ÖØ-öø-ÿ\s]+$", name.strip()):
        return False, "Nama hanya boleh berisi huruf dan spasi"
    return True, ""

def validate_time_range(start_time: time, end_time: time) -> Tuple[bool, str]:
    if start_time >= end_time:
        return False, "Waktu selesai harus lebih besar dari waktu mulai"
    return True, ""

def validate_booking_conflict(
    supabase: Client,
    booking_date: date,
    start_time: time,
    end_time: time,
    room: str,
    booking_id: int | None = None,
) -> Tuple[bool, str]:
    """Cek bentrok jadwal di database."""
    try:
        query = (
            supabase.table("bookings19")
            .select("*")
            .eq("tanggal_booking", str(booking_date))
            .eq("ruang_meeting", room)
        )
        if booking_id:
            query = query.neq("id", booking_id)

        result = query.execute()
        if not result.data:  # Tambah cek ini
            return True, ""
        for booking in result.data:
            existing_start = datetime.strptime(booking["waktu_mulai"], "%H:%M:%S").time()
            existing_end = datetime.strptime(booking["waktu_selesai"], "%H:%M:%S").time()
            if start_time < existing_end and end_time > existing_start:
                return (
                    False,
                    f"Konflik dengan {booking['nama']} ({existing_start}-{existing_end})",
                )
        return True, ""
    except Exception:
        return False, "Error saat memeriksa konflik jadwal"

# ──────────────────────────────────────────────────────────────────────────────
# 4. AUTHENTIKASI ADMIN
# ──────────────────────────────────────────────────────────────────────────────
def admin_authenticated() -> bool:
    if "admin_authenticated" not in st.session_state:
        st.session_state.admin_authenticated = False
    return st.session_state.admin_authenticated

def admin_login_page() -> None:
    st.subheader("🔐 Admin Login")

    col1, col2, _ = st.columns([1, 1, 8])
    with col1:
        if st.button("🔙 Daftar Booking", use_container_width=True):
            st.session_state.page = "list"
            st.rerun()
    with col2:
        if st.button("➕ Form Booking", use_container_width=True):
            st.session_state.page = "form"
            st.rerun()

    with st.form("admin_login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Login")

        if submit:
            cfg_admin = st.secrets.get("admin", {})
            correct_username = cfg_admin.get("username", "admin")
            correct_pw_hash = cfg_admin.get("password_hash", "")
            if (
                username == correct_username
                and bcrypt.checkpw(password.encode(), correct_pw_hash.encode())
            ):
                st.session_state.admin_authenticated = True
                st.success("Login berhasil!")
                st.rerun()
            else:
                st.error("Username atau password salah")

# ──────────────────────────────────────────────────────────────────────────────
# 5. HALAMAN FORM BOOKING
# ──────────────────────────────────────────────────────────────────────────────
def booking_form_page() -> None:
    st.markdown(
        '<div class="main-header"><h1>Online Booking Meeting Room Warga PnT TSO 19th Floor</h1></div>',
        unsafe_allow_html=True,
    )

    # Navigasi ke daftar
    col1, col2, col3 = st.columns([1, 1, 1])
    with col2:
        if st.button("📋 Lihat Daftar Booking", use_container_width=True):
            st.session_state.page = "list"
            st.rerun()
        if st.button("🗓️ Buat Jadwal Weekly", use_container_width=True):
            st.session_state.page = "weekly"
            st.rerun()

    supabase = init_supabase()
    if not supabase:
        st.stop()
           
    # Form input
    with st.form("booking_form", clear_on_submit=False):
        nama = st.text_input("Nama Pemesan")
        subdir = st.text_input("Sub Direktorat")
        floor = st.selectbox("Lantai", ["19"])
        ruang_meeting = st.selectbox("Ruang Meeting", MEETING_ROOMS)
        #booking_date = st.date_input("Tanggal Booking", value=date.today())
        booking_date = st.date_input(
            "Tanggal Booking",
            value=date.today(),
            min_value=date.today(),
            max_value=BOOKING_END_DATE,
        )
        col1, col2 = st.columns(2)
        with col1:
            waktu_mulai = st.time_input("Waktu Mulai", value=time(9, 0))
        with col2:
            waktu_selesai = st.time_input("Waktu Selesai", value=time(10, 0))
        keterangan = st.text_area("Keterangan", height=80)

        # Center the submit button using columns
        col1, col2, col3 = st.columns([3, 2, 1])
        with col3:
            submit = st.form_submit_button("💾 Simpan Booking")

    if submit:
        errors = []

        # ⛔ Batasi booking hanya untuk tahun 2026
        if not BOOKING_START_DATE <= booking_date <= BOOKING_END_DATE:
            st.error("Tanggal booking hanya dapat dipilih sampai 6 bulan dari hari ini")
            st.stop()

        valid, msg = validate_name(nama)
        if not valid:
            st.error(msg)
            st.stop()

        valid, msg = validate_time_range(waktu_mulai, waktu_selesai)
        if not valid:
            st.error(msg)
            st.stop()

        valid, msg = validate_booking_conflict(
            supabase, booking_date, waktu_mulai, waktu_selesai, ruang_meeting
        )

        if not valid:
            st.error(msg)
            st.stop()

        if not floor or not floor.strip():
            errors.append("Lantai Meeting harus diisi")

        if not ruang_meeting:
            errors.append("Ruang meeting harus dipilih")

        if not subdir or not subdir.strip():
            errors.append("Subdir harus diisi")
            
        if not keterangan or not keterangan.strip():
            errors.append("Keterangan Meeting harus diisi")
        elif len(keterangan.strip()) < 10:
            errors.append("Keterangan Meeting minimal 10 karakter")

        if errors:
            for err in errors:
                st.error(err)
            st.stop()

        try:
            supabase.table("bookings19").insert(
                {
                    "nama": nama,
                    "subdir": subdir,
                    "floor": floor,
                    "ruang_meeting": ruang_meeting,
                    "tanggal_booking": str(booking_date),
                    "waktu_mulai": waktu_mulai.strftime("%H:%M:%S"),
                    "waktu_selesai": waktu_selesai.strftime("%H:%M:%S"),
                    "keterangan": keterangan,
                }
            ).execute()
            st.success("Booking berhasil disimpan!")
            st.session_state.page = "list"
            st.rerun()
        except Exception as err:
            st.error(f"Gagal menyimpan booking: {err}")

# ──────────────────────────────────────────────────────────────────────────────
# 5b. HALAMAN JADWAL MEETING WEEKLY (RECURRING)
# ──────────────────────────────────────────────────────────────────────────────
def booking_weekly_page() -> None:
    st.markdown(
        '<div class="main-header"><h1>🗓️ Jadwal Meeting Weekly</h1></div>',
        unsafe_allow_html=True,
    )

    # navigation back
    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("⬅️ Kembali", use_container_width=True):
            st.session_state.page = "form"
            st.rerun()

    supabase = init_supabase()
    if not supabase:
        st.stop()

    tanggal_mulai = st.date_input(
        "Tanggal Mulai",
        value=date.today(),
        min_value=BOOKING_START_DATE,
        max_value=BOOKING_END_DATE,
    )
    tanggal_selesai = st.date_input(
        "Tanggal Selesai",
        value=date.today(),
        min_value=BOOKING_START_DATE,
        max_value=BOOKING_END_DATE,
    )

    occurrences = []
    if tanggal_selesai >= tanggal_mulai:
        current_date = tanggal_mulai
        while current_date <= tanggal_selesai:
            occurrences.append(current_date)
            current_date += timedelta(days=7)
        day_names = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
        occurrence_preview = pd.DataFrame(
            {
                "Hari": [day_names[occurrence.weekday()] for occurrence in occurrences],
                "Tanggal": [occurrence.strftime("%d-%m-%Y") for occurrence in occurrences],
            }
        )
        st.caption(f"Jadwal berulang setiap hari {day_names[tanggal_mulai.weekday()]}")
        st.dataframe(occurrence_preview, hide_index=True, use_container_width=True)
    else:
        st.warning("Tanggal Selesai harus setelah atau sama dengan Tanggal Mulai.")

    with st.form("weekly_booking_form", clear_on_submit=False):
        nama = st.text_input("Nama Pemesan")
        subdir = st.text_input("Sub Direktorat")
        floor = st.selectbox("Lantai", ["19"])
        ruang_meeting = st.selectbox("Ruang Meeting", MEETING_ROOMS)
        col_a, col_b = st.columns(2)
        with col_a:
            waktu_mulai = st.time_input("Waktu Mulai", value=time(9, 0))
        with col_b:
            waktu_selesai = st.time_input("Waktu Selesai", value=time(10, 0))
        keterangan = st.text_area("Keterangan")

        submitted = st.form_submit_button("Simpan Jadwal Weekly")
        if submitted:
            # Validasi dasar
            errors = []
            valid, msg = validate_name(nama)
            if not valid:
                errors.append(msg)
            if not subdir or not subdir.strip():
                errors.append("Subdir harus diisi")
            valid, msg = validate_time_range(waktu_mulai, waktu_selesai)
            if not valid:
                errors.append(msg)
            if not keterangan or not keterangan.strip():
                errors.append("Keterangan Meeting harus diisi")
            elif len(keterangan.strip()) < 10:
                errors.append("Keterangan Meeting minimal 10 karakter")
            if tanggal_selesai < tanggal_mulai:
                errors.append("Tanggal Selesai harus setelah atau sama dengan Tanggal Mulai")
            if (
                tanggal_mulai < BOOKING_START_DATE
                or tanggal_selesai > BOOKING_END_DATE
            ):
                errors.append("Tanggal booking hanya dapat dipilih sampai 6 bulan dari hari ini")

            if errors:
                for err in errors:
                    st.error(err)
                st.stop()

            # cek konflik untuk masing-masing tanggal
            conflicts = []
            for d in occurrences:
                valid_ok, msg = validate_booking_conflict(supabase, d, waktu_mulai, waktu_selesai, ruang_meeting)
                if not valid_ok:
                    conflicts.append(f"{d} -> {msg}")

            if conflicts:
                st.error("Ditemukan konflik jadwal pada beberapa tanggal:")
                for c in conflicts:
                    st.error(c)
                st.stop()

            # insert semua occurrences — pastikan ruang_meeting sesuai (strip)
            try:
                for d in occurrences:
                    rm = ruang_meeting.strip() if isinstance(ruang_meeting, str) else ruang_meeting
                    supabase.table("bookings19").insert(
                        {
                            "nama": nama,
                            "subdir": subdir,
                            "floor": floor,
                            "ruang_meeting": rm,
                            "tanggal_booking": str(d),
                            "waktu_mulai": waktu_mulai.strftime("%H:%M:%S"),
                            "waktu_selesai": waktu_selesai.strftime("%H:%M:%S"),
                            "keterangan": keterangan,
                        }
                    ).execute()
                st.success(f"Berhasil membuat {len(occurrences)} jadwal weekly.")
                st.session_state.page = "list"
                st.rerun()
            except Exception as err:
                # tampilkan pesan DB error dan hint
                st.error(f"Gagal menyimpan jadwal weekly: {err}")
                st.error("Kemungkinan nilai 'Ruang Meeting' tidak sesuai constraint di database. "
                         "Solusi: gunakan daftar ruang yang muncul di dropdown Ruang Meeting (nilai tersebut berasal dari DB). "
                         "Jika ingin menambahkan nama ruang baru, tambahkan ke konfigurasi DB (atau ke tabel master rooms) agar constraint terpenuhi.")


# ✅ BARU - Fungsi fetch_all_bookings()
def fetch_all_bookings(supabase: Client) -> pd.DataFrame:
    """Mengambil semua data booking dari Supabase dengan error handling."""
    try:
        result = supabase.table("bookings19").select("*").execute()
        if result.data:
            df = pd.DataFrame(result.data)
            if 'tanggal_booking' in df.columns:
                df['tanggal_booking'] = pd.to_datetime(df['tanggal_booking'])
            return df.sort_values('tanggal_booking', ascending=False)
        else:
            st.info("📋 Belum ada data booking")
            return pd.DataFrame()
    except Exception as e:
        st.error(f"❌ Error mengambil data: {str(e)}")
        return pd.DataFrame()


def booking_list_page() -> None:
    st.markdown(
        '<div class="main-header"><h1>Online Booking Meeting Room Warga PnT TSO 19th Floor</h1></div>',
        unsafe_allow_html=True,
    )

    # Tombol navigasi
    col1, col2, col3 = st.columns([1, 1, 1])
    with col2:
        if st.button("➕ Tambah Booking", use_container_width=True):
            st.session_state.page = "form"
            st.rerun()

    st.markdown("---")

    supabase = init_supabase()
    if not supabase:
        st.stop()

    try:
        result = (
            supabase.table("bookings19")
            .select("*")
            .order("tanggal_booking", desc=False)
            .execute()
        )

        if not result.data:
            st.info("Belum ada data booking")
            return

        df = pd.DataFrame(result.data)

        # ── Konversi ke event kalender ──────────────────────────────────────
        events = []
        for _, row in df.iterrows():
            start_dt = f"{row['tanggal_booking']}T{row['waktu_mulai']}"
            end_dt = f"{row['tanggal_booking']}T{row['waktu_selesai']}"
            ruang = row["ruang_meeting"].strip()  # antisipasi spasi tak sengaja
            if ruang in ["Breakout Traction", "Breakout Dastech", "Coordination", "Sangkar Burung"]:
                color = "#FF6B6B"  # merah
            elif ruang in ["Cozy 19.2", "Cozy 19.3", "Cozy 19.4"]:
                color = "#4ECDC4"  # hijau toska
            elif ruang in ["Dedication 1", "Dedication 2", "Dedication 3", "Dedication 5", "Dedication 6"]:
                color = "#4DA3FF"  # biru
            else:
                color = "#CCCCCC"  # fallback (abu netral, jika nama ruang tak terdaftar)

            events.append(
                {
                    "id": row["id"],
                    "title": f"{row['nama']} - {row['ruang_meeting']}",
                    "start": start_dt,
                    "end": end_dt,
                    "color": color,
                    "extendedProps": {
                        "nama": row["nama"],
                        "subdir": row["subdir"],
                        "floor": row["floor"],
                        "ruang_meeting": row["ruang_meeting"],
                        "keterangan": row["keterangan"],
                    },
                }
            )

        # ── PERBAIKAN FILTER DENGAN SESSION STATE ──────────────────────────
        # Inisialisasi session state untuk filter
        if "room_filter" not in st.session_state:
            st.session_state.room_filter = "Semua Ruang"

        # Filter ruang meeting dengan session state
        ruang_opsi = ("Semua Ruang", *MEETING_ROOMS)
        room_filter = st.selectbox(
            "Filter Ruang Meeting", 
            ruang_opsi,
            index=ruang_opsi.index(st.session_state.room_filter),
            key="room_filter_select"
        )
        
        # Update session state jika filter berubah
        if room_filter != st.session_state.room_filter:
            st.session_state.room_filter = room_filter
            # Regenerate calendar key untuk refresh
            st.session_state.calendar_key = str(uuid.uuid4())

        # Apply filter ke events
        filtered_events = events
        if st.session_state.room_filter != "Semua Ruang":
            filtered_events = [
                e for e in events 
                if e.get("extendedProps", {}).get("ruang_meeting") == st.session_state.room_filter
            ]

        # Opsi & rendering kalender
        cal_options = {
            "editable": False,
            "selectable": True,
            "headerToolbar": {
                "left": "prev,next today",
                "center": "title",
                "right": "dayGridMonth,timeGridWeek,timeGridDay",
            },
            "initialView": "dayGridMonth",
            "height": "auto",
            "slotMinTime": "08:00:00",
            "slotMaxTime": "18:00:00",
            "weekends": True,
            "locale": "id",
            "eventDisplay": "block",
            "dayMaxEvents": 3,
            "moreLinkText": "lainnya",
        }

        if "calendar_key" not in st.session_state:
            st.session_state.calendar_key = str(uuid.uuid4())

        # Gunakan filtered_events instead of events
        cal_state = calendar(
            events=filtered_events,
            options=cal_options,
            key=st.session_state.calendar_key,
        )

        # ── Tampilkan detail saat event diklik ──────────────────────────────
        if cal_state.get("eventClick"):
            ev = cal_state["eventClick"]["event"]
            st.subheader("📋 Detail Booking")
            c1, c2 = st.columns(2)
            with c1:
                st.write(f"**Nama:** {ev['extendedProps']['nama']}")
                st.write(f"**Sub Direktorat:** {ev['extendedProps']['subdir']}")
                st.write(f"**Lantai:** {ev['extendedProps']['floor']}")
            with c2:
                st.write(f"**Ruang Meeting:** {ev['extendedProps']['ruang_meeting']}")
                st.write(f"**Tanggal:** {ev['start'][:10]}")
                st.write(
                    f"**Waktu:** {ev['start'][11:16]} - {ev['end'][11:16]}"
                )
            if ev["extendedProps"]["keterangan"]:
                st.write(f"**Keterangan:** {ev['extendedProps']['keterangan']}")

        # ── Legend warna ────────────────────────────────────────────────────
        st.markdown("---")
        st.subheader("📌 Keterangan Warna")
        colA, colB = st.columns(2)
        with colA:
            st.markdown("🔴 **Breakout Traction, Breakout Dastech, Coordination, Sangkar Burung**")
            st.markdown("🟢 **Cozy 19.2, Cozy 19.3, Cozy 19.4**")
            st.markdown("🔵 **Dedication 1,2,3,5,6**")
            
        #with colB:
        #    st.markdown(" Cozy 19.2")

    except Exception as err:
        st.error(f"Error memuat data: {err}")

# ──────────────────────────────────────────────────────────────────────────────
# 7. ADMIN PANEL (contoh sederhana)
# ──────────────────────────────────────────────────────────────────────────────
def admin_page() -> None:
    if not admin_authenticated():
        admin_login_page()
        return

    st.markdown(
        '<div class="main-header"><h1>⚙️ Admin Panel – Booking Meeting Room</h1></div>',
        unsafe_allow_html=True,
    )

    col1, col2, _ = st.columns([1, 1, 8])
    with col1:
        if st.button("📋 Daftar Booking", use_container_width=True):
            st.session_state.page = "list"
            st.rerun()
    with col2:
        if st.button("➕ Form Booking", use_container_width=True):
            st.session_state.page = "form"
            st.rerun()

    st.markdown("---")

    supabase = init_supabase()
    if not supabase:
        st.stop()

    try:
        df = pd.DataFrame(
            supabase.table("bookings19").select("*").execute().data
        )
        if df.empty:
            st.info("Belum ada data booking")
            return

        # Tampilkan tabel edit/delete sederhana
        st.dataframe(
            df[
                [
                    "id",
                    "nama",
                    "ruang_meeting",
                    "tanggal_booking",
                    "waktu_mulai",
                    "waktu_selesai",
                ]
            ],
            hide_index=True,
        )

        # Hapus booking
        del_id = st.number_input(
            "Masukkan ID untuk dihapus",
            step=1,
            min_value=1,
            format="%d",
        )
        if st.button("🗑️ Hapus Booking"):
            supabase.table("bookings19").delete().eq("id", del_id).execute()
            st.success("Booking dihapus")
            st.rerun()
    except Exception as err:
        st.error(f"Gagal memuat data: {err}")

# ──────────────────────────────────────────────────────────────────────────────
# 8. REST API
# ──────────────────────────────────────────────────────────────────────────────
# Berjalan di server dan port yang sama dengan UI (lihat st.App di akhir file).
#
#   GET    /api/rooms            daftar ruang meeting
#   GET    /api/bookings         daftar booking (filter & paging lewat query string)
#   GET    /api/bookings/{id}    detail satu booking
#   POST   /api/bookings         buat booking            (= form booking)
#   POST   /api/bookings/weekly  buat jadwal weekly      (= halaman weekly)
#   DELETE /api/bookings/{id}    hapus booking           (= admin panel)
#
# Semua endpoint butuh header "X-API-Key" yang sama dengan [api] key di
# .streamlit/secrets.toml. DELETE juga butuh username & password admin (Basic Auth).
#
# Kode di bagian ini berjalan di luar sesi Streamlit, jadi jangan memakai
# st.error / st.stop / st.session_state di sini.
API_COLUMNS = (
    "id,nama,subdir,floor,ruang_meeting,tanggal_booking,"
    "waktu_mulai,waktu_selesai,keterangan"
)
API_FLOORS = ("19",)
API_DEFAULT_LIMIT = 100
API_MAX_LIMIT = 500  # di bawah batas 1000 baris per request bawaan Supabase
API_MAX_PAGE = 1_000_000

logger = logging.getLogger(__name__)

class ApiError(Exception):
    """Error yang dikirim ke pemanggil API sebagai JSON."""

    def __init__(self, status: int, errors: str | list[str], headers: dict | None = None):
        super().__init__(errors)
        self.status = status
        self.errors = [errors] if isinstance(errors, str) else errors
        self.headers = headers


def api_secret(section: str) -> dict:
    try:
        return dict(st.secrets.get(section, {}))
    except Exception:  # secrets.toml tidak ada atau tidak bisa dibaca
        return {}


def api_supabase() -> Client:
    cfg = api_secret("supabase")
    if not cfg.get("url") or not cfg.get("key"):
        raise ApiError(503, "Konfigurasi Supabase tidak ditemukan dalam secrets")
    return create_client(cfg["url"], cfg["key"])


def api_check_key(request: Request) -> None:
    expected = str(api_secret("api").get("key", ""))
    if not expected:
        raise ApiError(503, "API belum aktif: isi [api] key di secrets.toml")
    given = request.headers.get("x-api-key", "")
    if not hmac.compare_digest(given.encode(), expected.encode()):
        raise ApiError(401, "X-API-Key tidak ada atau salah")


def api_check_admin(request: Request) -> None:
    """Memakai akun admin yang sama dengan halaman Admin Login."""
    cfg = api_secret("admin")
    try:
        scheme, encoded = request.headers.get("authorization", "").split(" ", 1)
        username, password = base64.b64decode(encoded).decode().split(":", 1)
        valid = (
            scheme.lower() == "basic"
            and username == cfg.get("username", "admin")
            and bcrypt.checkpw(password.encode(), cfg.get("password_hash", "").encode())
        )
    except ValueError:  # header rusak atau password_hash kosong
        valid = False
    if not valid:
        raise ApiError(
            401, "Username atau password admin salah", {"WWW-Authenticate": "Basic"}
        )


def api_parse_date(value: object, field: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ApiError(422, f"{field} harus berformat YYYY-MM-DD") from None


def api_parse_time(value: object, field: str) -> time:
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).time()
        except (TypeError, ValueError):
            continue
    raise ApiError(422, f"{field} harus berformat HH:MM atau HH:MM:SS")


def api_parse_int(value: str, field: str, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except ValueError:
        number = minimum - 1
    if not minimum <= number <= maximum:
        raise ApiError(422, f"{field} harus angka {minimum} sampai {maximum}")
    return number


def api_save_bookings(supabase: Client, body: dict, dates: list[date]) -> list[dict]:
    """Validasi dengan aturan yang sama seperti form UI, lalu simpan semua tanggal."""
    text = {}
    for field in ("nama", "subdir", "ruang_meeting", "keterangan"):
        value = body.get(field)
        text[field] = value.strip() if isinstance(value, str) else ""
    floor = str(body.get("floor", API_FLOORS[0]))
    start = api_parse_time(body.get("waktu_mulai"), "waktu_mulai")
    end = api_parse_time(body.get("waktu_selesai"), "waktu_selesai")

    errors = []
    for valid, msg in (validate_name(text["nama"]), validate_time_range(start, end)):
        if not valid:
            errors.append(msg)
    if not text["subdir"]:
        errors.append("Subdir harus diisi")
    if floor not in API_FLOORS:
        errors.append(f"floor harus salah satu dari: {', '.join(API_FLOORS)}")
    if text["ruang_meeting"] not in MEETING_ROOMS:
        errors.append("ruang_meeting tidak terdaftar, lihat GET /api/rooms")
    if len(text["keterangan"]) < 10:
        errors.append("Keterangan Meeting minimal 10 karakter")
    # Dihitung per request: BOOKING_START_DATE di modul ini tidak ikut berganti hari.
    today = date.today()
    if dates[0] < today or dates[-1] > add_months(today, 6):
        errors.append("Tanggal booking hanya dapat dipilih sampai 6 bulan dari hari ini")
    if errors:
        raise ApiError(422, errors)

    conflicts = []
    for d in dates:
        valid, msg = validate_booking_conflict(supabase, d, start, end, text["ruang_meeting"])
        if not valid and not msg.startswith("Konflik"):
            raise ApiError(502, msg)  # pengecekan gagal, bukan jadwal bentrok
        if not valid:
            conflicts.append(f"{d} -> {msg}")
    if conflicts:
        raise ApiError(409, conflicts)

    rows = [
        {
            **text,
            "floor": floor,
            "tanggal_booking": str(d),
            "waktu_mulai": start.strftime("%H:%M:%S"),
            "waktu_selesai": end.strftime("%H:%M:%S"),
        }
        for d in dates
    ]
    # Satu insert untuk semua baris: tersimpan semua atau tidak sama sekali.
    saved = supabase.table("bookings19").insert(rows).execute().data
    return [{col: row.get(col) for col in API_COLUMNS.split(",")} for row in saved]


def api_list_rooms(request: Request, body: dict) -> tuple[int, dict]:
    return 200, {"data": list(MEETING_ROOMS)}


def api_list_bookings(request: Request, body: dict) -> tuple[int, dict]:
    params = request.query_params
    allowed = {"tanggal", "dari", "sampai", "ruang_meeting", "page", "limit"}
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise ApiError(422, f"Parameter tidak dikenal: {', '.join(unknown)}")
    limit = api_parse_int(params.get("limit", str(API_DEFAULT_LIMIT)), "limit", 1, API_MAX_LIMIT)
    page = api_parse_int(params.get("page", "1"), "page", 1, API_MAX_PAGE)
    offset = (page - 1) * limit

    query = api_supabase().table("bookings19").select(API_COLUMNS)
    if "tanggal" in params:
        query = query.eq("tanggal_booking", str(api_parse_date(params["tanggal"], "tanggal")))
    if "dari" in params:
        query = query.gte("tanggal_booking", str(api_parse_date(params["dari"], "dari")))
    if "sampai" in params:
        query = query.lte("tanggal_booking", str(api_parse_date(params["sampai"], "sampai")))
    if "ruang_meeting" in params:
        if params["ruang_meeting"] not in MEETING_ROOMS:
            raise ApiError(422, "ruang_meeting tidak terdaftar, lihat GET /api/rooms")
        query = query.eq("ruang_meeting", params["ruang_meeting"])

    # Ambil satu baris ekstra untuk tahu apakah masih ada halaman berikutnya.
    rows = (
        query.order("tanggal_booking")
        .order("waktu_mulai")
        .order("id")
        .range(offset, offset + limit)
        .execute()
        .data
    )
    return 200, {
        "data": rows[:limit],
        "page": page,
        "limit": limit,
        "has_more": len(rows) > limit,
    }


def api_get_booking(request: Request, body: dict) -> tuple[int, dict]:
    booking_id = request.path_params["booking_id"]
    rows = (
        api_supabase().table("bookings19").select(API_COLUMNS).eq("id", booking_id).execute().data
    )
    if not rows:
        raise ApiError(404, "Booking tidak ditemukan")
    return 200, {"data": rows[0]}


def api_create_booking(request: Request, body: dict) -> tuple[int, dict]:
    booking_date = api_parse_date(body.get("tanggal_booking"), "tanggal_booking")
    return 201, {"data": api_save_bookings(api_supabase(), body, [booking_date])[0]}


def api_create_weekly(request: Request, body: dict) -> tuple[int, dict]:
    first = api_parse_date(body.get("tanggal_mulai"), "tanggal_mulai")
    last = api_parse_date(body.get("tanggal_selesai"), "tanggal_selesai")
    if last < first:
        raise ApiError(422, "Tanggal Selesai harus setelah atau sama dengan Tanggal Mulai")
    if last > add_months(date.today(), 6):
        raise ApiError(422, "Tanggal booking hanya dapat dipilih sampai 6 bulan dari hari ini")
    if first < date.today():
        raise ApiError(422, "tanggal_mulai tidak boleh sebelum hari ini")
    dates = [first + timedelta(days=n) for n in range(0, (last - first).days + 1, 7)]
    return 201, {"data": api_save_bookings(api_supabase(), body, dates)}


def api_delete_booking(request: Request, body: dict) -> tuple[int, dict]:
    api_check_admin(request)
    booking_id = request.path_params["booking_id"]
    deleted = api_supabase().table("bookings19").delete().eq("id", booking_id).execute().data
    if not deleted:
        raise ApiError(404, "Booking tidak ditemukan")
    return 200, {"deleted_id": booking_id}


def api_route(path: str, method: str, handler: Callable) -> Route:
    """Bungkus handler: cek API key, baca JSON, ubah semua error menjadi JSON."""

    async def endpoint(request: Request) -> JSONResponse:
        try:
            api_check_key(request)
            body = {}
            if method == "POST":
                try:
                    body = await request.json()
                except ValueError:
                    raise ApiError(400, "Body harus berupa JSON yang valid") from None
                if not isinstance(body, dict):
                    raise ApiError(400, "Body harus berupa objek JSON")
            # Client Supabase bersifat blocking, jadi jalankan di thread terpisah
            # supaya UI tidak ikut tertahan.
            status, payload = await run_in_threadpool(handler, request, body)
            return JSONResponse(payload, status_code=status)
        except ApiError as err:
            return JSONResponse({"errors": err.errors}, err.status, err.headers)
        except Exception:
            logger.exception("API %s %s gagal", method, path)
            return JSONResponse({"errors": ["Gagal memproses data di Supabase"]}, 502)

    return Route(path, endpoint, methods=[method])


API_ROUTES = [
    api_route("/api/rooms", "GET", api_list_rooms),
    api_route("/api/bookings", "GET", api_list_bookings),
    api_route("/api/bookings", "POST", api_create_booking),
    api_route("/api/bookings/weekly", "POST", api_create_weekly),
    api_route("/api/bookings/{booking_id:int}", "GET", api_get_booking),
    # api_route("/api/bookings/{booking_id:int}", "DELETE", api_delete_booking),
]

# ──────────────────────────────────────────────────────────────────────────────
# 9. ROUTING APLIKASI
# ──────────────────────────────────────────────────────────────────────────────
def main() -> None:
    if "page" not in st.session_state:
        st.session_state.page = "form"

    if st.session_state.page == "form":
        booking_form_page()
    elif st.session_state.page == "list":
        booking_list_page()
    elif st.session_state.page == "weekly":
        booking_weekly_page()
    elif st.session_state.page == "admin":
        admin_page()

# Jalankan aplikasi
# `streamlit run main_v5.py` memuat file ini dengan dua cara:
#   - sekali sebagai modul  -> membuat server (UI + API)
#   - sebagai "__main__"    -> menggambar halaman, setiap kali UI dibuka/di-refresh
if __name__ == "__main__":
    main()
else:
    app = st.App(__file__, routes=API_ROUTES)
