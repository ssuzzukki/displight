from ._base import VirtualLightBase


class Light(VirtualLightBase):
    """
    仮想照明プラグインのひな型。

    新しい照明を作る場合は、このファイルをコピーして
    LIGHT_NAME、CHANNEL_COUNT、DESCRIPTION、
    process_channels()を書き換える。
    """

    # Addタブに表示される名前
    LIGHT_NAME = "RGB Template"

    # 使用するDMXチャンネル数
    CHANNEL_COUNT = 3

    # Addタブと照明のSettingsタブに表示される説明
    DESCRIPTION = (
        "仮想照明プラグインのひな型です。\n"
        "CH1: Red\n"
        "CH2: Green\n"
        "CH3: Blue"
    )

    def __init__(self):
        """
        照明固有の状態を初期化する。

        状態が不要な場合は空のままでもよい。
        """
        super().__init__()

        self.last_color = None

    def on_create(self, canvas):
        """
        照明ウィンドウ生成時に1回だけ呼ばれる。

        固定図形や初期表示が必要な場合に使う。
        """
        canvas.configure(
            background="black"
        )

    def process_channels(
        self,
        data,
        canvas,
    ):
        """
        DMXデータを基に照明を描画する。

        data[0]: CH1 Red
        data[1]: CH2 Green
        data[2]: CH3 Blue
        """

        if len(data) < self.CHANNEL_COUNT:
            return

        red = data[0]
        green = data[1]
        blue = data[2]

        color = (
            f"#{red:02x}"
            f"{green:02x}"
            f"{blue:02x}"
        )

        width = max(
            1,
            canvas.winfo_width(),
        )

        height = max(
            1,
            canvas.winfo_height(),
        )

        canvas.delete("all")

        # 照明の出力色を画面全体へ表示する
        canvas.create_rectangle(
            0,
            0,
            width,
            height,
            fill=color,
            outline="",
        )

        self.last_color = color


    def on_close(self):
        """
        照明ウィンドウを閉じるときに呼ばれる。

        タイマーや外部リソースを使う照明では、
        ここで終了処理を行う。
        """
        self.last_color = None