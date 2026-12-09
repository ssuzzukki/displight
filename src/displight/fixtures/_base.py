import tkinter as tk


class VirtualLightBase:
    """
    すべての仮想照明プラグインが継承する基底クラス。
    """

    LIGHT_NAME: str = "Unnamed Virtual Light"
    CHANNEL_COUNT: int = 1
    DESCRIPTION: str = ""

    def __init__(self) -> None:
        """
        照明固有の状態を初期化する。
        必要に応じて照明プラグイン側で上書きする。
        """
        pass

    def on_create(self, canvas: tk.Canvas) -> None:
        """
        照明ウィンドウ生成時に1回だけ呼ばれる。
        固定図形や状態の初期化に使用できる。
        """
        pass

    def process_channels(
        self,
        data: list[int],
        canvas: tk.Canvas,
    ) -> None:
        """
        DMXデータを基にcanvasへ描画する。

        data:
            開始アドレスからCHANNEL_COUNT個分のDMX値。
            各値は0～255。

        canvas:
            tkinter.Canvas。
        """
        raise NotImplementedError(
            "照明プラグインにprocess_channels()を実装してください。"
        )

    def on_close(self) -> None:
        """
        照明ウィンドウを閉じるときに呼ばれる。
        """
        pass