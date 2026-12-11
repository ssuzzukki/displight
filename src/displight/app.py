import ctypes
import importlib
import inspect
import pkgutil
import socket
import sys
import threading
import traceback
import tkinter as tk

from collections.abc import Callable
from dataclasses import dataclass
from tkinter import messagebox, ttk
from typing import Any

if sys.platform == "win32":
    from ctypes import wintypes

from . import fixtures
from .fixtures._base import VirtualLightBase


# ============================================================
# 基本設定
# ============================================================

ARTNET_PORT = 6454
DMX_CHANNEL_COUNT = 512
MAX_UNIVERSE = 32767

MONITOR_UPDATE_INTERVAL_MS = 200
FIXTURE_UPDATE_INTERVAL_MS = 16


# ============================================================
# ディスプレイ検出・移動補助
# ============================================================

@dataclass(frozen=True)
class DisplayInfo:
    """
    接続されているディスプレイ情報。
    """

    index: int
    device_name: str
    left: int
    top: int
    right: int
    bottom: int
    is_primary: bool

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)

    @property
    def label(self) -> str:
        primary_suffix = " (Primary)" if self.is_primary else ""
        return (
            f"Display {self.index}{primary_suffix} "
            f"({self.width}x{self.height})"
        )


def get_displays(root: tk.Misc | None = None) -> list[DisplayInfo]:
    """
    利用可能なディスプレイ一覧を返す。
    """
    displays: list[DisplayInfo] = []

    if sys.platform == "win32":
        displays = _get_windows_displays()

    if not displays:
        screen_width = root.winfo_screenwidth() if root is not None else 1920
        screen_height = root.winfo_screenheight() if root is not None else 1080
        displays = [
            DisplayInfo(
                index=1,
                device_name="Primary",
                left=0,
                top=0,
                right=max(1, screen_width),
                bottom=max(1, screen_height),
                is_primary=True,
            )
        ]

    return displays


def _get_windows_displays() -> list[DisplayInfo]:
    """
    Win32 APIで接続中のモニター一覧を取得する。
    """
    MONITORINFOF_PRIMARY = 0x00000001

    class _MONITORINFOEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32),
        ]

    user32 = ctypes.windll.user32
    raw_monitors: list[tuple[bool, int, int, int, int, str]] = []

    enum_proc = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    def _callback(
        hmonitor: Any,
        hdc: Any,
        lprect: Any,
        lparam: Any,
    ) -> int:
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            rect = info.rcMonitor
            is_primary = bool(info.dwFlags & MONITORINFOF_PRIMARY)
            raw_monitors.append(
                (
                    is_primary,
                    int(rect.left),
                    int(rect.top),
                    int(rect.right),
                    int(rect.bottom),
                    str(info.szDevice),
                )
            )
        return 1

    callback_fn = enum_proc(_callback)
    user32.EnumDisplayMonitors(None, None, callback_fn, 0)

    # Primaryを先頭にし、残りは左→右・上→下の順で並べる
    raw_monitors.sort(key=lambda item: (not item[0], item[1], item[2]))

    return [
        DisplayInfo(
            index=index,
            device_name=device_name,
            left=left,
            top=top,
            right=right,
            bottom=bottom,
            is_primary=is_primary,
        )
        for index, (is_primary, left, top, right, bottom, device_name) in enumerate(
            raw_monitors,
            start=1,
        )
    ]


def _move_window_to_position(
    window: tk.Toplevel,
    x: int,
    y: int,
) -> None:
    """
    ウィンドウを指定座標へ移動する（負の仮想画面座標にも対応）。
    """
    window.update_idletasks()

    if sys.platform == "win32":
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        try:
            hwnd = int(window.frame(), 16)
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                0,
                x,
                y,
                0,
                0,
                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
            )
            window.update_idletasks()
            return
        except Exception:
            pass

    window.geometry(f"+{x}+{y}")
    window.update_idletasks()

# ============================================================
# ダークテーマ
# ============================================================

DARK_BG = "#1e1e1e"
DARK_SURFACE = "#252526"
DARK_INPUT = "#303030"
DARK_BORDER = "#3f3f46"

DARK_FG = "#f0f0f0"
DARK_MUTED_FG = "#b8b8b8"

DARK_ACCENT = "#0e639c"
DARK_ACCENT_ACTIVE = "#1177bb"

DARK_SELECTION = "#094771"
DARK_CANVAS = "#000000"

