import time
import tkinter as tk

from ._base import VirtualLightBase


class Light(VirtualLightBase):
    """
    仮想照明プラグインのひな型。

    新しい照明を作る場合は、このファイルをコピーして
    LIGHT_NAME、CHANNEL_COUNT、DESCRIPTION、
    process_channels()を書き換える。
    """

    # Addタブに表示される名前
    LIGHT_NAME: str = "RGB OCT"

    # 使用するDMXチャンネル数
    CHANNEL_COUNT: int = 26

    # Addタブと照明のSettingsタブに表示される説明
    DESCRIPTION: str = (
        "RGBで光る8分割された灯体です\n"
        "左上から右下にかけて順にRGBが割り当たっています\n"
        "CH1~24: Red, Green, Blue\n"
        "CH25: Master Dimmer\n"
        "CH26: Strobo\n"
    )

    MIN_STROBE_HZ = 1.0
    MAX_STROBE_HZ = 20.0

    STROBE_DUTY = 0.5

    def __init__(self) -> None:
        """
        照明固有の状態を初期化する。

        状態が不要な場合は空のままでもよい。
        """
        super().__init__()

        # CH26が0から1以上になった瞬間を
        # ストロボ周期の開始時刻にする
        self._strobe_started_at: float | None = None

        # 前回のストロボ値
        self._previous_strobe = 0

        self._last_render_state: dict[tk.Canvas, tuple[str, int, int]] = {}

    def on_create(self, canvas: tk.Canvas) -> None:
        """
        照明ウィンドウ生成時に1回だけ呼ばれる。

        固定図形や初期表示が必要な場合に使う。
        """
        canvas.configure(
            background="black"
        )

    def process_channels(
        self,
        data: list[int],
        canvas: tk.Canvas,
    ) -> None:
        """
        DMXデータを基に照明を描画する。

        data[0]: CH1 Red
        data[1]: CH2 Green
        data[2]: CH3 Blue
        """

        if len(data) < self.CHANNEL_COUNT:
            return

        colors = ["", "", "", "", "", "", "", ""]
        master = data[24]
        strobe = data[25]
        strobe_on = self.is_strobe_on(
            strobe
        )
        for i in range(8):
            colors[i] = (
                f"#{data[3*i + 0] * master // 255:02x}"
                f"{data[3*i + 1] * master // 255:02x}"
                f"{data[3*i + 2] * master // 255:02x}"
            )
            if not strobe_on:
                colors[i] = "#000000"

        

        width = max(
            1,
            canvas.winfo_width(),
        )

        height = max(
            1,
            canvas.winfo_height(),
        )

        """
        render_state = (color, width, height)

        if self._last_render_state.get(canvas) == render_state:
            return
        """

        canvas.delete("all")

        # 照明の出力色を画面全体へ表示する
        for i in range(4):
            self.create_px(canvas, colors[i], i*width/4, 0, width, height)
            self.create_px(canvas, colors[i+4], i*width/4, height/2, width, height)
        """
        canvas.create_rectangle(
            0,
            0,
            width,
            height,
            fill=color,
            outline="",
        )
        """
        """
        self._last_render_state[canvas] = render_state
        """
    def is_strobe_on(
        self,
        strobe: int,
    ) -> bool:
        """
        現在のストロボ状態を返す。

        True:
            点灯期間

        False:
            消灯期間
        """
        # CH26が0ならストロボなし
        if strobe == 0:
            self._strobe_started_at = None
            self._previous_strobe = 0
            return True

        current_time = time.monotonic()

        # ストロボ開始時、または0から1以上になったとき
        if (
            self._strobe_started_at is None
            or self._previous_strobe == 0
        ):
            self._strobe_started_at = current_time

        self._previous_strobe = strobe

        # 1～255を1～20 Hzへ変換
        frequency = (
            self.MIN_STROBE_HZ
            + (strobe - 1)
            * (
                self.MAX_STROBE_HZ
                - self.MIN_STROBE_HZ
            )
            / 254
        )

        period = 1.0 / frequency

        elapsed = (
            current_time
            - self._strobe_started_at
        )

        position = (
            elapsed % period
        ) / period

        return position < self.STROBE_DUTY

    def on_close(self) -> None:
        """
        照明ウィンドウを閉じるときに呼ばれる。

        タイマーや外部リソースを使う照明では、
        ここで終了処理を行う。
        """
        self._strobe_started_at = None
        self._previous_strobe = 0
        self._last_render_state.clear()

    @staticmethod
    def create_px(canvas, color, x1, y1, width, height):
        canvas.create_rectangle(
            x1,
            y1,
            x1 + width/4,
            y1 + height/2,
            fill=color,
            outline="",
        )