"自定义日志\n\n为 `logger.verbose(...)` 方法定义自定义日志记录器类。\n\ninit_logging() 必须在其他任何调用 logging.getLogger 的模块之前被调用。\n"

import logging
from typing import Any, cast

# custom log level for `--verbose` output
# between DEBUG and INFO
VERBOSE = 15


class VerboseLogger(logging.Logger):
    "自定义日志记录器，定义 verbose（详细）日志级别\n\n    VERBOSE 介于 INFO 与 DEBUG 之间。\n    "

    def verbose(self, msg: str, *args: Any, **kwargs: Any) -> None:
        return self.log(VERBOSE, msg, *args, **kwargs)


def getLogger(name: str) -> VerboseLogger:
    "相当于 logging.getLogger，但确保返回我们的 VerboseLogger 类"
    return cast(VerboseLogger, logging.getLogger(name))


def init_logging() -> None:
    "注册我们的 VerboseLogger 与 VERBOSE 日志级别。\n\n    应在任何 getLogger() 调用之前执行，\n    即在 pip._internal.__init__ 中。\n    "
    logging.setLoggerClass(VerboseLogger)
    logging.addLevelName(VERBOSE, "VERBOSE")
