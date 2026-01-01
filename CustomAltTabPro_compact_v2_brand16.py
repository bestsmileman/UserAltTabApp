# -*- coding: utf-8 -*-
"""
CustomAltTabPro_compact_v2_brand16.py  (FINAL ALL-IN-ONE + show_overlay/hide_overlay fix)

포함 기능:
- TopBar 얇은 두께(풀/중앙 동일 여백 10,4,10,4) + sizeHint 기반 높이 동기화
- 브랜드 옆 작성자: CustomAltTabPro  ·  by AJu & Copilot
- 버튼 라벨: 다음 동작(이정표)
  * 풀화면: 화면크기 중 / 중앙화면: 화면크기 풀
  * 부팅유지: 꺼짐이면 부팅유지 켬, 켜짐이면 부팅유지 끔
- 5열 균등 그리드 / 보기·열 조절 / 검색(흰 글자) / 필터 버튼
- 드래그-재배치(연쇄 이동) + 논리 순서 저장(_order)
- 빈영역 드래그 이동(TopBar/스크롤뷰포트)
- 부팅 유지 토글(HKCU Run) + 상태 저장
- 긴급(잠시) 토스트 배너
- 핫키: Ctrl+Space(홀드), ESC 닫기
- **show_overlay()/hide_overlay() 메서드 포함** (AttributeError 방지)
"""
import sys
import json
import time
import ctypes
from ctypes import wintypes
from pathlib import Path
import os
import winreg
import win32gui
import win32process
import win32con
import psutil
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton,
    QHBoxLayout, QVBoxLayout, QFileIconProvider,
    QLineEdit, QComboBox, QSizePolicy, QDialog, QDialogButtonBox,
    QInputDialog, QScrollArea
)
from PyQt6.QtCore import Qt, QPoint, QSize, QFileInfo, QTimer, QEvent
from PyQt6.QtGui import QPixmap

APP_NAME = "CustomAltTabPro"
APP_VERSION = "v2-brand16-allinone"
SETTINGS_FILE = "alt_tab_settings.json"
_icon_cache = {}
HOTKEY_MODE = 'hold_ctrl_space'
CENTER_SIZE = (920, 640)

# --- 유틸 ---
def get_exe_path_from_hwnd(hwnd: int) -> str:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        p = psutil.Process(pid)
        return p.exe() or ""
    except Exception:
        return ""

def get_file_icon_pixmap(exe_path: str, size_px: int = 24) -> QPixmap:
    key = (exe_path, size_px)
    if key in _icon_cache:
        return _icon_cache[key]
    try:
        provider = QFileIconProvider(); fi = QFileInfo(exe_path)
        icon = provider.icon(fi); pm = icon.pixmap(QSize(size_px, size_px))
        if pm.isNull(): raise RuntimeError("icon null")
        _icon_cache[key] = pm; return pm
    except Exception:
        pm = QPixmap(size_px, size_px); pm.fill(Qt.GlobalColor.gray)
        _icon_cache[key] = pm; return pm

TYPE_ORDER = ['HWP','Excel','Word','Browser','Folder','VSCode','Shell','Video','Image','App']

def classify_type(process: str, title: str):
    p = (process or '').lower(); t = (title or '').lower(); ext = ''
    for e in ['.xlsx','.xls','.doc','.docx','.hwp','.mp4','.mkv','.avi','.mov','.jpg','.jpeg','.png','.gif']:
        if e in t: ext = e; break
    if 'hwp' in p or ext == '.hwp': return 'HWP'
    if any(x in p for x in ['excel','excelex']) or ext in ['.xlsx','.xls'] or 'excel' in t: return 'Excel'
    if any(x in p for x in ['winword','word']) or ext in ['.doc','.docx']: return 'Word'
    if any(x in p for x in ['chrome','msedge','whale','firefox','brave']) or any(x in t for x in ['http','www.', '.com']): return 'Browser'
    if 'explorer' in p or 'folder' in t: return 'Folder'
    if 'code' in p or 'visual studio' in p: return 'VSCode'
    if 'powershell' in p or 'cmd' in p or 'terminal' in p: return 'Shell'
    if ext in ['.mp4','.mkv','.avi','.mov']: return 'Video'
    if ext in ['.jpg','.jpeg','.png','.gif']: return 'Image'
    return 'App'