def configure_dark_theme(root: tk.Misc) -> None:
    """
    Tkinterとttkの表示をダークモードへ固定する。
    """

    root.configure(
        background=DARK_BG
    )

    style = ttk.Style(root)

    # Windows標準テーマは背景色を無視することがあるため、
    # 色を変更しやすいclamテーマを使用する。
    style.theme_use("clam")

    style.configure(
        ".",
        background=DARK_BG,
        foreground=DARK_FG,
        fieldbackground=DARK_INPUT,
        bordercolor=DARK_BORDER,
        darkcolor=DARK_BORDER,
        lightcolor=DARK_BORDER,
        troughcolor=DARK_SURFACE,
        selectbackground=DARK_SELECTION,
        selectforeground=DARK_FG,
        font=("Segoe UI", 10),
    )

    style.configure(
        "TFrame",
        background=DARK_BG,
    )

    style.configure(
        "TLabel",
        background=DARK_BG,
        foreground=DARK_FG,
    )

    style.configure(
        "TButton",
        background=DARK_SURFACE,
        foreground=DARK_FG,
        bordercolor=DARK_BORDER,
        focuscolor=DARK_ACCENT,
        padding=(10, 5),
    )

    style.map(
        "TButton",
        background=[
            ("pressed", DARK_ACCENT),
            ("active", DARK_ACCENT_ACTIVE),
        ],
        foreground=[
            ("disabled", DARK_MUTED_FG),
            ("active", DARK_FG),
        ],
    )

    style.configure(
        "TEntry",
        fieldbackground=DARK_INPUT,
        foreground=DARK_FG,
        insertcolor=DARK_FG,
        bordercolor=DARK_BORDER,
        padding=5,
    )

    style.map(
        "TEntry",
        fieldbackground=[
            ("disabled", DARK_SURFACE),
            ("readonly", DARK_SURFACE),
        ],
        foreground=[
            ("disabled", DARK_MUTED_FG),
            ("readonly", DARK_FG),
        ],
    )

    style.configure(
        "TCombobox",
        fieldbackground=DARK_INPUT,
        background=DARK_SURFACE,
        foreground=DARK_FG,
        arrowcolor=DARK_FG,
        bordercolor=DARK_BORDER,
        padding=5,
    )

    style.map(
        "TCombobox",
        fieldbackground=[
            ("readonly", DARK_INPUT),
        ],
        background=[
            ("readonly", DARK_SURFACE),
            ("active", DARK_ACCENT_ACTIVE),
        ],
        foreground=[
            ("readonly", DARK_FG),
        ],
        selectbackground=[
            ("readonly", DARK_INPUT),
        ],
        selectforeground=[
            ("readonly", DARK_FG),
        ],
    )

    style.configure(
        "TNotebook",
        background=DARK_BG,
        bordercolor=DARK_BORDER,
        tabmargins=(2, 5, 2, 0),
    )

    style.configure(
        "TNotebook.Tab",
        background=DARK_SURFACE,
        foreground=DARK_MUTED_FG,
        padding=(14, 7),
        bordercolor=DARK_BORDER,
    )

    style.map(
        "TNotebook.Tab",
        background=[
            ("selected", DARK_ACCENT),
            ("active", DARK_INPUT),
        ],
        foreground=[
            ("selected", DARK_FG),
            ("active", DARK_FG),
        ],
    )

    style.configure(
        "Treeview",
        background=DARK_SURFACE,
        fieldbackground=DARK_SURFACE,
        foreground=DARK_FG,
        bordercolor=DARK_BORDER,
        rowheight=26,
    )

    style.map(
        "Treeview",
        background=[
            ("selected", DARK_SELECTION),
        ],
        foreground=[
            ("selected", DARK_FG),
        ],
    )

    style.configure(
        "Treeview.Heading",
        background=DARK_INPUT,
        foreground=DARK_FG,
        bordercolor=DARK_BORDER,
        relief="flat",
        padding=(6, 6),
    )

    style.map(
        "Treeview.Heading",
        background=[
            ("active", DARK_ACCENT),
        ],
        foreground=[
            ("active", DARK_FG),
        ],
    )

    style.configure(
        "Vertical.TScrollbar",
        background=DARK_SURFACE,
        troughcolor=DARK_BG,
        bordercolor=DARK_BORDER,
        arrowcolor=DARK_FG,
    )

    style.configure(
        "Horizontal.TScrollbar",
        background=DARK_SURFACE,
        troughcolor=DARK_BG,
        bordercolor=DARK_BORDER,
        arrowcolor=DARK_FG,
    )

    # Comboboxの選択候補はttk.Styleだけでは
    # 完全に制御できないため、Tkのoption databaseを使う。
    root.option_add(
        "*TCombobox*Listbox.background",
        DARK_INPUT,
    )

    root.option_add(
        "*TCombobox*Listbox.foreground",
        DARK_FG,
    )

    root.option_add(
        "*TCombobox*Listbox.selectBackground",
        DARK_SELECTION,
    )

    root.option_add(
        "*TCombobox*Listbox.selectForeground",
        DARK_FG, 
    )


# ============================================================
# DMXデータ共有
# ============================================================

