from __future__ import annotations
import faulthandler, logging, sys, threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from . import config; APP_LOG_PATH = (config.DATA_DIR) / "app.log"; CRASH_LOG_PATH = (config.DATA_DIR) / "crash.log"; _fault_file = None; _installed = False
def install_diagnostics() -> "logging.Logger":
    global _fault_file
    global _installed
    logger = logging.getLogger("snapseek")
    if _installed:
        return logger
    config.DATA_DIR.mkdir(parents=True, exist_ok=True); handler = RotatingFileHandler(APP_LOG_PATH, maxBytes=2_097_152, backupCount=2, encoding="utf-8"); handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    
    logger.setLevel(logging.INFO); logger.addHandler(handler); logger.propagate = False; previous_hook = sys.excepthook
    def exception_hook(exc_type, exc_value, exc_traceback) -> "None":
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_traceback)); previous_hook(exc_type, exc_value, exc_traceback)
    
    sys.excepthook = exception_hook
    if hasattr(threading, "excepthook"):
        previous_thread_hook = threading.excepthook
        def thread_hook(args) -> "None":
            logger.critical("Unhandled thread exception in %s", getattr(args.thread, "name", "unknown"), exc_info=(args.exc_type,
    args.exc_value,
    args.exc_traceback)); previous_thread_hook(args)
        threading.excepthook = thread_hook
    try:
        _fault_file = Path(CRASH_LOG_PATH).open("a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_fault_file, all_threads=True)
        while 1:
            _installed = True
            logger.info("Application diagnostics started")
            return logger
    except:
        pass

def install_qt_message_logging() -> "None":
    from PySide6.QtCore import qInstallMessageHandler; logger = logging.getLogger("snapseek.qt")
    def message_handler(mode, context, message: "str") -> "None":
        logger.warning("%s", message)
    
    qInstallMessageHandler(message_handler)