# --- 창 활성화 ---
def activate_window(hwnd: int) -> bool:
    try:
        if not win32gui.IsWindow(hwnd): return False
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        cur_thread = win32process.GetCurrentThreadId()
        target_thread = win32process.GetWindowThreadProcessId(hwnd)[0]
        attached = False
        try: attached = win32gui.AttachThreadInput(cur_thread, target_thread, True)
        except Exception: attached = False
        try: win32gui.BringWindowToTop(hwnd)
        except Exception: pass
        try: win32gui.SetActiveWindow(hwnd)
        except Exception: pass
        ok = True
        try: win32gui.SetForegroundWindow(hwnd)
        except Exception: ok = False
        if attached:
            try: win32gui.AttachThreadInput(cur_thread, target_thread, False)
            except Exception: pass
        return ok or win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return False

# --- 훅 ---
WH_KEYBOARD_LL = 13; VK_SPACE = 0x20; VK_MENU = 0x12
try: LRESULT = wintypes.LRESULT
except AttributeError: LRESULT = ctypes.c_ssize_t
try: ULONG_PTR = wintypes.ULONG_PTR
except AttributeError: ULONG_PTR = ctypes.c_size_t
class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD),("scanCode", wintypes.DWORD),("flags", wintypes.DWORD),("time", wintypes.DWORD),("dwExtraInfo", ULONG_PTR)]
LowLevelKeyboardProc = ctypes.WINFUNCTYPE(LRESULT, wintypes.INT, wintypes.WPARAM, ctypes.POINTER(KBDLLHOOKSTRUCT))
user32 = ctypes.windll.user32; kernel32 = ctypes.windll.kernel32
class HotkeyManager:
    def __init__(self, overlay_ref): self.overlay = overlay_ref; self.hook=None
    def install(self):
        @LowLevelKeyboardProc
        def _proc(nCode, wParam, kb):
            if nCode == win32con.HC_ACTION:
                vk = kb.contents.vkCode
                is_down = (wParam == win32con.WM_KEYDOWN or wParam == win32con.WM_SYSKEYDOWN)
                is_up = (wParam == win32con.WM_KEYUP or wParam == win32con.WM_SYSKEYUP)
                if HOTKEY_MODE == 'hold_ctrl_space':
                    ctrl = user32.GetKeyState(win32con.VK_CONTROL) & 0x8000
                    if vk == VK_SPACE:
                        if is_down and ctrl: self.overlay.show_overlay()
                        elif is_up: self.overlay.hide_overlay()
                elif HOTKEY_MODE == 'experimental_alt_tab':
                    if vk == VK_MENU:
                        if is_down: self.overlay.show_overlay()
                        elif is_up: self.overlay.hide_overlay()
                if vk == win32con.VK_ESCAPE and is_down: self.overlay.hide_overlay()
            return user32.CallNextHookEx(self.hook, nCode, wParam, kb)
        self._callback = _proc
        self.hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._callback, kernel32.GetModuleHandleW(None), 0)
        return bool(self.hook)
    def uninstall(self):
        if self.hook: user32.UnhookWindowsHookEx(self.hook); self.hook=None

