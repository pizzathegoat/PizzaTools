import ctypes

from src.app import LuaUploader
from src.windows_integration import enable_dpi_awareness


def main():
    enable_dpi_awareness()

    try:
        myappid = 'pizzathegoat.pizzatools.1.0'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

    app = LuaUploader()
    app.mainloop()


if __name__ == "__main__":
    main()
