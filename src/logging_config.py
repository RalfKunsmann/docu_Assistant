#logging_config.py

import os
from datetime import datetime
import logging
import logging.config
from typing import Any, Dict, TextIO, cast

from general import application, organisation

if os.name == "nt":
    log_path: str = os.path.join(os.path.expandvars(u'%UserProfile%'), 'AppData', 'Local', application, 'Logs')
else:
    log_path: str = os.path.expanduser(os.path.join('~', '.local', 'share', organisation, application, 'logs'))

log_file: str = os.path.join(log_path, f'{datetime.now().strftime("%Y%m%d %H%M%S")}%Type%.log')

info_log_file: str = log_file.replace('%Type%', 'Info')
debug_log_file: str = log_file.replace('%Type%', 'Debug')
other_log_file: str = log_file.replace('%Type%', 'Other')

LOGGING_CONFIG: Dict[str, Any] = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
        'info_file': {
            'class': 'logging.FileHandler',
            'filename': info_log_file,
            'level': 'INFO',
            'formatter': 'standard',
        },
        'debug_file': {
            'class': 'logging.FileHandler',
            'filename': debug_log_file,
            'level': 'DEBUG',
            'formatter': 'standard',
        },
        'other_file': {
            'class': 'logging.FileHandler',
            'filename': other_log_file,
            'level': 'WARNING',
            'formatter': 'standard',
        }
    },
    'loggers': {
        '': {
            'handlers': ['console', 'info_file', 'other_file', 'debug_file'],
            'level': 'DEBUG',
            'propagate': True
        }
    }
}

def log_blank_line() -> None:
    logger = logging.getLogger()
    for handler in logger.handlers:
        if isinstance(handler, logging.StreamHandler):
            stream = cast(TextIO, handler.stream) # type: ignore[assignment]
            stream.write("\n")
            stream.flush()
            
# Logging-Konfiguration laden
def initialize():
    if not os.path.exists(log_path):
        os.makedirs(log_path)
    logging.config.dictConfig(LOGGING_CONFIG)