# --- 카드 ---
class DraggableIcon(QWidget):
    def __init__(self, title: str, hwnd: int, parent=None, size_mode: str = "large", cell_width: int | None = None, title_max_override: int | None = None):
        super().__init__(parent)
        self.hwnd = hwnd; self.dragging=False; self.offset=QPoint(0,0); self._press_pos=None
        if size_mode == "mini": self.setFixedHeight(32); icon_px, font_px, text_max = 20,11,16; pad_h,pad_w=4,8
        elif size_mode == "small": self.setFixedHeight(40); icon_px, font_px, text_max = 24,12,18; pad_h,pad_w=6,10
        else: self.setFixedHeight(56); icon_px, font_px, text_max = 32,14,24; pad_h,pad_w=8,12
        if title_max_override is not None: text_max = title_max_override
        if cell_width is not None: self.setFixedWidth(max(100, cell_width - 8))
        self.setStyleSheet("QWidget{background-color:#2b2f33;color:#e8eaed;border-radius:8px;border:1px solid #3c4450;}")
        h = QHBoxLayout(self); h.setContentsMargins(pad_w,pad_h,pad_w,pad_h); h.setSpacing(8)
        exe_path = get_exe_path_from_hwnd(self.hwnd); proc = exe_path.split("\\")[-1] if exe_path else ""
        lbl_icon = QLabel(self); pm = get_file_icon_pixmap(exe_path, 24 if size_mode!="large" else 32); lbl_icon.setPixmap(pm); lbl_icon.setFixedSize(pm.width(), pm.height()); h.addWidget(lbl_icon)
        display_title = title if len(title) <= text_max else (title[:text_max] + "…"); display_proc = proc if len(proc) <= 12 else (proc[:12] + "…")
        lbl_txt = QLabel(f"{display_title} ({display_proc})", self); lbl_txt.setStyleSheet(f"font-size:{14 if size_mode=='large' else 12}px;"); lbl_txt.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        h.addWidget(lbl_txt,1); self.setCursor(Qt.CursorShape.OpenHandCursor)
    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.dragging=True; self.offset=event.pos(); self._press_pos=event.globalPosition(); self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif event.button()==Qt.MouseButton.RightButton:
            self._activate_and_hide()
    def _activate_and_hide(self):
        if activate_window(self.hwnd):
            main = self.window()
            if isinstance(main, CustomAltTab):
                main.hide_overlay()
    def mouseMoveEvent(self, event):
        if self.dragging:
            new_pos = self.mapToParent(event.pos()-self.offset); parent=self.parentWidget()
            if parent:
                x=max(0,min(new_pos.x(), parent.width()-self.width())); y=max(0,min(new_pos.y(), parent.height()-self.height())); self.move(x,y)
            else: self.move(new_pos)
    def mouseReleaseEvent(self, event):
        self.dragging=False; self.setCursor(Qt.CursorShape.OpenHandCursor)
        if event.button()==Qt.MouseButton.LeftButton and self._press_pos is not None:
            delta=(event.globalPosition()-self._press_pos).toPoint()
            if abs(delta.x())<3 and abs(delta.y())<3:
                self._activate_and_hide()
            else:
                main=self.window()
                if isinstance(main, CustomAltTab):
                    main.handle_card_drop(self)
        self._press_pos=None
    def mouseDoubleClickEvent(self, event): self._activate_and_hide()

# --- About & 브랜드 ---
class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle(f"About {APP_NAME}"); self.setModal(True)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        v=QVBoxLayout(self); info=QLabel(self)
        build_time=time.strftime('%Y-%m-%d %H:%M:%S'); here=Path(__file__).parent
        info.setText(f"<b>{APP_NAME}</b> {APP_VERSION}<br/>Build time: {build_time}<br/>Location: {here.as_posix()}<br/><br/>© 2026 CustomAltTabPro. All rights reserved."); info.setStyleSheet("color:#e8eaed;font-size:13px;")
        v.addWidget(info)
        btns=QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self); btns.rejected.connect(self.close); v.addWidget(btns)
        self.setStyleSheet("background-color:#2b2f33;")

