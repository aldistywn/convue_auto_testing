"""
Structured logging configuration for AI Agent and test case generation.

Provides configurable logging with:
- Console output for user-visible messages
- File output for detailed logs
- Different log levels (DEBUG, INFO, WARNING, ERROR)
- Structured formatting with timestamps
"""

import logging
import sys
from pathlib import Path
from typing import Optional
from datetime import datetime


class AgentFormatter(logging.Formatter):
    """Custom formatter for agent logs with colored output"""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record):
        """Format log record with color and level"""
        level_color = self.COLORS.get(record.levelname, '')
        reset = self.COLORS['RESET']
        
        # Format: [LEVEL] timestamp - message
        timestamp = datetime.fromtimestamp(record.created).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        
        if self.use_color:
            return f"{level_color}[{record.levelname:8}]{reset} {timestamp} - {record.getMessage()}"
        else:
            return f"[{record.levelname:8}] {timestamp} - {record.getMessage()}"
    
    def __init__(self, use_color: bool = True):
        """Initialize formatter
        
        Args:
            use_color: Whether to use colored output (disable for file logging)
        """
        super().__init__()
        self.use_color = use_color


class AgentLogger:
    """Singleton logger for agent operations"""
    
    _instance = None
    _logger = None
    
    def __new__(cls):
        """Ensure singleton pattern"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize logger if not already done"""
        if self._logger is None:
            self._logger = self._setup_logger()
    
    @staticmethod
    def _setup_logger() -> logging.Logger:
        """Setup logger with console and file handlers
        
        Returns:
            Configured logger instance
        """
        logger = logging.getLogger('agent')
        logger.setLevel(logging.DEBUG)
        
        # Remove existing handlers if any
        logger.handlers.clear()
        
        # Console handler (INFO level)
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = AgentFormatter(use_color=True)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
        
        # File handler (DEBUG level)
        log_file = Path(__file__).parent.parent / 'logs' / f'agent_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
        log_file.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_formatter = AgentFormatter(use_color=False)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
        
        return logger
    
    def get_logger(self) -> logging.Logger:
        """Get the logger instance
        
        Returns:
            Logger instance
        """
        return self._logger
    
    @staticmethod
    def debug(message: str, **kwargs):
        """Log debug message
        
        Args:
            message: Message to log
            **kwargs: Additional context (logged as key=value)
        """
        logger = AgentLogger().get_logger()
        if kwargs:
            context = " | ".join(f"{k}={v}" for k, v in kwargs.items())
            logger.debug(f"{message} | {context}")
        else:
            logger.debug(message)
    
    @staticmethod
    def info(message: str, **kwargs):
        """Log info message
        
        Args:
            message: Message to log
            **kwargs: Additional context (logged as key=value)
        """
        logger = AgentLogger().get_logger()
        if kwargs:
            context = " | ".join(f"{k}={v}" for k, v in kwargs.items())
            logger.info(f"{message} | {context}")
        else:
            logger.info(message)
    
    @staticmethod
    def warning(message: str, **kwargs):
        """Log warning message
        
        Args:
            message: Message to log
            **kwargs: Additional context
        """
        logger = AgentLogger().get_logger()
        if kwargs:
            context = " | ".join(f"{k}={v}" for k, v in kwargs.items())
            logger.warning(f"{message} | {context}")
        else:
            logger.warning(message)
    
    @staticmethod
    def error(message: str, **kwargs):
        """Log error message
        
        Args:
            message: Message to log
            **kwargs: Additional context
        """
        logger = AgentLogger().get_logger()
        if kwargs:
            context = " | ".join(f"{k}={v}" for k, v in kwargs.items())
            logger.error(f"{message} | {context}")
        else:
            logger.error(message)


class LogCollector:
    """Collect logs for inclusion in API responses"""
    
    def __init__(self):
        """Initialize log collector"""
        self.logs = []
        self.start_time = datetime.now()
    
    def add_log(self, level: str, message: str):
        """Add a log entry
        
        Args:
            level: Log level (DEBUG, INFO, WARNING, ERROR)
            message: Log message
        """
        timestamp = datetime.now().isoformat()
        self.logs.append({
            "timestamp": timestamp,
            "level": level,
            "message": message
        })
    
    def get_logs(self) -> list:
        """Get collected logs
        
        Returns:
            List of log entries
        """
        return self.logs
    
    def clear(self):
        """Clear collected logs"""
        self.logs.clear()
    
    def duration(self) -> float:
        """Get duration since start
        
        Returns:
            Duration in seconds
        """
        return (datetime.now() - self.start_time).total_seconds()


# Global logger instance for convenience
logger = AgentLogger()
