#
# RadiRec GUI v1.1
# Copyright (C) 2026 minolabo
#
# Based on rec_radiko_ts.sh by uru (https://github.com/uru2/rec_radiko_ts)
# Original Script Copyright (C) 2017-2026 uru (https://twitter.com/uru_2)
# License: MIT
#

import tkinter as tk
import tkinter.ttk as ttk
import tkinter.messagebox as messagebox
import tkinter.filedialog as filedialog
import subprocess
import datetime
import threading
import os
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
import base64
import time
import secrets
import json
import re
import platform
import shutil
import tempfile

# Radiko定数
CONFIG_FILE = 'config.json'
# 認証キー値の定義 (出典: https://radiko.jp/apps/js/playerCommon.js)
AUTHKEY_VALUE = 'bcd151073c03b352e1ef2fd66c32209da9ca0afa'
# 公開コンテンツAPI (番組内チャプター/タイムライン)。ログイン不要。
CONTENT_API_BASE = "https://api-next.annex-cf.radiko.jp/v1"

# 言語別UI文字列。"ja"は元の日本語文字列を保持。
# 言語追加は同じキーのdictを1つ追加するだけ。
# (ログメッセージはコード内の日本語リテラルで、翻訳しない。)
LANGUAGES = {
    "en": {
        "ui_mode_selection": "Mode Selection",
        "ui_record_url": "Record from URL",
        "ui_record_manual": "Record by Date/Time",
        "ui_recording_settings": "Recording Settings",
        "ui_station": "Station:",
        "ui_get_stations": "Get Station List",
        "ui_start_time": "Start Date/Time (YYYYMMDDHHMM):",
        "ui_current_time": "Current Time",
        "ui_duration": "Duration (min):",
        "ui_url_settings": "URL Settings",
        "ui_program_url": "Program URL:",
        "ui_paste": "Paste from Clipboard",
        "ui_time_offset": "Enable time offset",
        "ui_program_start": "  program start",
        "ui_min_after": " min after",
        "ui_min_record": " min record",
        "ui_options": "Settings & Options",
        "ui_email": "Email:",
        "ui_password": "Password:",
        "ui_pattern": "Filename pattern:",
        "ui_pattern_hint": "{DATE}{TIME}{TITLE}{STATION} available",
        "ui_language": "Language:",
        "ui_chapters": "Embed chapter metadata",
        "ui_cover": "Embed cover art",
        "ui_split": "Split recording into separate files per program",
        "ui_start_recording": "Start Recording",
        "ui_log": "Execution Log",
    },
    "ja": {
        "ui_mode_selection": "モード選択",
        "ui_record_url": "URLから録音",
        "ui_record_manual": "日時指定録音",
        "ui_recording_settings": "録音設定",
        "ui_station": "放送局:",
        "ui_get_stations": "放送局一覧取得",
        "ui_start_time": "開始日時 (YYYYMMDDHHMM):",
        "ui_current_time": "現在時刻",
        "ui_duration": "録音時間 (分):",
        "ui_url_settings": "URL設定",
        "ui_program_url": "番組URL:",
        "ui_paste": "クリップボードから貼り付け",
        "ui_time_offset": "時間指定を行う",
        "ui_program_start": "  番組開始",
        "ui_min_after": "分後から",
        "ui_min_record": "分間録音",
        "ui_options": "設定・オプション",
        "ui_email": "メールアドレス:",
        "ui_password": "パスワード:",
        "ui_pattern": "ファイル名規則:",
        "ui_pattern_hint": "{DATE}{TIME}{TITLE}{STATION} が使用可能",
        "ui_language": "言語:",
        "ui_chapters": "チャプター情報を埋め込む",
        "ui_cover": "カバー画像を埋め込む",
        "ui_split": "番組ごとに別ファイルとして分割保存",
        "ui_start_recording": "録音開始",
        "ui_log": "実行ログ",
    },
}

LANG_DISPLAY_NAMES = {"en": "English", "ja": "日本語"}


def parse_radiko_ts(s):
    """Radikoタイムスタンプ (YYYYMMDDHHMM または YYYYMMDDHHMMSS) を datetime に変換。"""
    s = str(s).strip()
    if len(s) == 12:
        s += "00"
    return datetime.datetime.strptime(s, "%Y%m%d%H%M%S")


class RadikoRecorderGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("RadiRec GUI v1.1")
        self.root.geometry("620x700")

        # 変数
        self.mode_var = tk.StringVar(value="url")
        self.station_var = tk.StringVar()
        self.start_time_var = tk.StringVar(value=datetime.datetime.now().strftime("%Y%m%d%H%M"))
        self.duration_var = tk.StringVar(value="60")
        self.url_var = tk.StringVar()
        self.mail_var = tk.StringVar()
        self.pass_var = tk.StringVar()
        self.filename_template_var = tk.StringVar(value="{DATE}_{TIME}_{TITLE}")
        
        self.url_timeshift_var = tk.BooleanVar(value=False)
        self.url_delay_var = tk.StringVar(value="0")
        self.url_duration_var = tk.StringVar(value="60")
        self.split_var = tk.BooleanVar(value=False)
        self.chapters_var = tk.BooleanVar(value=True)
        self.cover_var = tk.BooleanVar(value=True)
        self.lang_var = tk.StringVar(value="en")
        self.lang_display_var = tk.StringVar(value=LANG_DISPLAY_NAMES["en"])
        self._i18n_widgets = []  # (ウィジェット, キー) のペア。言語変更時に再翻訳

        self.stations_data = [] # (id, name, area_id) のリスト
        self.authtoken = None
        self.area_id = None
        self.radiko_session = None

        self.load_config()
        self.create_widgets()

        # 終了時に設定を保存
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def t(self, key, **kw):
        """現在の言語で文字列キーを翻訳; kw で書式化。"""
        table = LANGUAGES.get(self.lang_var.get(), LANGUAGES["en"])
        s = table.get(key) or LANGUAGES["en"].get(key) or key
        return s.format(**kw) if kw else s

    def tr(self, widget, key):
        """生成時ヘルパー: ウィジェットのテキストを言語切替用に登録。"""
        if widget is not None:
            self._i18n_widgets.append((widget, key))
        return self.t(key)

    def on_lang_change(self):
        display = self.lang_display_var.get()
        code = next((c for c, name in LANG_DISPLAY_NAMES.items() if name == display), "en")
        self.lang_var.set(code)
        for widget, key in self._i18n_widgets:
            try:
                widget.configure(text=self.t(key))
            except tk.TclError:
                pass

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    self.mail_var.set(config.get('mail', ''))
                    self.pass_var.set(config.get('password', ''))
                    self.filename_template_var.set(config.get('template', "{DATE}_{TIME}_{TITLE}"))
                    self.url_timeshift_var.set(config.get('url_timeshift', False))
                    self.url_delay_var.set(config.get('url_delay', "0"))
                    self.url_duration_var.set(config.get('url_duration', "60"))
                    self.split_var.set(config.get('split_by_chapters', False))
                    self.chapters_var.set(config.get('embed_chapters', True))
                    self.cover_var.set(config.get('embed_cover', True))
                    lang = config.get('language', 'en')
                    self.lang_var.set(lang if lang in LANGUAGES else 'en')
                    self.lang_display_var.set(LANG_DISPLAY_NAMES.get(self.lang_var.get(), "English"))
            except Exception as e:
                print(f"Config load error: {e}")

    def save_config(self):
        config = {
            'mail': self.mail_var.get(),
            'password': self.pass_var.get(),
            'template': self.filename_template_var.get(),
            'url_timeshift': self.url_timeshift_var.get(),
            'url_delay': self.url_delay_var.get(),
            'url_duration': self.url_duration_var.get(),
            'split_by_chapters': self.split_var.get(),
            'embed_chapters': self.chapters_var.get(),
            'embed_cover': self.cover_var.get(),
            'language': self.lang_var.get()
        }
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Config save error: {e}")

    def on_close(self):
        self.save_config()
        self.root.destroy()

    def create_widgets(self):
        # モード選択
        w = ttk.LabelFrame(self.root, padding=10)
        w.configure(text=self.tr(w, "ui_mode_selection"))
        frame_mode = w
        frame_mode.pack(fill="x", padx=10, pady=5)
        w = ttk.Radiobutton(frame_mode, variable=self.mode_var, value="url", command=self.toggle_mode)
        w.configure(text=self.tr(w, "ui_record_url")); w.pack(side="left", padx=5)
        w = ttk.Radiobutton(frame_mode, variable=self.mode_var, value="manual", command=self.toggle_mode)
        w.configure(text=self.tr(w, "ui_record_manual")); w.pack(side="left", padx=5)

        # 日時指定録音フレーム
        w = ttk.LabelFrame(self.root, padding=10)
        w.configure(text=self.tr(w, "ui_recording_settings"))
        self.frame_manual = w
        self.frame_manual.pack(fill="x", padx=10, pady=5)

        w = ttk.Label(self.frame_manual); w.configure(text=self.tr(w, "ui_station"))
        w.grid(row=0, column=0, sticky="e", padx=5, pady=2)
        self.combo_station = ttk.Combobox(self.frame_manual, textvariable=self.station_var, width=30, state="readonly")
        self.combo_station.grid(row=0, column=1, padx=5, pady=2)
        w = ttk.Button(self.frame_manual, command=self.get_stations_thread)
        w.configure(text=self.tr(w, "ui_get_stations")); w.grid(row=0, column=2, padx=5, pady=2)

        w = ttk.Label(self.frame_manual); w.configure(text=self.tr(w, "ui_start_time"))
        w.grid(row=1, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(self.frame_manual, textvariable=self.start_time_var).grid(row=1, column=1, sticky="w", padx=5, pady=2)
        w = ttk.Button(self.frame_manual, command=self.set_now)
        w.configure(text=self.tr(w, "ui_current_time")); w.grid(row=1, column=2, padx=5, pady=2)

        w = ttk.Label(self.frame_manual); w.configure(text=self.tr(w, "ui_duration"))
        w.grid(row=2, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(self.frame_manual, textvariable=self.duration_var, width=10).grid(row=2, column=1, sticky="w", padx=5, pady=2)

        # URL録音フレーム
        w = ttk.LabelFrame(self.root, padding=10)
        w.configure(text=self.tr(w, "ui_url_settings"))
        self.frame_url = w

        w = ttk.Label(self.frame_url); w.configure(text=self.tr(w, "ui_program_url"))
        w.grid(row=0, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(self.frame_url, textvariable=self.url_var, width=50).grid(row=0, column=1, padx=5, pady=2)
        w = ttk.Button(self.frame_url, command=self.paste_url)
        w.configure(text=self.tr(w, "ui_paste")); w.grid(row=0, column=2, padx=5, pady=2)

        # URLの時間指定オプション
        self.frame_url_ts = ttk.Frame(self.frame_url)
        self.frame_url_ts.grid(row=1, column=1, sticky="w", pady=2)
        w = ttk.Checkbutton(self.frame_url_ts, variable=self.url_timeshift_var, command=self.toggle_url_timeshift)
        w.configure(text=self.tr(w, "ui_time_offset")); w.pack(side="left")
        w = ttk.Label(self.frame_url_ts); w.configure(text=self.tr(w, "ui_program_start")); w.pack(side="left")
        self.entry_url_delay = ttk.Entry(self.frame_url_ts, textvariable=self.url_delay_var, width=5)
        self.entry_url_delay.pack(side="left", padx=2)
        w = ttk.Label(self.frame_url_ts); w.configure(text=self.tr(w, "ui_min_after")); w.pack(side="left")
        self.entry_url_duration = ttk.Entry(self.frame_url_ts, textvariable=self.url_duration_var, width=5)
        self.entry_url_duration.pack(side="left", padx=2)
        w = ttk.Label(self.frame_url_ts); w.configure(text=self.tr(w, "ui_min_record")); w.pack(side="left")

        self.toggle_url_timeshift()

        # 設定・ファイル名オプション
        w = ttk.LabelFrame(self.root, padding=10)
        w.configure(text=self.tr(w, "ui_options"))
        frame_opts = w
        frame_opts.pack(fill="x", padx=10, pady=5)

        w = ttk.Label(frame_opts); w.configure(text=self.tr(w, "ui_language"))
        w.grid(row=0, column=0, sticky="e", padx=5, pady=2)
        self.combo_lang = ttk.Combobox(frame_opts, textvariable=self.lang_display_var, width=10,
                                       state="readonly", values=list(LANG_DISPLAY_NAMES.values()))
        self.combo_lang.grid(row=0, column=1, sticky="w", padx=5, pady=2)
        self.combo_lang.bind("<<ComboboxSelected>>", lambda e: self.on_lang_change())

        w = ttk.Label(frame_opts); w.configure(text=self.tr(w, "ui_email"))
        w.grid(row=1, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(frame_opts, textvariable=self.mail_var, width=30).grid(row=1, column=1, sticky="w", padx=5, pady=2)

        w = ttk.Label(frame_opts); w.configure(text=self.tr(w, "ui_password"))
        w.grid(row=2, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(frame_opts, textvariable=self.pass_var, show="*", width=30).grid(row=2, column=1, sticky="w", padx=5, pady=2)

        w = ttk.Label(frame_opts); w.configure(text=self.tr(w, "ui_pattern"))
        w.grid(row=3, column=0, sticky="e", padx=5, pady=2)
        ttk.Entry(frame_opts, textvariable=self.filename_template_var, width=40).grid(row=3, column=1, sticky="w", padx=5, pady=2)
        w = ttk.Label(frame_opts, font=("", 8), foreground="gray")
        w.configure(text=self.tr(w, "ui_pattern_hint")); w.grid(row=4, column=1, sticky="w", padx=5)

        # 機能トグル
        w = ttk.Checkbutton(frame_opts, variable=self.chapters_var)
        w.configure(text=self.tr(w, "ui_chapters")); w.grid(row=5, column=1, sticky="w", padx=5, pady=2)
        w = ttk.Checkbutton(frame_opts, variable=self.cover_var)
        w.configure(text=self.tr(w, "ui_cover")); w.grid(row=6, column=1, sticky="w", padx=5, pady=2)
        w = ttk.Checkbutton(frame_opts, variable=self.split_var)
        w.configure(text=self.tr(w, "ui_split")); w.grid(row=7, column=1, sticky="w", padx=5, pady=2)

        # 実行ボタン
        w = ttk.Button(self.root, command=self.run_recording_thread)
        w.configure(text=self.tr(w, "ui_start_recording")); w.pack(pady=10)

        # ログ
        w = ttk.LabelFrame(self.root, padding=10)
        w.configure(text=self.tr(w, "ui_log"))
        frame_log = w
        frame_log.pack(fill="both", expand=True, padx=10, pady=5)
        self.text_log = tk.Text(frame_log, height=12)
        self.text_log.pack(fill="both", expand=True)

        self.toggle_mode()

    def toggle_mode(self):
        if self.mode_var.get() == "manual":
            self.frame_url.pack_forget()
            self.frame_manual.pack(fill="x", padx=10, pady=5, after=self.root.children.get("!labelframe"))
        else:
            self.frame_manual.pack_forget()
            self.frame_url.pack(fill="x", padx=10, pady=5, after=self.root.children.get("!labelframe"))

    def set_now(self):
        self.start_time_var.set(datetime.datetime.now().strftime("%Y%m%d%H%M"))

    def paste_url(self):
        try:
            clipboard = self.root.clipboard_get()
            self.url_var.set(clipboard)
            self.log("クリップボードからURLを貼り付けました。")
        except Exception as e:
            self.log("クリップボードが空か、読み取りに失敗しました。")

    def log(self, message):
        self.text_log.insert(tk.END, message + "\n")
        self.text_log.see(tk.END)

    def toggle_url_timeshift(self):
        state = "normal" if self.url_timeshift_var.get() else "disabled"
        self.entry_url_delay.configure(state=state)
        self.entry_url_duration.configure(state=state)

    def http_request(self, url, headers=None, data=None, method='GET'):
        if headers is None: headers = {}
        if data is not None and isinstance(data, dict):
            data = urllib.parse.urlencode(data).encode('utf-8')
        
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req) as res:
            return res.read(), res.headers

    def get_stations_thread(self):
        threading.Thread(target=self.get_stations, daemon=True).start()

    def get_stations(self):
        self.log("放送局情報を取得中...")
        try:
            url = "https://radiko.jp/v3/station/region/full.xml"
            content, _ = self.http_request(url)
            root = ET.fromstring(content)
            
            display_values = []
            self.stations_data = []
            for station in root.findall(".//station"):
                sid = station.find("id").text
                name = station.find("name").text
                area_id = station.find("area_id").text
                timefree = station.find("timefree").text
                if timefree == "1":
                    self.stations_data.append({"id": sid, "name": name, "area_id": area_id})
                    display_values.append(f"{sid} : {name}")
            
            self.root.after(0, lambda: self.combo_station.configure(values=display_values))
            if display_values:
                self.root.after(0, lambda: self.combo_station.current(0))
            self.log(f"{len(display_values)} 局を取得しました。")
        except Exception as e:
            self.log(f"放送局取得エラー: {e}")

    def radiko_login(self, mail, password):
        self.log("ログイン中...")
        try:
            url = "https://radiko.jp/v4/api/member/login"
            data = {"mail": mail, "pass": password}
            content, _ = self.http_request(url, data=data, method='POST')
            import json
            res = json.loads(content)
            if res.get("radiko_session"):
                self.radiko_session = res["radiko_session"]
                return True
        except Exception as e:
            self.log(f"ログインエラー: {e}")
        return False

    def radiko_authorize(self):
        self.log("認証中...")
        try:
            # 認証1
            headers = {
                'X-Radiko-App': 'pc_html5',
                'X-Radiko-App-Version': '0.0.1',
                'X-Radiko-Device': 'pc',
                'X-Radiko-User': 'dummy_user'
            }
            _, res_headers = self.http_request("https://radiko.jp/v2/api/auth1", headers=headers)
            
            authtoken = res_headers.get('X-Radiko-AuthToken')
            keyoffset = int(res_headers.get('X-Radiko-KeyOffset'))
            keylength = int(res_headers.get('X-Radiko-KeyLength'))
            
            # 部分キー
            partial_key = base64.b64encode(AUTHKEY_VALUE[keyoffset:keyoffset+keylength].encode('utf-8')).decode('utf-8')
            
            # 認証2
            headers = {
                'X-Radiko-Device': 'pc',
                'X-Radiko-User': 'dummy_user',
                'X-Radiko-AuthToken': authtoken,
                'X-Radiko-PartialKey': partial_key
            }
            auth2_url = "https://radiko.jp/v2/api/auth2"
            if self.radiko_session:
                auth2_url += f"?radiko_session={self.radiko_session}"
            
            content, _ = self.http_request(auth2_url, headers=headers)
            self.authtoken = authtoken
            self.area_id = content.decode('utf-8').split(',')[0].strip()
            self.log(f"認証成功 (Area: {self.area_id})")
            return True
        except Exception as e:
            self.log(f"認証エラー: {e}")
        return False

    def get_program_title(self, station_id, from_time):
        try:
            # Radikoの日付境界は午前5時。
            # from_timeが00:00:00〜04:59:59の場合、番組は前日XMLに属する。
            dt_base = datetime.datetime.strptime(from_time[:8], "%Y%m%d")
            if int(from_time[8:12]) < 500:
                dt_base -= datetime.timedelta(days=1)
            
            date_str = dt_base.strftime("%Y%m%d")
            ft_full = from_time
            if len(ft_full) == 12: ft_full += "00"
            
            # area_idを検索
            area_id = None
            if not self.stations_data:
                self.get_stations() # stations_dataの読み込みを保証
                
            for s in self.stations_data:
                if s["id"] == station_id:
                    area_id = s["area_id"]
                    break
            
            if not area_id: return "Unknown_Title"
            
            api_url = f"https://api.radiko.jp/program/v3/date/{date_str}/area/{area_id}.xml"
            content, _ = self.http_request(api_url)
            root = ET.fromstring(content)
            
            # 局ノードを検索
            station_node = root.find(f".//station[@id='{station_id}']")
            if station_node is None: return "Unknown_Title"

            # ft_fullを含む番組を検索
            # 注意: FTが正確でない場合があるため ft <= time < to で探索
            for prog in station_node.findall(".//prog"):
                p_ft = prog.get("ft")
                p_to = prog.get("to")
                if p_ft <= ft_full < p_to:
                    title = prog.find("title").text
                    title = re.sub(r'[\\/:*?"<>|]', '_', title)
                    return title

        except Exception as e:
            self.log(f"番組名取得エラー: {e}")
        return "Unknown_Title"

    def resolve_area_id(self, station_id):
        """Look up a station's area id from cached data, falling back to the region XML."""
        for s in self.stations_data:
            if s["id"] == station_id:
                return s["area_id"]
        url = "https://radiko.jp/v3/station/region/full.xml"
        content, _ = self.http_request(url)
        root = ET.fromstring(content)
        station_node = root.find(f".//station[id='{station_id}']")
        if station_node is not None:
            return station_node.find("area_id").text
        return None

    def get_schedule(self, station_id, area_id, from_dt, to_dt):
        """局について [from_dt, to_dt) と重なる番組表エントリを取得。

        開始順に {"ft": datetime, "to": datetime, "title": str} のリストを返す。
        """
        programs = []
        # Radikoの日付境界は午前5時: 日付Dの番組はD 05:00〜D+1 04:59をカバーするため、
        # 重なりうるすべてのXML日付を収集する。
        dates = set()
        for dt in (from_dt, to_dt - datetime.timedelta(seconds=1)):
            base = dt if dt.hour >= 5 else dt - datetime.timedelta(days=1)
            dates.add(base.strftime("%Y%m%d"))
        for date_str in sorted(dates):
            api_url = f"https://api.radiko.jp/program/v3/date/{date_str}/area/{area_id}.xml"
            try:
                content, _ = self.http_request(api_url)
                root = ET.fromstring(content)
                station_node = root.find(f".//station[@id='{station_id}']")
                if station_node is None:
                    continue
                for prog in station_node.findall(".//prog"):
                    try:
                        p_ft = parse_radiko_ts(prog.get("ft"))
                        p_to = parse_radiko_ts(prog.get("to"))
                    except (ValueError, TypeError):
                        continue
                    title_el = prog.find("title")
                    title = (title_el.text or "Unknown") if title_el is not None else "Unknown"
                    if p_ft < to_dt and p_to > from_dt:
                        programs.append({"ft": p_ft, "to": p_to, "title": title})
            except Exception as e:
                self.log(f"スケジュール取得エラー ({date_str}): {e}")
        programs.sort(key=lambda p: p["ft"])
        return programs

    def get_program_content(self, station_id, program_start):
        """Radiko公開コンテンツAPIから番組内のイベントタイムラインとカバー画像を取得。

        program_startは番組表のft。返り値は (events, image_url)。
        eventsは番組開始からの秒数 {"start": 秒, "end": 秒, "title": 文字列} のリスト
        (取得できない場合は None)、image_urlは正方形カバー画像URL
        (横画像をフォールバック、どちらもなければ None)。
        非公式エンドポイントなので取得できないのは正常。
        """
        start_at = program_start.strftime("%Y%m%d%H%M%S")
        try:
            content, _ = self.http_request(
                f"{CONTENT_API_BASE}/programs/stations/{urllib.parse.quote(station_id)}/at/{start_at}")
            rec = json.loads(content).get("program")
            if not rec or rec.get("id") is None:
                return None, None
            # 番組表で枠が変更された可能性がある。完全一致のみ信頼する。
            # startAtはISO 8601 (often UTC)。JSTで比較する。
            sa = rec.get("startAt")
            if sa:
                try:
                    sa_dt = datetime.datetime.fromisoformat(str(sa).replace("Z", "+00:00"))
                    if sa_dt.tzinfo is not None:
                        sa_dt = sa_dt.astimezone(datetime.timezone(datetime.timedelta(hours=9))).replace(tzinfo=None)
                    if sa_dt != program_start:
                        return None, None
                except ValueError:
                    pass  # 解析不能; レコードを信頼
            image_url = rec.get("imageSquareUrl") or rec.get("imageUrl") or None
            if rec.get("hasChapter") is not True:
                return None, image_url
            content, _ = self.http_request(f"{CONTENT_API_BASE}/programs/{rec['id']}/chapters")
            raw = json.loads(content).get("chapters") or []
            events = []
            for item in raw:
                fs, ts = item.get("fromSec"), item.get("toSec")
                if fs is None or ts is None or ts <= fs:
                    continue
                if item.get("isMusic") and (item.get("musicTitle") or item.get("musicArtist")):
                    title = " - ".join(x for x in [item.get("musicArtist"), item.get("musicTitle")] if x)
                else:
                    title = (item.get("titleLong") or item.get("title") or "").strip()
                if not title:
                    continue
                events.append({"start": int(fs), "end": int(ts), "title": title})
            events.sort(key=lambda e: e["start"])
            return (events or None), image_url
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, None  # この番組のコンテンツなし; エラーではない
            self.log(f"コンテンツ取得エラー: {e}")
            return None, None
        except Exception as e:
            self.log(f"コンテンツが利用できません: {e}")
            return None, None

    def run_recording_thread(self):
        threading.Thread(target=self.run_recording, daemon=True).start()

    def run_recording(self):
        mail = self.mail_var.get()
        password = self.pass_var.get()
        
        if mail and password:
            if not self.radiko_login(mail, password):
                self.log("プレミアムログインに失敗しました。通常モードで続行します。")
                self.radiko_session = None

        if not self.radiko_authorize():
            self.log("認証に失敗しました。終了します。")
            return

        station_id = ""
        from_time = ""
        to_time = ""
        schedule = []

        if self.mode_var.get() == "manual":
            sel = self.station_var.get()
            station_id = sel.split(" : ")[0] if " : " in sel else sel
            from_time = self.start_time_var.get()
            if len(from_time) == 12: from_time += "00"
            
            duration_min = int(self.duration_var.get() or 0)
            dt_start = datetime.datetime.strptime(from_time, "%Y%m%d%H%M%S")
            dt_end = dt_start + datetime.timedelta(minutes=duration_min)
            to_time = dt_end.strftime("%Y%m%d%H%M%S")

            # チャプター/分割用の番組表スケジュールを取得 (致命でない)
            if self.chapters_var.get() or self.split_var.get():
                try:
                    area_id = self.resolve_area_id(station_id)
                    if area_id:
                        schedule = self.get_schedule(station_id, area_id, dt_start, dt_end)
                except Exception as e:
                    self.log(f"スケジュール取得に失敗しました。チャプターなしで続行します: {e}")
        else:
            url = self.url_var.get()
            try:
                if "#!/ts/" in url:
                    parts = url.split("#!/ts/")[1].split("/")
                    station_id = parts[0]
                    from_time = parts[1]
                elif "sid=" in url and "t=" in url:
                    import urllib.parse as up
                    parsed = up.urlparse(url)
                    qs = up.parse_qs(parsed.query)
                    station_id = qs['sid'][0]
                    from_time = qs['t'][0]
                
                if len(from_time) == 12: from_time += "00"
                self.log(f"URL解析: {station_id}, {from_time}")
                dt_start = datetime.datetime.strptime(from_time, "%Y%m%d%H%M%S")

                # 番組表スケジュールを検索: チャプター用の実際の番組長と、
                # (時間指定なしの) 録音窓そのものを得る。
                program = None
                if self.chapters_var.get() or self.split_var.get() or not self.url_timeshift_var.get():
                    try:
                        area_id = self.resolve_area_id(station_id)
                        if area_id:
                            schedule = self.get_schedule(station_id, area_id, dt_start, dt_start + datetime.timedelta(hours=12))
                            for p in schedule:
                                if p["ft"] <= dt_start < p["to"]:
                                    program = p
                                    break
                    except Exception as e:
                        self.log(f"スケジュール取得に失敗しました: {e}")

                # URLモードの時間指定ロジック
                if self.url_timeshift_var.get():
                    try:
                        delay = int(self.url_delay_var.get())
                        duration = int(self.url_duration_var.get())
                        dt_actual_start = dt_start + datetime.timedelta(minutes=delay)
                        dt_actual_end = dt_actual_start + datetime.timedelta(minutes=duration)
                        from_time = dt_actual_start.strftime("%Y%m%d%H%M%S")
                        to_time = dt_actual_end.strftime("%Y%m%d%H%M%S")
                        self.log(f"時間指定録音: {delay}分後から{duration}分間 (開始時刻: {from_time})")
                    except ValueError:
                        self.log("時間指定が無効なため、番組全体を録音します。")
                        dt_end = program["to"] if program else dt_start + datetime.timedelta(hours=1)
                        to_time = dt_end.strftime("%Y%m%d%H%M%S")
                else:
                    if program:
                        dt_end = program["to"]
                        self.log(f'番組全体を録音します: {program["title"]}（終了 {dt_end.strftime("%Y%m%d%H%M")}）')
                    else:
                        dt_end = dt_start + datetime.timedelta(hours=1)
                        self.log("番組表から番組長を取得できないため、1時間に設定します。")
                    to_time = dt_end.strftime("%Y%m%d%H%M%S")
            except Exception as e:
                self.log(f"URL解析エラー: {e}")
                return

        # ファイル名用のタイトルを取得
        self.log("詳細情報を取得中...")
        title = self.get_program_title(station_id, from_time)
        
        # フォルダとファイル名の構築
        station_dir = os.path.join(os.getcwd(), station_id)
        if not os.path.exists(station_dir):
            os.makedirs(station_dir)
            self.log(f"フォルダ作成: {station_id}")
            
        template = self.filename_template_var.get()
        filename = template.replace("{DATE}", from_time[:8])\
                           .replace("{TIME}", from_time[8:12])\
                           .replace("{TITLE}", title)\
                           .replace("{STATION}", station_id)
        
        output_file = os.path.join(station_dir, f"{filename}.m4a")

        # 録音ロジック
        try:
            # 1. 局のエリアIDを取得
            station_area_id = None
            for s in self.stations_data:
                if s["id"] == station_id:
                    station_area_id = s["area_id"]
                    break
            
            if not station_area_id:
                url = f"https://radiko.jp/v3/station/region/full.xml"
                content, _ = self.http_request(url)
                root = ET.fromstring(content)
                station_node = root.find(f".//station[id='{station_id}']")
                if station_node is not None:
                    station_area_id = station_node.find("area_id").text

            # 2. HLS URLを取得
            url = f"https://radiko.jp/v3/station/stream/pc_html5/{station_id}.xml"
            content, _ = self.http_request(url)
            root = ET.fromstring(content)
            
            is_premium = self.radiko_session is not None
            target_areafree = "1" if is_premium and self.area_id != station_area_id else "0"
            
            hls_urls = []
            for url_node in root.findall(".//url"):
                if url_node.get("timefree") == "1" and url_node.get("areafree") == target_areafree:
                    hls_urls.append(url_node.find("playlist_create_url").text)
            
            if not hls_urls:
                fallback = root.find(".//url[@timefree='1']/playlist_create_url")
                if fallback is not None: hls_urls = [fallback.text]

            self.log(f"録音開始: {title} ({station_id})")
            
            # FFmpeg検出
            ffmpeg_path = "ffmpeg"
            # 1. ローカルディレクトリを確認 (主にWindowsポータブル用)
            local_bin = "ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg"
            if os.path.exists(os.path.join(os.getcwd(), local_bin)):
                ffmpeg_path = os.path.abspath(local_bin)
            else:
                # 2. システムPATHを確認
                path_bin = shutil.which("ffmpeg")
                if path_bin:
                    ffmpeg_path = path_bin
            
            # self.log(f"FFmpeg path: {ffmpeg_path}")

            lsid = secrets.token_hex(16)
            ffmpeg_headers = f"X-Radiko-Authtoken: {self.authtoken}\r\nX-Radiko-AreaId: {self.area_id}"
            
            dt_from = datetime.datetime.strptime(from_time, "%Y%m%d%H%M%S")
            dt_to = datetime.datetime.strptime(to_time, "%Y%m%d%H%M%S")
            total_duration = int((dt_to - dt_from).total_seconds())

            # 番組表スケジュールからチャプターを構築: 番組境界 (分割用) と、
            # コンテンツAPIが提供する場合は番組内の細粒度イベント
            # (チャプターメタデータ用)。
            total_ms = int(total_duration * 1000)
            program_chapters = []
            meta_chapters = []
            cover_url = None
            want_chapters = self.chapters_var.get()
            want_cover = self.cover_var.get()
            need_content = want_chapters or want_cover
            for p in schedule:
                start_ms = max(0, int((p["ft"] - dt_from).total_seconds() * 1000))
                end_ms = min(total_ms, int((p["to"] - dt_from).total_seconds() * 1000))
                if end_ms <= start_ms:
                    continue
                program_chapters.append({"start": start_ms, "end": end_ms, "title": p["title"]})
                if not need_content:
                    continue
                events, image_url = self.get_program_content(station_id, p["ft"])
                if image_url and not cover_url:
                    cover_url = image_url
                if want_chapters and events:
                    base_ms = int((p["ft"] - dt_from).total_seconds() * 1000)
                    for ev in events:
                        s = max(0, base_ms + ev["start"] * 1000)
                        e = min(total_ms, base_ms + ev["end"] * 1000)
                        if e > s:
                            meta_chapters.append({"start": s, "end": e, "title": ev["title"]})
                    self.log(f'コンテンツタイムライン: {p["title"]} 内にイベント {len(events)} 個')
            if want_chapters:
                if not meta_chapters:
                    meta_chapters = program_chapters
                if program_chapters:
                    self.log(f"チャプター: イベント {len(meta_chapters)} 個（番組 {len(program_chapters)} 件）")
            chapters = meta_chapters if want_chapters else []

            # チャンク処理
            tmp_dir = tempfile.gettempdir()
            # Windowsのtempは問題があるが、標準ライブラリがクロスプラットフォームで最も安全
            if not os.path.exists(tmp_dir): os.makedirs(tmp_dir)
            tmp_base = f"radiko_tmp_{secrets.token_hex(4)}"
            filelist_path = os.path.join(tmp_dir, f"{tmp_base}_list.txt")
            chapters_path = os.path.join(tmp_dir, f"{tmp_base}_chapters.txt")
            if chapters:
                with open(chapters_path, "w", encoding="utf-8") as cf:
                    cf.write(";FFMETADATA1\n")
                    for ch in chapters:
                        title_line = re.sub(r"[\r\n]+", " ", ch["title"]).strip()
                        cf.write(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={ch['start']}\nEND={ch['end']}\ntitle={title_line}\n")
            
            chunk_files = []
            merged_file = None
            cover_path = None
            seek_ts = dt_from
            left_sec = total_duration
            chunk_no = 0
            
            success = False
            for hls_url in hls_urls:
                self.log(f"使用URL: {hls_url}")
                chunk_files = []
                seek_ts = dt_from
                left_sec = total_duration
                
                try:
                    while left_sec > 0:
                        l = min(300, left_sec)
                        if l == left_sec and l % 5 != 0:
                            l = ((l // 5) + 1) * 5
                        
                        chunk_seek = seek_ts.strftime("%Y%m%d%H%M%S")
                        chunk_end = (seek_ts + datetime.timedelta(seconds=l)).strftime("%Y%m%d%H%M%S")
                        chunk_file = os.path.join(tmp_dir, f"{tmp_base}_{chunk_no}.m4a")
                        
                        stream_url = (f"{hls_url}?station_id={station_id}&start_at={from_time}&ft={from_time}"
                                      f"&seek={chunk_seek}&end_at={chunk_end}&to={chunk_end}&l={l}&lsid={lsid}&type=c")
                        
                        cmd = [
                            ffmpeg_path,
                            "-headers", ffmpeg_headers,
                            "-http_seekable", "0",
                            "-seekable", "0",
                            "-i", stream_url,
                            "-acodec", "copy",
                            "-vn",
                            "-bsf:a", "aac_adtstoasc",
                            "-y",
                            chunk_file
                        ]
                        
                        
                        self.log(f"ダウンロード中... ({int((total_duration-left_sec)/total_duration*100)}%)")
                        
                        startupinfo = None
                        if platform.system() == "Windows":
                            startupinfo = subprocess.STARTUPINFO()
                            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                            startupinfo.wShowWindow = subprocess.SW_HIDE
                            
                        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, 
                                              text=True, encoding='utf-8', errors='replace',
                                              startupinfo=startupinfo)
                        err_out = ""
                        for line in proc.stdout:
                            if "error" in line.lower() or "400" in line:
                                err_out += line
                        proc.wait()
                        
                        if proc.returncode != 0:
                            self.log(f"エラー発生: {err_out.strip()}")
                            raise Exception("Download failed")
                        
                        chunk_files.append(chunk_file)
                        left_sec -= l
                        seek_ts += datetime.timedelta(seconds=l)
                        chunk_no += 1
                    
                    # 結合
                    with open(filelist_path, "w", encoding="utf-8") as f:
                        for cf in chunk_files:
                            p = cf.replace("\\", "/")
                            f.write(f"file '{p}'\n")
                    
                    self.log("ファイルを結合中...")
                    merged_file = output_file + ".merged.m4a"
                    concat_cmd = [ffmpeg_path, "-f", "concat", "-safe", "0", "-i", filelist_path, "-c", "copy", "-y", merged_file]
                    
                    startupinfo = None
                    if platform.system() == "Windows":
                        startupinfo = subprocess.STARTUPINFO()
                        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                        startupinfo.wShowWindow = subprocess.SW_HIDE

                    subprocess.run(concat_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo)

                    # カバー画像をダウンロード (最善努力; 致命エラーにしない)
                    cover_path = None
                    if want_cover and cover_url:
                        try:
                            img_content, _ = self.http_request(cover_url)
                            cover_path = os.path.join(tmp_dir, f"{tmp_base}_cover.jpg")
                            with open(cover_path, "wb") as cov:
                                cov.write(img_content)
                            self.log("カバー画像をダウンロードしました。")
                        except Exception as e:
                            self.log(f"カバー画像のダウンロードに失敗しました: {e}")
                            cover_path = None

                    # 最終の損失なしパス: チャプターと/またはカバー画像
                    if chapters or cover_path:
                        try:
                            final_cmd = [ffmpeg_path]
                            if chapters:
                                final_cmd += ["-f", "ffmetadata", "-i", chapters_path]
                            merged_idx = 1 if chapters else 0
                            final_cmd += ["-i", merged_file]
                            if cover_path:
                                final_cmd += ["-i", cover_path]
                            if chapters:
                                final_cmd += ["-map_metadata", "0", "-map_chapters", "0"]
                            final_cmd += ["-map", f"{merged_idx}:a", "-c:a", "copy"]
                            if cover_path:
                                final_cmd += ["-map", f"{merged_idx + 1}:v", "-c:v", "copy",
                                              "-disposition:v", "attached_pic",
                                              "-metadata:s:v", "title=cover (front)"]
                            final_cmd += ["-y", output_file]
                            subprocess.run(final_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo)
                            if chapters:
                                self.log("チャプター情報を埋め込みました。")
                        except Exception as e:
                            self.log(f"メタデータの変換に失敗したため、メタデータなしで録音を保持します: {e}")
                            os.replace(merged_file, output_file)
                    else:
                        os.replace(merged_file, output_file)
                    success = True
                    break
                except Exception as e:
                    self.log(f"リトライ中: {e}")
                    for cf in chunk_files:
                        if os.path.exists(cf): os.remove(cf)
                    continue

            # クリーンアップ
            if os.path.exists(filelist_path): os.remove(filelist_path)
            if os.path.exists(chapters_path): os.remove(chapters_path)
            if merged_file and os.path.exists(merged_file): os.remove(merged_file)
            if cover_path and os.path.exists(cover_path): os.remove(cover_path)
            for cf in chunk_files:
                if os.path.exists(cf): os.remove(cf)

            if success:
                self.log(f"録音成功: /{station_id}/{os.path.basename(output_file)}")

                # 番組境界で番組別ファイルに分割
                if self.split_var.get():
                    if program_chapters:
                        for idx, ch in enumerate(program_chapters):
                            ch_title = re.sub(r'[\\/:*?"<>|]', '_', ch["title"]).strip()
                            ch_dt = dt_from + datetime.timedelta(milliseconds=ch["start"])
                            name = template.replace("{DATE}", ch_dt.strftime("%Y%m%d"))\
                                           .replace("{TIME}", ch_dt.strftime("%H%M"))\
                                           .replace("{TITLE}", ch_title)\
                                           .replace("{STATION}", station_id)
                            split_file = os.path.join(station_dir, f"{name}.m4a")
                            split_cmd = [ffmpeg_path,
                                         "-ss", f"{ch['start'] / 1000:.3f}",
                                         "-t", f"{(ch['end'] - ch['start']) / 1000:.3f}",
                                         "-i", output_file,
                                         "-c", "copy", "-y", split_file]
                            try:
                                subprocess.run(split_cmd, check=True, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, startupinfo=startupinfo)
                                self.log(f"分割ファイルを作成しました: {os.path.basename(split_file)}")
                            except Exception as e:
                                self.log(f"チャプター {idx + 1} の分割に失敗しました: {e}")
                    else:
                        self.log("分割をスキップ: 番組データがありません。")
            else:
                self.log("録音に失敗しました。")

        except Exception as e:
            self.log(f"エラー: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = RadikoRecorderGUI(root)
    root.mainloop()