class ClickableBrand(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        h=QHBoxLayout(self); h.setContentsMargins(0,0,6,0); h.setSpacing(8)
        here=Path(__file__).parent; ico_path=here/'wlo.ico'
        pm=QPixmap(str(ico_path)) if ico_path.exists() else QPixmap(24,24)
        if pm.isNull(): pm=QPixmap(24,24); pm.fill(Qt.GlobalColor.darkGray)
        logo_lbl=QLabel(self); logo_lbl.setPixmap(pm.scaled(24,24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)); logo_lbl.setFixedSize(24,24)
        title_lbl=QLabel(f"{APP_NAME}  ·  by AJu & Copilot", self); title_lbl.setStyleSheet("color:#A0B4FF;font-weight:bold;font-size:14px;")
        h.addWidget(logo_lbl); h.addWidget(title_lbl)
    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton:
            dlg=AboutDialog(self); dlg.exec()

# --- 메인 ---
class CustomAltTab(QWidget):
    def __init__(self):
        super().__init__(); self.setWindowTitle(f"나만의 알탭 ({APP_VERSION})")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet("background-color: rgba(30, 30, 30, 230);")
        QApplication.instance().processEvents()
        screen=QApplication.primaryScreen().availableGeometry(); self.setGeometry(screen)
        self.icons=[]; self.saved_positions=self.load_settings(); self.view_mode="large"; self.columns=5
        self.search_text=""; self.layout_mode=self.saved_positions.get('_layout_mode','grid'); self.type_filter=None; self.use_saved_positions=True
        self.hotkey=HotkeyManager(self)
        self.is_center_mode=False; self.dragging_window=False; self.drag_offset=QPoint(0,0)
        self.boot_autostart = bool(self.saved_positions.get('_boot_autostart', False))
        self._build_ui(); self._apply_full_styles(); self._update_action_labels(); self._sync_topbar_height()
        self.scroll_top.viewport().installEventFilter(self)
        # show_overlay/hide_overlay 메서드가 존재하므로 안전하게 설치
        self.hotkey.install(); self.show_overlay()

    # --- overlay 표시/숨김 (버그 수정 포인트) ---
    def show_overlay(self):
        self.show(); self.raise_(); self.activateWindow()
    def hide_overlay(self):
        self.hide()

    # --- TopBar 빈공간 드래그 + 뷰포트 eventFilter ---
    def eventFilter(self, obj, event):
        if obj is self.scroll_top.viewport():
            if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton and not self.isFullScreen():
                self.dragging_window=True; self.drag_offset=event.globalPosition().toPoint() - self.frameGeometry().topLeft(); return True
            elif event.type()==QEvent.Type.MouseMove and self.dragging_window and not self.isFullScreen():
                pos = event.globalPosition().toPoint() - self.drag_offset; self.move(pos); return True
            elif event.type()==QEvent.Type.MouseButtonRelease:
                self.dragging_window=False; return True
        return super().eventFilter(obj, event)
    def topbar_mousePress(self, event):
        if event.button()==Qt.MouseButton.LeftButton and not self.isFullScreen():
            self.dragging_window=True; self.drag_offset=event.globalPosition().toPoint() - self.frameGeometry().topLeft()
    def topbar_mouseMove(self, event):
        if self.dragging_window and not self.isFullScreen():
            pos = event.globalPosition().toPoint() - self.drag_offset
            self.move(pos)
    def topbar_mouseRelease(self, event): self.dragging_window=False

    def _build_ui(self):
        # TopBar 구성
        self.topbar = QWidget(self)
        self.topbar.mousePressEvent = self.topbar_mousePress
        self.topbar.mouseMoveEvent = self.topbar_mouseMove
        self.topbar.mouseReleaseEvent = self.topbar_mouseRelease
        self.top_layout = QHBoxLayout(self.topbar); self.top_layout.setContentsMargins(10,4,10,4); self.top_layout.setSpacing(8)
        # 좌측 브랜드
        self.brand = ClickableBrand(self); self.top_layout.addWidget(self.brand)
        # 검색(화이트)
        self.ed_search = QLineEdit(self); self.ed_search.setPlaceholderText("검색: 제목 또는 프로세스")
        self.ed_search.textChanged.connect(self.on_search_change); self.ed_search.setFixedWidth(300)
        self.top_layout.addWidget(self.ed_search)
        # 보기/열
        self.cb_view = QComboBox(self); self.cb_view.addItems(["보통","작게","미니"]); self.cb_view.currentIndexChanged.connect(self.on_view_change); self.top_layout.addWidget(self.cb_view)
        self.cb_columns = QComboBox(self); self.cb_columns.addItems(["2열","3열","4열","5열"]); self.cb_columns.setCurrentIndex(3); self.cb_columns.currentIndexChanged.connect(self.on_columns_change); self.top_layout.addWidget(self.cb_columns)
        # 정렬/새로고침/저장/크기
        self.btn_sort = QPushButton("이름순 정렬", self); self.btn_sort.clicked.connect(self.sort_by_name); self.top_layout.addWidget(self.btn_sort)
        self.btn_group = QPushButton("항목별 정렬", self); self.btn_group.clicked.connect(self.sort_by_category); self.top_layout.addWidget(self.btn_group)
        self.btn_refresh = QPushButton("새로고침(F5)", self); self.btn_refresh.clicked.connect(self.on_refresh_clicked); self.btn_refresh.setShortcut("F5"); self.top_layout.addWidget(self.btn_refresh)
        self.btn_save = QPushButton("변경내용 저장", self); self.btn_save.clicked.connect(self.save_settings); self.top_layout.addWidget(self.btn_save)
        self.btn_size = QPushButton("화면크기 중", self); self.btn_size.clicked.connect(self.toggle_size); self.top_layout.addWidget(self.btn_size)
        self.btn_boot = QPushButton("부팅유지 켬", self); self.btn_boot.clicked.connect(self.toggle_boot_autostart); self.top_layout.addWidget(self.btn_boot)
        self.top_layout.addStretch(1)
        # 필터 버튼들
        self.filter_buttons = []
        for label in ["전체","Excel","Word","Browser","Video","Image","HWP","Folder","VSCode","Shell","App"]:
            b = QPushButton(label, self); b.clicked.connect(lambda _, name=label: self.apply_filter(name)); self.filter_buttons.append(b); self.top_layout.addWidget(b)
        # 긴급/닫기
        self.btn_emergency = QPushButton("잠시(긴급)", self); self.btn_emergency.clicked.connect(self.show_emergency_banner); self.top_layout.addWidget(self.btn_emergency)
        self.btn_close = QPushButton("닫기 (ESC)", self); self.btn_close.clicked.connect(self.on_close_clicked); self.top_layout.addWidget(self.btn_close)
        # TopBar 스크롤
        self.scroll_top = QScrollArea(self); self.scroll_top.setWidget(self.topbar); self.scroll_top.setWidgetResizable(True)
        self.scroll_top.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_top.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_top.setStyleSheet("QScrollArea{background-color:transparent;border:0px;} QScrollArea > QWidget > QWidget{background:transparent}")
        # 루트 레이아웃
        root = QVBoxLayout(self); root.setContentsMargins(16,12,16,12); root.setSpacing(8)
        root.addWidget(self.scroll_top)
        self.icon_container = QWidget(self); self.icon_container.setStyleSheet("background-color: rgba(0,0,0,0);")
        self.icon_container.setMinimumSize(QSize(896, 560)); root.addWidget(self.icon_container)
        self.reload(force_reflow=True)

    # --- 스타일 적용(풀/중앙) + 높이 동기화 ---
    def _apply_full_styles(self):
        self.topbar.setStyleSheet("background-color:#1f2430; border-radius:8px;")
        self.top_layout.setContentsMargins(10,4,10,4)
        base_btn = "background-color:#34495e;color:white;font-size:12px;padding:3px 7px;border-radius:6px;"
        for w in [self.btn_sort, self.btn_group, self.btn_refresh, self.btn_save, self.btn_size, self.btn_boot, self.btn_emergency, self.btn_close] + self.filter_buttons:
            w.setStyleSheet(base_btn)
        self.ed_search.setStyleSheet("QLineEdit{color:#ffffff; background-color:#2a2e39; border:1px solid #3c4450; border-radius:6px; padding:3px 7px; font-size:12px;}")
        self.scroll_top.setStyleSheet("""
QScrollArea{background-color:transparent;border:0px;}
QScrollBar::horizontal{background:#2a2e39;height:8px;border-radius:4px;margin:0px 12px 2px 12px;}
QScrollBar::handle:horizontal{background:#4b5366;border-radius:4px;}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal{width:0;height:0;}
""")
    def _apply_center_styles(self):
        self.topbar.setStyleSheet("background-color:#1f2430; border-radius:8px;")
        self.top_layout.setContentsMargins(10,4,10,4)
        center_btn = "background-color:#34495e;color:white;font-size:14px;padding:3px 7px;border-radius:6px;"
        for w in [self.btn_sort, self.btn_group, self.btn_refresh, self.btn_save, self.btn_size, self.btn_boot, self.btn_emergency, self.btn_close] + self.filter_buttons:
            w.setStyleSheet(center_btn)
        self.ed_search.setStyleSheet("QLineEdit{color:#ffffff; background-color:#2a2e39; border:1px solid #3c4450; border-radius:6px; padding:3px 7px; font-size:14px;}")
        self.scroll_top.setStyleSheet("""
QScrollArea{background-color:transparent;border:0px;}
QScrollBar::horizontal{background:#2a2e39;height:8px;border-radius:4px;margin:0px 12px 2px 12px;}
QScrollBar::handle:horizontal{background:#4b5366;border-radius:4px;}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal{width:0;height:0;}
""")
    def _sync_topbar_height(self):
        QApplication.instance().processEvents()
        h = self.topbar.sizeHint().height()
        self.scroll_top.setFixedHeight(h + 2)

    # --- 긴급 배너 ---
    def show_emergency_banner(self):
        text, ok = QInputDialog.getText(self, "긴급 메시지", "빠뜨린 내용을 간단히 입력:")
        if ok and text.strip():
            dlg=QDialog(self); dlg.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            dlg.setStyleSheet("background-color: rgba(230,126,34,220); border-radius:8px;"); v=QVBoxLayout(dlg); v.setContentsMargins(16,10,16,10)
            lbl=QLabel(text.strip(), dlg); lbl.setStyleSheet("color:white;font-weight:bold;font-size:14px;"); v.addWidget(lbl)
            screen=QApplication.primaryScreen().availableGeometry(); w=max(260, min(680, len(text.strip())*9)); h=40; dlg.resize(w,h)
            x=screen.x()+(screen.width()-w)//2; y=screen.y()+22; dlg.move(x,y); dlg.show(); QTimer.singleShot(10000, dlg.close)

    # --- 데이터/레이아웃 ---
    def enumerate_hwnds(self):
        hwnds=[]
        def _enum_cb(hwnd,_):
            if win32gui.IsWindowVisible(hwnd):
                t=win32gui.GetWindowText(hwnd)
                if t: hwnds.append(hwnd)
        win32gui.EnumWindows(_enum_cb, None); return hwnds
    def get_grid_preset(self):
        base_row_h = 84 if self.view_mode=="large" else (64 if self.view_mode=="small" else 52)
        max_cols=self.columns; x0,y0=16,16; gap_x=12
        container_w=max(self.icon_container.width(), self.icon_container.minimumWidth()); avail_w=max(100, container_w - x0*2)
        col_width=(avail_w - gap_x*(max_cols-1)) // max_cols
        return col_width, base_row_h, x0, y0, max_cols, gap_x
    def get_ribbon_preset(self):
        base_row_h = 48 if self.view_mode=="large" else (44 if self.view_mode=="small" else 40)
        x0,y0=16,16; gap_x=8
        container_w=max(self.icon_container.width(), self.icon_container.minimumWidth()); avail_w=max(100, container_w - x0*2)
        min_cell = 220 if self.view_mode=="large" else (200 if self.view_mode=="small" else 180)
        max_cols=max(1, min(6, (avail_w + gap_x) // (min_cell + gap_x)))
        col_width=(avail_w - gap_x*(max_cols-1)) // max_cols
        title_max_override = 30 if self.view_mode=="large" else (26 if self.view_mode=="small" else 22)
        return col_width, base_row_h, x0, y0, max_cols, gap_x, title_max_override
    def clear_icons(self):
        for w in self.icons: w.setParent(None)
        self.icons.clear()
    def reload(self, force_reflow: bool=False):
        self.clear_icons(); hwnds=self.enumerate_hwnds()
        def sort_key(hwnd):
            title=win32gui.GetWindowText(hwnd); exe=get_exe_path_from_hwnd(hwnd); proc=exe.split('\\')[-1] if exe else ''
            typ=classify_type(proc, title); idx=TYPE_ORDER.index(typ) if typ in TYPE_ORDER else len(TYPE_ORDER)
            return (idx, title.lower())
        hwnds.sort(key=sort_key)
        # 저장된 논리 순서(_order)가 있으면 우선 적용
        order_list = self.saved_positions.get('_order')
        if isinstance(order_list, list) and order_list:
            key_map = {f"{h}\n"+win32gui.GetWindowText(h)[:32]: h for h in hwnds}
            ordered = [key_map[k] for k in order_list if k in key_map]
            for h in hwnds:
                if h not in ordered: ordered.append(h)
            hwnds = ordered
        # 프리셋 적용
        if self.layout_mode=='ribbon':
            col_width,row_h,x0,y0,max_cols,gap_x,title_max=self.get_ribbon_preset(); self.icon_container.grid_preset=(col_width,row_h,x0,y0,gap_x); self._max_cols=max_cols
        else:
            col_width,row_h,x0,y0,max_cols,gap_x=self.get_grid_preset(); title_max=None; self.icon_container.grid_preset=(col_width,row_h,x0,y0,gap_x); self._max_cols=max_cols
        x,y=x0,y0; col=0
        for hwnd in hwnds:
            title=win32gui.GetWindowText(hwnd)
            if title in ["Program Manager", self.windowTitle()]: continue
            exe=get_exe_path_from_hwnd(hwnd); proc=exe.split('\\')[-1] if exe else ''
            hay=(title+' '+proc).lower()
            if self.search_text and self.search_text.lower() not in hay: continue
            typ=classify_type(proc, title)
            if self.type_filter and self.type_filter != '전체' and typ != self.type_filter: continue
            card=DraggableIcon(title, hwnd, self.icon_container, size_mode=self.view_mode, cell_width=col_width, title_max_override=(30 if self.layout_mode=='ribbon' else None))
            key=self.make_key(hwnd, title); pos=self.saved_positions.get(key)
            if (self.use_saved_positions and not force_reflow and not self.search_text and (self.type_filter in [None,'전체']) and pos):
                card.move(int(pos.get('x', x)), int(pos.get('y', y)))
            else:
                card.move(x,y)
            col+=1
            if col>=self._max_cols: col=0; x=x0; y+=row_h
            else: x+=col_width+gap_x
            card.show(); self.icons.append(card)

    # --- 드롭 처리(연쇄 이동) ---
    def handle_card_drop(self, card: DraggableIcon):
        try:
            idx_src = self.icons.index(card)
        except ValueError:
            return
        col_width,row_h,x0,y0,gap_x = self.icon_container.grid_preset
        max_cols = self._max_cols
        cx = max(card.x(), x0); cy = max(card.y(), y0)
        t_col = max(0, min((cx - x0 + (col_width//2)) // (col_width + gap_x), max_cols-1))
        t_row = max(0, (cy - y0 + (row_h//2)) // row_h)
        idx_tgt = min(t_row*max_cols + t_col, len(self.icons)-1)
        if idx_tgt == idx_src: return
        w = self.icons.pop(idx_src); self.icons.insert(idx_tgt, w)
        self._reflow_icons(); self._save_order_only()

    def _save_order_only(self):
        data = self.saved_positions; order_keys = []
        for card in self.icons:
            key = self.make_key(card.hwnd, win32gui.GetWindowText(card.hwnd))
            order_keys.append(key)
        data['_order'] = order_keys
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception: pass

    # --- 핸들러 ---
    def on_refresh_clicked(self): self.type_filter=None; self.reload(force_reflow=True)
    def on_search_change(self, text: str): self.search_text=text; self.reload(force_reflow=True)
    def on_view_change(self, idx: int): self.view_mode={"보통":"large","작게":"small","미니":"mini"}[self.cb_view.currentText()]; self.reload(force_reflow=True)
    def on_columns_change(self, idx: int): self.columns=idx+2; self.reload(force_reflow=True)
    def sort_by_name(self): self.icons.sort(key=lambda w: win32gui.GetWindowText(w.hwnd).lower()); self._reflow_icons(); self._save_order_only()
    def sort_by_category(self):
        def keyfunc(w):
            title=win32gui.GetWindowText(w.hwnd); exe=get_exe_path_from_hwnd(w.hwnd); proc=exe.split('\\')[-1] if exe else ''
            typ=classify_type(proc, title); idx=TYPE_ORDER.index(typ) if typ in TYPE_ORDER else len(TYPE_ORDER)
            return (idx, title.lower())
        self.icons.sort(key=keyfunc); self._reflow_icons(); self._save_order_only()
    def _reflow_icons(self):
        if self.layout_mode=='ribbon': col_width,row_h,x0,y0,max_cols,gap_x,_=self.get_ribbon_preset()
        else: col_width,row_h,x0,y0,max_cols,gap_x=self.get_grid_preset()
        self._max_cols=max_cols
        x,y=x0,y0; col=0
        for w in self.icons:
            w.move(x,y); col+=1
            if col>=max_cols: col=0; x=x0; y+=row_h
            else: x+=col_width+gap_x
        print("정렬/배치 완료")
    def apply_filter(self, name: str): self.type_filter=None if name=='전체' else name; self.reload(force_reflow=True)

    # --- 화면 크기 토글 ---
    def toggle_size(self):
        if self.is_center_mode:
            self.is_center_mode=False
            self.setMinimumSize(0,0); self.setMaximumSize(16777215,16777215)
            self.showFullScreen(); self._apply_full_styles()
        else:
            self.is_center_mode=True
            self.showNormal(); w,h=CENTER_SIZE; self.resize(w,h)
            screen=QApplication.primaryScreen().availableGeometry(); cx=screen.x()+(screen.width()-w)//2; cy=screen.y()+(screen.height()-h)//2
            self.move(cx, cy); self._apply_center_styles()
        self._update_action_labels(); self._sync_topbar_height()

    # --- 부팅 유지(자동 시작) ---
    def toggle_boot_autostart(self):
        self.boot_autostart = not self.boot_autostart
        self.saved_positions['_boot_autostart'] = self.boot_autostart
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f: json.dump(self.saved_positions, f, ensure_ascii=False, indent=4)
        except Exception: pass
        try:
            key_path = r"Software\\Microsoft\\Windows\\CurrentVersion\\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as rk:
                if self.boot_autostart:
                    py = sys.executable; script = os.path.abspath(__file__); cmd = f'"{py}" "{script}"'
                    winreg.SetValueEx(rk, APP_NAME, 0, winreg.REG_SZ, cmd)
                    print("부팅 유지가 켜졌습니다 (자동 시작 등록)")
                else:
                    try: winreg.DeleteValue(rk, APP_NAME)
                    except FileNotFoundError: pass
                    print("부팅 유지가 꺼졌습니다 (자동 시작 해제)")
        except Exception as e:
            print("부팅 유지 설정 중 오류:", e)
        self._update_action_labels()

    def _update_action_labels(self):
        self.btn_size.setText("화면크기 풀" if self.is_center_mode else "화면크기 중")
        self.btn_boot.setText("부팅유지 끔" if self.boot_autostart else "부팅유지 켬")

    def on_close_clicked(self):
        try: self.hotkey.uninstall()
        except Exception: pass
        self.close()

    # 저장/불러오기
    def save_settings(self):
        data={'_layout_mode': self.layout_mode, '_boot_autostart': self.boot_autostart}
        order_keys=[]
        for card in self.icons:
            key=self.make_key(card.hwnd, win32gui.GetWindowText(card.hwnd)); order_keys.append(key)
            data[key]={"x":card.x(),"y":card.y(),"view":self.view_mode,"cols":self.columns}
        data['_order']=order_keys
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=4)
        print("변경내용이 저장되었습니다."); self.use_saved_positions=True
    def load_settings(self):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f: return json.load(f)
        except Exception: return {}
    def make_key(self, hwnd: int, title: str) -> str: return f"{hwnd}\n{title[:32]}"
    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key()==Qt.Key.Key_T:
            self.layout_mode='ribbon' if self.layout_mode=='grid' else 'grid'; self.reload(force_reflow=True); return
        if event.key()==Qt.Key.Key_Escape: self.on_close_clicked(); return
        elif event.key()==Qt.Key.Key_F5: self.on_refresh_clicked(); return
        super().keyPressEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CustomAltTab()
    sys.exit(app.exec())