class DmxState:
    """
    Art-Netから受信したDMXデータを保持する。

    サーバーと仮想照明は、このオブジェクトを直接参照する。
    TCPやJSONによる内部通信は行わない。
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._universes: dict[int, bytearray] = {}

    def update_universe(
        self,
        universe: int,
        data: bytes | bytearray,
    ) -> None:
        """
        UniverseのDMXデータを更新する。
        """

        normalized = bytearray(DMX_CHANNEL_COUNT)

        copy_length = min(
            len(data),
            DMX_CHANNEL_COUNT,
        )

        normalized[:copy_length] = data[:copy_length]

        with self._lock:
            self._universes[universe] = normalized

    def get_universe(self, universe: int) -> bytearray:
        """
        指定Universeの512チャンネルをコピーして返す。
        """

        with self._lock:
            data = self._universes.get(universe)

            if data is None:
                return bytearray(DMX_CHANNEL_COUNT)

            return data.copy()

    def get_channels(
        self,
        universe: int,
        start_address: int,
        channel_count: int,
    ) -> list[int]:
        """
        指定した開始アドレスから必要なチャンネルを取得する。

        start_addressはDMXと同じ1始まり。
        """

        if not 1 <= start_address <= DMX_CHANNEL_COUNT:
            raise ValueError(
                "start_addressは1～"
                f"{DMX_CHANNEL_COUNT}で指定してください。"
            )

        if channel_count < 0:
            raise ValueError(
                "channel_countは0以上で指定してください。"
            )

        data = self.get_universe(universe)

        first_index = start_address - 1
        last_index = min(
            DMX_CHANNEL_COUNT,
            first_index + channel_count,
        )

        return list(data[first_index:last_index])


# ============================================================
# Art-Net受信
# ============================================================

class ArtNetReceiver(threading.Thread):
    """
    UDP 6454番ポートでArtDMXパケットを受信する。
    """

    daemon = True

    def __init__(
        self,
        dmx_state: DmxState,
        status_callback: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()

        self.dmx_state = dmx_state
        self.status_callback = status_callback

        self._stop_event = threading.Event()
        self._socket_lock = threading.Lock()
        self.running = False
        self.socket: socket.socket | None = None

    def report_status(self, text: str) -> None:
        if self.status_callback is not None:
            self.status_callback(text)

    def run(self) -> None:
        if self._stop_event.is_set():
            return

        self.running = True

        try:
            sock = socket.socket(
                socket.AF_INET,
                socket.SOCK_DGRAM,
            )

            with self._socket_lock:
                if self._stop_event.is_set():
                    sock.close()
                    return

                self.socket = sock

            sock.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_REUSEADDR,
                1,
            )

            sock.bind(
                ("0.0.0.0", ARTNET_PORT)
            )

            sock.settimeout(0.5)

            self.report_status(
                f"Art-Net受信中: UDP {ARTNET_PORT}"
            )

            while not self._stop_event.is_set():
                try:
                    packet, source = sock.recvfrom(2048)

                except socket.timeout:
                    continue

                except OSError:
                    break

                self.process_packet(
                    packet,
                    source,
                )

        except OSError as error:
            if not self._stop_event.is_set():
                self.report_status(
                    f"Art-Net受信エラー: {error}"
                )

        finally:
            self.running = False
            self.close_socket()

    def process_packet(
        self,
        packet: bytes,
        source: tuple[str, int],
    ) -> None:
        """
        ArtDMXパケットを解析してDmxStateへ渡す。
        """

        if len(packet) < 18:
            return

        if packet[:8] != b"Art-Net\x00":
            return

        opcode = (
            packet[8]
            | packet[9] << 8
        )

        # ArtDMXのOpCodeは0x5000。
        if opcode != 0x5000:
            return

        sub_uni = packet[14]
        net = packet[15] & 0x7F

        # Art-Net Port-Address。
        universe = (
            net << 8
        ) | sub_uni

        data_length = (
            packet[16] << 8
        ) | packet[17]

        if data_length == 0:
            return

        data_length = min(
            data_length,
            DMX_CHANNEL_COUNT,
        )

        if len(packet) < 18 + data_length:
            return

        dmx_data = packet[
            18:18 + data_length
        ]

        self.dmx_state.update_universe(
            universe,
            dmx_data,
        )

    def stop(self) -> None:
        self._stop_event.set()
        self.running = False
        self.close_socket()

    def close_socket(self) -> None:
        with self._socket_lock:
            sock = self.socket
            self.socket = None

        if sock is None:
            return

        try:
            sock.close()

        except OSError:
            pass


# ============================================================
# プラグイン情報
# ============================================================

@dataclass
class FixturePlugin:
    """
    読み込んだ照明プラグインの情報。
    """

    name: str
    fixture_class: type[VirtualLightBase]
    module_name: str
    channel_count: int
    description: str


# ============================================================
# プラグイン読み込み
# ============================================================

class FixtureLoader:
    """
    fixturesパッケージから照明プラグインを検索する。

    _base.pyや__init__.pyなど、名前が_で始まるものは
    照明として読み込まない。
    """

    def __init__(self) -> None:
        self.plugins: dict[str, FixturePlugin] = {}
        self.errors: list[dict[str, str]] = []

    def discover(self) -> dict[str, FixturePlugin]:
        """
        fixtures内の照明を検索して登録する。
        """

        self.plugins.clear()
        self.errors.clear()

        prefix = fixtures.__name__ + "."

        for module_information in pkgutil.iter_modules(
            fixtures.__path__,
            prefix,
        ):
            module_name = module_information.name
            short_name = module_name.rsplit(".", 1)[-1]

            # _base.pyなどを除外する。
            if short_name.startswith("_"):
                continue

            try:
                module = importlib.import_module(
                    module_name
                )

                # すでに読み込まれている場合も、
                # Reloadボタンで変更内容を反映させる。
                module = importlib.reload(module)

                self.register_module(
                    module,
                    module_name,
                )

            except Exception:
                self.errors.append(
                    {
                        "module": module_name,
                        "error": traceback.format_exc(),
                    }
                )

        return self.plugins

    def register_module(
        self,
        module: Any,
        module_name: str,
    ) -> None:
        """
        モジュールに定義されたLightクラスを検証する。
        """

        fixture_class = getattr(
            module,
            "Light",
            None,
        )

        if fixture_class is None:
            raise RuntimeError(
                "Lightクラスが定義されていません。"
            )

        if not inspect.isclass(fixture_class):
            raise RuntimeError(
                "Lightはクラスである必要があります。"
            )

        if not issubclass(
            fixture_class,
            VirtualLightBase,
        ):
            raise RuntimeError(
                "LightクラスはVirtualLightBaseを"
                "継承する必要があります。"
            )

        if fixture_class is VirtualLightBase:
            raise RuntimeError(
                "VirtualLightBase自体は登録できません。"
            )

        fixture_name = str(
            fixture_class.LIGHT_NAME
        ).strip()

        channel_count = int(
            fixture_class.CHANNEL_COUNT
        )

        description = str(
            getattr(
                fixture_class,
                "DESCRIPTION",
                "",
            )
        ).strip()

        if not fixture_name:
            raise RuntimeError(
                "LIGHT_NAMEが空です。"
            )

        if not 1 <= channel_count <= DMX_CHANNEL_COUNT:
            raise RuntimeError(
                "CHANNEL_COUNTは1～512で"
                "指定してください。"
            )

        if fixture_name in self.plugins:
            existing = self.plugins[fixture_name]

            raise RuntimeError(
                "LIGHT_NAMEが重複しています。\n"
                f"名前: {fixture_name}\n"
                f"既存: {existing.module_name}\n"
                f"重複: {module_name}"
            )

        self.plugins[fixture_name] = FixturePlugin(
            name=fixture_name,
            fixture_class=fixture_class,
            module_name=module_name,
            channel_count=channel_count,
            description=description,
        )


# ============================================================
# 仮想照明ウィンドウ
# ============================================================

class FixtureWindow:
    """
    1台分の仮想照明ウィンドウ。
    """

    def __init__(
        self,
        application: "DisplightApplication",
        plugin: FixturePlugin,
        universe: int,
        address: int,
        fixture_id: int,
    ) -> None:
        self.application = application
        self.dmx_state = application.dmx_state

        self.plugin = plugin
        self.fixture_id = fixture_id

        self.universe = universe
        self.address = address

        self.running = True
        self.fullscreen = False
        self.fullscreen_display_name = ""
        self.error_reported = False

        # 照明プラグインのインスタンス。
        self.fixture = plugin.fixture_class()

        self.window = tk.Toplevel(
            application.root
        )

        self.window.configure(
            background=DARK_BG
        )

        self.window.title(
            f"{plugin.name} #{fixture_id}"
        )

        self.window.geometry("800x600")
        self.window.minsize(320, 240)

        self.window.protocol(
            "WM_DELETE_WINDOW",
            self.close,
        )

        self.window.bind(
            "<F11>",
            self.enter_fullscreen,
        )

        self.window.bind(
            "<Escape>",
            self.exit_fullscreen,
        )

        self.create_widgets()

        # プラグインの初期化処理。
        self.fixture.on_create(
            self.preview_canvas
        )

        self.refresh_fixture()

    def create_widgets(self) -> None:
        self.notebook = ttk.Notebook(
            self.window
        )

        self.notebook.pack(
            fill="both",
            expand=True,
        )

        self.fixture_tab = ttk.Frame(
            self.notebook
        )

        self.settings_tab = ttk.Frame(
            self.notebook
        )

        self.notebook.add(
            self.fixture_tab,
            text="Light",
        )

        self.notebook.add(
            self.settings_tab,
            text="Settings",
        )

        self.preview_canvas = tk.Canvas(
            self.fixture_tab,
            background=DARK_CANVAS,
            highlightthickness=0,
            borderwidth=0,
        )

        self.preview_canvas.pack(
            fill="both",
            expand=True,
        )

        self.create_settings_tab()

        self.fullscreen_canvas = tk.Canvas(
            self.window,
            background=DARK_CANVAS,
            highlightthickness=0,
            borderwidth=0,
        )

    def create_settings_tab(self) -> None:
        form = ttk.Frame(
            self.settings_tab,
            padding=20,
        )

        form.pack(
            anchor="nw"
        )

        ttk.Label(
            form,
            text="Light type",
        ).grid(
            row=0,
            column=0,
            sticky="w",
            pady=5,
        )

        ttk.Label(
            form,
            text=self.plugin.name,
        ).grid(
            row=0,
            column=1,
            sticky="w",
            padx=10,
            pady=5,
        )

        ttk.Label(
            form,
            text="Universe",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=5,
        )

        self.universe_variable = tk.StringVar(
            value=str(self.universe)
        )

        ttk.Entry(
            form,
            textvariable=self.universe_variable,
            width=15,
        ).grid(
            row=1,
            column=1,
            sticky="w",
            padx=10,
            pady=5,
        )

        ttk.Label(
            form,
            text="Start address",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=5,
        )

        self.address_variable = tk.StringVar(
            value=str(self.address)
        )

        ttk.Entry(
            form,
            textvariable=self.address_variable,
            width=15,
        ).grid(
            row=2,
            column=1,
            sticky="w",
            padx=10,
            pady=5,
        )

        ttk.Label(
            form,
            text="Channels",
        ).grid(
            row=3,
            column=0,
            sticky="w",
            pady=5,
        )

        ttk.Label(
            form,
            text=str(
                self.plugin.channel_count
            ),
        ).grid(
            row=3,
            column=1,
            sticky="w",
            padx=10,
            pady=5,
        )

        ttk.Button(
            form,
            text="Apply",
            command=self.apply_settings,
        ).grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(15, 5),
        )

        if self.plugin.description:
            ttk.Label(
                form,
                text=self.plugin.description,
                wraplength=500,
                justify="left",
            ).grid(
                row=5,
                column=0,
                columnspan=2,
                sticky="w",
                pady=(15, 5),
            )

        ttk.Label(
            form,
            text=(
                "F11: フルスクリーン\n"
                "Esc: フルスクリーン解除"
            ),
        ).grid(
            row=6,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(15, 5),
        )

    def apply_settings(self) -> None:
        validated = self.application.parse_and_validate_dmx_settings(
            self.universe_variable.get(),
            self.address_variable.get(),
            self.plugin.channel_count,
            self.window,
        )

        if validated is None:
            return

        universe, address = validated

        self.universe = universe
        self.address = address
        self.error_reported = False

        self.application.refresh_fixture_list()
        self.application.set_status(
            f"{self.plugin.name} #{self.fixture_id} の設定を更新しました "
            f"(Universe: {universe}, Address: {address})"
        )

    def refresh_fixture(self) -> None:
        if not self.running:
            return

        try:
            if not self.window.winfo_exists():
                return

            dmx_data = self.dmx_state.get_channels(
                self.universe,
                self.address,
                self.plugin.channel_count,
            )

            self.fixture.process_channels(
                dmx_data,
                self.preview_canvas,
            )

            if self.fullscreen:
                self.fixture.process_channels(
                    dmx_data,
                    self.fullscreen_canvas,
                )

            self.error_reported = False

        except tk.TclError:
            return

        except Exception as error:
            if not self.error_reported:
                self.application.set_status(
                    f"{self.plugin.name}の描画エラー: "
                    f"{error}"
                )

                self.error_reported = True

        try:
            self.window.after(
                FIXTURE_UPDATE_INTERVAL_MS,
                self.refresh_fixture,
            )

        except tk.TclError:
            pass

    def enter_fullscreen(
        self,
        event: tk.Event | None = None,
        display_name: str = "",
    ) -> None:
        if self.fullscreen:
            return

        self.fullscreen = True
        self.fullscreen_display_name = display_name
        self.notebook.pack_forget()

        self.fullscreen_canvas.pack(
            fill="both",
            expand=True,
        )

        self.window.attributes(
            "-fullscreen",
            True,
        )
        self.window.lift()
        self.application.refresh_fixture_list()

    def enter_fullscreen_on_display(
        self,
        display: DisplayInfo,
    ) -> None:
        """
        指定ディスプレイへウィンドウを移動してから全画面表示にする。
        """
        self.window.deiconify()

        if self.fullscreen:
            self.exit_fullscreen()

        self.window.update_idletasks()
        window_width = max(320, self.window.winfo_width())
        window_height = max(240, self.window.winfo_height())

        target_x = display.left + max(0, (display.width - window_width) // 2)
        target_y = display.top + max(0, (display.height - window_height) // 2)

        _move_window_to_position(self.window, target_x, target_y)
        self.enter_fullscreen(display_name=f"Display {display.index}")

    def exit_fullscreen(
        self,
        event: tk.Event | None = None,
    ) -> None:
        if not self.fullscreen:
            return

        self.fullscreen = False
        self.fullscreen_display_name = ""

        self.window.attributes(
            "-fullscreen",
            False,
        )

        self.fullscreen_canvas.pack_forget()

        self.notebook.pack(
            fill="both",
            expand=True,
        )
        self.application.refresh_fixture_list()

    def focus(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def close(self) -> None:
        if not self.running:
            return

        self.running = False

        try:
            self.fixture.on_close()

        except Exception:
            pass

        self.application.remove_fixture(
            self
        )

        try:
            self.window.destroy()

        except tk.TclError:
            pass


# ============================================================
# メインアプリケーション
# ============================================================

class DisplightApplication:
    def __init__(self) -> None:
        self.root = tk.Tk()

        configure_dark_theme(
            self.root
        )

        self.root.title(
            "Displight"
        )

        self.root.geometry(
            "950x650"
        )

        self.root.minsize(
            700,
            500,
        )

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.close,
        )

        self.dmx_state = DmxState()

        self.fixture_loader = FixtureLoader()
        self.plugins: dict[str, FixturePlugin] = {}

        self.open_fixtures: list[FixtureWindow] = []
        self.next_fixture_id = 1
        self._displays: list[DisplayInfo] = []
        self._last_monitor_render: tuple[int, str] | None = None

        self.status_variable = tk.StringVar(
            value="起動中..."
        )

        self.create_widgets()
        self.refresh_displays()
        self.reload_plugins()

        self.artnet_receiver = ArtNetReceiver(
            self.dmx_state,
            self.set_status_threadsafe,
        )

        self.artnet_receiver.start()

        self.refresh_monitor()

    def create_widgets(self) -> None:
        self.notebook = ttk.Notebook(
            self.root
        )

        self.notebook.pack(
            fill="both",
            expand=True,
        )

        self.fixtures_tab = ttk.Frame(
            self.notebook
        )

        self.monitor_tab = ttk.Frame(
            self.notebook
        )

        self.add_tab = ttk.Frame(
            self.notebook
        )

        self.notebook.add(
            self.fixtures_tab,
            text="Fixtures",
        )

        self.notebook.add(
            self.monitor_tab,
            text="Monitor",
        )

        self.notebook.add(
            self.add_tab,
            text="Add",
        )

        self.create_fixtures_tab()
        self.create_monitor_tab()
        self.create_add_tab()

        self.notebook.bind(
            "<<NotebookTabChanged>>",
            self.on_tab_changed,
        )

        ttk.Label(
            self.root,
            textvariable=self.status_variable,
            anchor="w",
        ).pack(
            fill="x",
            padx=8,
            pady=4,
        )

    def create_fixtures_tab(self):
        columns = (
            "id",
            "type",
            "universe",
            "address",
            "channels",
            "screen",
        )

        self.fixture_tree = ttk.Treeview(
            self.fixtures_tab,
            columns=columns,
            show="headings",
        )

        headings = {
            "id": "ID",
            "type": "Type",
            "universe": "Universe",
            "address": "Address",
            "channels": "Channels",
            "screen": "Screen",
        }

        widths = {
            "id": 60,
            "type": 210,
            "universe": 90,
            "address": 90,
            "channels": 90,
            "screen": 170,
        }

        for column in columns:
            self.fixture_tree.heading(
                column,
                text=headings[column],
            )

            self.fixture_tree.column(
                column,
                width=widths[column],
                anchor="center",
            )

        self.fixture_tree.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=(10, 5),
        )

        self.fixture_tree.bind(
            "<Double-1>",
            lambda event: (
                self.open_selected_fixture()
            ),
        )

        button_frame = ttk.Frame(
            self.fixtures_tab
        )

        button_frame.pack(
            fill="x",
            padx=10,
            pady=(5, 4),
        )

        ttk.Button(
            button_frame,
            text="Open",
            command=self.open_selected_fixture,
        ).pack(
            side="left",
            padx=(0, 5),
        )

        ttk.Button(
            button_frame,
            text="Remove",
            command=self.remove_selected_fixture,
        ).pack(
            side="left",
        )

        display_frame = ttk.Frame(
            self.fixtures_tab
        )

        display_frame.pack(
            fill="x",
            padx=10,
            pady=(4, 10),
        )

        ttk.Label(
            display_frame,
            text="Display",
        ).pack(
            side="left",
            padx=(0, 6),
        )

        self.display_variable = tk.StringVar()

        self.display_combobox = ttk.Combobox(
            display_frame,
            textvariable=self.display_variable,
            state="readonly",
            width=30,
        )

        self.display_combobox.pack(
            side="left",
            padx=(0, 6),
        )

        ttk.Button(
            display_frame,
            text="Refresh",
            command=self.refresh_displays,
        ).pack(
            side="left",
            padx=(0, 8),
        )

        ttk.Button(
            display_frame,
            text="Fullscreen",
            command=self.fullscreen_selected_fixture,
        ).pack(
            side="left",
            padx=(0, 5),
        )

        ttk.Button(
            display_frame,
            text="Exit Fullscreen",
            command=self.exit_fullscreen_selected_fixture,
        ).pack(
            side="left",
        )

    def create_monitor_tab(self):
        control_frame = ttk.Frame(
            self.monitor_tab
        )

        control_frame.pack(
            fill="x",
            padx=10,
            pady=10,
        )

        ttk.Label(
            control_frame,
            text="Universe",
        ).pack(
            side="left"
        )

        self.monitor_universe_variable = (
            tk.StringVar(value="0")
        )

        ttk.Entry(
            control_frame,
            textvariable=(
                self.monitor_universe_variable
            ),
            width=12,
        ).pack(
            side="left",
            padx=8,
        )

        self.monitor_text = tk.Text(
            self.monitor_tab,
            font=("Consolas", 10),
            wrap="none",
            state="disabled",
            background=DARK_SURFACE,
            foreground=DARK_FG,
            insertbackground=DARK_FG,
            selectbackground=DARK_SELECTION,
            selectforeground=DARK_FG,
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=DARK_BORDER,
            highlightcolor=DARK_ACCENT,
        )

        self.monitor_text.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=(0, 10),
        )

    def create_add_tab(self):
        add_frame = ttk.Frame(
            self.add_tab,
            padding=24,
        )

        add_frame.pack(
            anchor="nw"
        )

        ttk.Label(
            add_frame,
            text="Virtual light type",
        ).grid(
            row=0,
            column=0,
            sticky="w",
            pady=6,
        )

        self.fixture_type_variable = (
            tk.StringVar()
        )

        self.fixture_type_combobox = ttk.Combobox(
            add_frame,
            textvariable=(
                self.fixture_type_variable
            ),
            state="readonly",
            width=32,
        )

        self.fixture_type_combobox.grid(
            row=0,
            column=1,
            sticky="w",
            padx=12,
            pady=6,
        )

        self.fixture_type_combobox.bind(
            "<<ComboboxSelected>>",
            self.update_plugin_description,
        )

        ttk.Label(
            add_frame,
            text="Universe",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            pady=6,
        )

        self.add_universe_variable = (
            tk.StringVar(value="0")
        )

        ttk.Entry(
            add_frame,
            textvariable=(
                self.add_universe_variable
            ),
            width=12,
        ).grid(
            row=1,
            column=1,
            sticky="w",
            padx=12,
            pady=6,
        )

        ttk.Label(
            add_frame,
            text="Start address",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=6,
        )

        self.add_address_variable = (
            tk.StringVar(value="1")
        )

        ttk.Entry(
            add_frame,
            textvariable=(
                self.add_address_variable
            ),
            width=12,
        ).grid(
            row=2,
            column=1,
            sticky="w",
            padx=12,
            pady=6,
        )

        ttk.Button(
            add_frame,
            text="Add virtual light",
            command=self.add_fixture,
        ).grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(18, 5),
        )

        ttk.Button(
            add_frame,
            text="Reload plugins",
            command=self.reload_plugins,
        ).grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="w",
            pady=5,
        )

        self.plugin_description_variable = (
            tk.StringVar()
        )

        ttk.Label(
            add_frame,
            textvariable=(
                self.plugin_description_variable
            ),
            wraplength=550,
            justify="left",
        ).grid(
            row=5,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(15, 5),
        )

    def reload_plugins(self) -> None:
        """
        fixturesフォルダから照明を再検索する。
        """

        self.plugins = (
            self.fixture_loader.discover()
        )

        names = sorted(
            self.plugins.keys()
        )

        self.fixture_type_combobox[
            "values"
        ] = names

        current = (
            self.fixture_type_variable.get()
        )

        if current not in self.plugins:
            if names:
                self.fixture_type_variable.set(
                    names[0]
                )

            else:
                self.fixture_type_variable.set(
                    ""
                )

        self.update_plugin_description()

        error_count = len(
            self.fixture_loader.errors
        )

        open_notice = (
            "（既に開いている照明には反映されません）"
            if self.open_fixtures
            else ""
        )

        if error_count:
            self.set_status(
                f"{len(names)}個の照明を読み込み、"
                f"{error_count}個でエラーが発生しました。"
                f"{open_notice}"
            )

            self.show_plugin_errors()

        else:
            self.set_status(
                f"{len(names)}個の照明を"
                f"読み込みました。{open_notice}"
            )

    def show_plugin_errors(self):
        error_messages = []

        for information in self.fixture_loader.errors:
            error_messages.append(
                f"モジュール: "
                f"{information['module']}\n\n"
                f"{information['error']}"
            )

        messagebox.showwarning(
            "Plugin loading error",
            "\n\n".join(error_messages),
            parent=self.root,
        )

    def update_plugin_description(
        self,
        event=None,
    ):
        name = (
            self.fixture_type_variable.get()
        )

        plugin = self.plugins.get(name)

        if plugin is None:
            self.plugin_description_variable.set(
                "利用可能な照明プラグインが"
                "ありません。"
            )

            return

        description = (
            plugin.description
            if plugin.description
            else "説明はありません。"
        )

        self.plugin_description_variable.set(
            f"Channels: {plugin.channel_count}\n"
            f"Module: {plugin.module_name}\n"
            f"{description}"
        )

    def add_fixture(self) -> None:
        fixture_name = (
            self.fixture_type_variable.get()
        )

        plugin = self.plugins.get(
            fixture_name
        )

        if plugin is None:
            messagebox.showerror(
                "追加エラー",
                "照明を選択してください。",
                parent=self.root,
            )

            return

        validated = self.parse_and_validate_dmx_settings(
            self.add_universe_variable.get(),
            self.add_address_variable.get(),
            plugin.channel_count,
            self.root,
        )

        if validated is None:
            return

        universe, address = validated

        try:
            fixture_window = FixtureWindow(
                application=self,
                plugin=plugin,
                universe=universe,
                address=address,
                fixture_id=self.next_fixture_id,
            )

        except Exception as error:
            messagebox.showerror(
                "照明生成エラー",
                f"{error}\n\n"
                f"{traceback.format_exc()}",
                parent=self.root,
            )

            return

        self.next_fixture_id += 1

        self.open_fixtures.append(
            fixture_window
        )

        self.refresh_fixture_list()

    def parse_and_validate_dmx_settings(
        self,
        universe_text: str,
        address_text: str,
        channel_count: int,
        parent: tk.Misc,
    ) -> tuple[int, int] | None:
        try:
            universe = int(universe_text.strip())
            address = int(address_text.strip())

        except ValueError:
            messagebox.showerror(
                "入力エラー",
                "UniverseとStart addressは"
                "整数で指定してください。",
                parent=parent,
            )

            return None

        if not 0 <= universe <= MAX_UNIVERSE:
            messagebox.showerror(
                "入力エラー",
                f"Universeは0～{MAX_UNIVERSE}で"
                "指定してください。",
                parent=parent,
            )

            return None

        if not self.validate_address(
            address,
            channel_count,
            parent,
        ):
            return None

        return universe, address

    def validate_address(
        self,
        address: int,
        channel_count: int,
        parent: tk.Misc,
    ) -> bool:
        if not 1 <= address <= DMX_CHANNEL_COUNT:
            messagebox.showerror(
                "入力エラー",
                "Start addressは1～512で"
                "指定してください。",
                parent=parent,
            )

            return False

        last_address = (
            address
            + channel_count
            - 1
        )

        if last_address > DMX_CHANNEL_COUNT:
            messagebox.showerror(
                "入力エラー",
                f"この照明は{channel_count}チャンネル"
                "使用します。\n"
                f"最終アドレスが{last_address}になるため、"
                "512を超えています。",
                parent=parent,
            )

            return False

        return True

    def refresh_fixture_list(self) -> None:
        selected_ids = self.fixture_tree.selection()

        for item in self.fixture_tree.get_children():
            self.fixture_tree.delete(item)

        for fixture_window in self.open_fixtures:
            if fixture_window.fullscreen:
                if fixture_window.fullscreen_display_name:
                    screen_text = (
                        f"Fullscreen ({fixture_window.fullscreen_display_name})"
                    )
                else:
                    screen_text = "Fullscreen"
            else:
                screen_text = "Window"

            self.fixture_tree.insert(
                "",
                "end",
                iid=str(
                    fixture_window.fixture_id
                ),
                values=(
                    fixture_window.fixture_id,
                    fixture_window.plugin.name,
                    fixture_window.universe,
                    fixture_window.address,
                    fixture_window.plugin.channel_count,
                    screen_text,
                ),
            )

        restorable_ids = [
            item_id
            for item_id in selected_ids
            if self.fixture_tree.exists(item_id)
        ]
        if restorable_ids:
            self.fixture_tree.selection_set(restorable_ids)

    def on_tab_changed(self, event: tk.Event | None = None) -> None:
        if self.notebook.select() == str(self.fixtures_tab):
            self.refresh_displays()

    def refresh_displays(self) -> None:
        self._displays = get_displays(self.root)
        labels = [display.label for display in self._displays]
        self.display_combobox["values"] = labels

        current = self.display_variable.get()
        if current not in labels:
            self.display_variable.set(labels[0] if labels else "")

    def get_selected_display(self) -> DisplayInfo | None:
        if not self._displays:
            self.refresh_displays()

        selected_label = self.display_variable.get()
        for display in self._displays:
            if display.label == selected_label:
                return display

        return self._displays[0] if self._displays else None

    def get_selected_fixture(self) -> FixtureWindow | None:
        selection = (
            self.fixture_tree.selection()
        )

        if not selection:
            return None

        fixture_id = int(
            selection[0]
        )

        for fixture_window in self.open_fixtures:
            if fixture_window.fixture_id == fixture_id:
                return fixture_window

        return None

    def open_selected_fixture(self) -> None:
        fixture_window = (
            self.get_selected_fixture()
        )

        if fixture_window is not None:
            fixture_window.focus()

    def fullscreen_selected_fixture(self) -> None:
        fixture_window = self.get_selected_fixture()
        if fixture_window is None:
            messagebox.showinfo(
                "未選択",
                "Fixtures一覧から灯体を選択してください。",
                parent=self.root,
            )
            return

        self.refresh_displays()
        display = self.get_selected_display()
        if display is None:
            messagebox.showerror(
                "ディスプレイエラー",
                "利用可能なディスプレイが見つかりません。",
                parent=self.root,
            )
            return

        fixture_window.enter_fullscreen_on_display(display)
        self.set_status(
            f"{fixture_window.plugin.name} #{fixture_window.fixture_id} を "
            f"{display.label} で全画面表示にしました。"
        )

    def exit_fullscreen_selected_fixture(self) -> None:
        fixture_window = self.get_selected_fixture()
        if fixture_window is None:
            messagebox.showinfo(
                "未選択",
                "Fixtures一覧から灯体を選択してください。",
                parent=self.root,
            )
            return

        fixture_window.exit_fullscreen()
        self.set_status(
            f"{fixture_window.plugin.name} #{fixture_window.fixture_id} の"
            "全画面表示を解除しました。"
        )

    def remove_selected_fixture(self) -> None:
        fixture_window = (
            self.get_selected_fixture()
        )

        if fixture_window is not None:
            fixture_window.close()

    def remove_fixture(
        self,
        fixture_window,
    ):
        if fixture_window in self.open_fixtures:
            self.open_fixtures.remove(
                fixture_window
            )

        if self.root.winfo_exists():
            self.refresh_fixture_list()

    def refresh_monitor(self) -> None:
        if self.notebook.select() == str(self.monitor_tab):
            try:
                universe = int(
                    self.monitor_universe_variable.get()
                )

            except ValueError:
                universe = 0

            universe = max(
                0,
                min(MAX_UNIVERSE, universe),
            )

            dmx_data = (
                self.dmx_state.get_universe(
                    universe
                )
            )

            lines = []

            for offset in range(
                0,
                DMX_CHANNEL_COUNT,
                16,
            ):
                values = " ".join(
                    f"{value:03d}"
                    for value in dmx_data[
                        offset:offset + 16
                    ]
                )

                lines.append(
                    f"{offset + 1:03d}: {values}"
                )

            content = "\n".join(lines)
            render_key = (universe, content)

            if render_key != self._last_monitor_render:
                y_top = self.monitor_text.yview()[0]
                self.monitor_text.configure(state="normal")
                self.monitor_text.delete(
                    "1.0",
                    "end",
                )
                self.monitor_text.insert(
                    "1.0",
                    content,
                )
                self.monitor_text.yview_moveto(y_top)
                self.monitor_text.configure(state="disabled")
                self._last_monitor_render = render_key

        self.root.after(
            MONITOR_UPDATE_INTERVAL_MS,
            self.refresh_monitor,
        )

    def set_status(
        self,
        text: str,
    ) -> None:
        self.status_variable.set(
            text
        )

    def set_status_threadsafe(
        self,
        text: str,
    ) -> None:
        try:
            self.root.after(
                0,
                self.set_status,
                text,
            )

        except (RuntimeError, tk.TclError):
            pass

    def close(self) -> None:
        self.artnet_receiver.stop()

        for fixture_window in list(
            self.open_fixtures
        ):
            fixture_window.running = False

            try:
                fixture_window.fixture.on_close()

            except Exception:
                pass

            try:
                fixture_window.window.destroy()

            except tk.TclError:
                pass

        self.open_fixtures.clear()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


# ============================================================
# 起動関数
# ============================================================

def main() -> None:
    application = DisplightApplication()
    application.run()


if __name__ == "__main__":
    main()