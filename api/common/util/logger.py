import asyncio
import logging
import sys
import time
import uuid
from functools import wraps
from typing import Dict, Optional

from api.common.context.request_context import set_core

LOG_FORMAT = "%(asctime)s - %(levelname)s - %(filename)s:%(funcName)s:%(lineno)d - %(message)s"


def setup_logger(name: str) -> logging.Logger:
    """
    Set up a logger with both console and file handlers.

    Args:
        name (str): Name of the logger

    Returns:
        logging.Logger: Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    # Remove existing handlers to avoid duplicate logs
    logger.handlers = []

    # Create formatter
    formatter = logging.Formatter(LOG_FORMAT)

    # Add console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


def log_execution_time(logger: logging.Logger, operation_name: Optional[str] = None):
    """
    Decorator to log the execution time of a function.
    Works with both synchronous and asynchronous functions.

    Args:
        logger (logging.Logger): Logger instance to use
        operation_name (str, optional): Custom name for the operation. If None, uses function name

    Returns:
        Callable: Decorated function
    """

    def decorator(func):
        if asyncio.iscoroutinefunction(func):
            # Async function
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                # Generate a unique operation ID
                op_id = str(uuid.uuid4())[:8]
                func_name = operation_name or func.__name__

                logger.debug(f"[Operation:{op_id}] Starting {func_name}")
                start_time = time.time()

                result = await func(*args, **kwargs)

                execution_time = time.time() - start_time
                logger.info(f"[Operation:{op_id}] Completed {func_name} in {execution_time:.3f}s")

                return result

            return async_wrapper
        else:
            # Sync function
            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                # Generate a unique operation ID
                op_id = str(uuid.uuid4())[:8]
                func_name = operation_name or func.__name__

                logger.debug(f"[Operation:{op_id}] Starting {func_name}")
                start_time = time.time()

                result = func(*args, **kwargs)

                execution_time = time.time() - start_time
                logger.info(f"[Operation:{op_id}] Completed {func_name} in {execution_time:.3f}s")

                return result

            return sync_wrapper

    return decorator


def log_exception(logger: logging.Logger, reraise: bool = True):
    """
    Decorator to log exceptions raised by a function.
    Works with both synchronous and asynchronous functions.

    Args:
        logger (logging.Logger): Logger instance to use
        reraise (bool): Whether to re-raise the exception after logging

    Returns:
        Callable: Decorated function
    """

    def decorator(func):
        if asyncio.iscoroutinefunction(func):
            # Async function
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    # Log with traceback
                    logger.exception(f"Exception in {func.__name__}: {str(e)}")

                    if reraise:
                        raise
                    return None

            return async_wrapper
        else:
            # Sync function
            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    # Log with traceback
                    logger.exception(f"Exception in {func.__name__}: {str(e)}")

                    if reraise:
                        raise
                    return None

            return sync_wrapper

    return decorator


class RequestLogger:
    """
    Context manager for logging request/response details.

    Example:
        with RequestLogger(logger, "API Call to Service X") as req_logger:
            response = make_api_call()
            req_logger.set_response(response)
    """

    def __init__(self, logger: logging.Logger, operation: str, request_data=None):
        self.logger = logger
        self.operation = operation
        self.request_id = str(uuid.uuid4())[:8]
        self.start_time: float = time.time()  # Initialize with current time
        self.request_data = request_data
        self.response_data = None

    def __enter__(self):
        # Reset start time at entry
        self.start_time = time.time()

        # Log request details
        if self.request_data:
            # Truncate request data if it's too long
            request_str = str(self.request_data)
            if len(request_str) > 10000:
                request_str = request_str[:10000] + "... [truncated]"
            self.logger.debug(f"[Request:{self.request_id}] {self.operation} - Request: {request_str}")
        else:
            self.logger.debug(f"[Request:{self.request_id}] {self.operation} - Started")

        return self

    def set_response(self, response_data):
        """Set response data to be logged on exit"""
        self.response_data = response_data

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time

        if exc_type:
            # Log exception details
            self.logger.exception(
                f"[Request:{self.request_id}] {self.operation} - Failed after {duration:.3f}s: {exc_val}"
            )
        else:
            # Log success and response details
            if self.response_data:
                # Truncate response data if it's too long
                response_str = str(self.response_data)
                if len(response_str) > 10000:
                    response_str = response_str[:10000] + "... [truncated]"
                self.logger.debug(
                    f"[Request:{self.request_id}] {self.operation} - Completed in {duration:.3f}s - Response: {response_str}"
                )
            else:
                self.logger.info(f"[Request:{self.request_id}] {self.operation} - Completed in {duration:.3f}s")

        # Don't suppress exceptions
        return False


class AsyncRequestLogger:
    """
    Async context manager for logging request/response details.

    Example:
        async with AsyncRequestLogger(logger, "API Call to Service X") as req_logger:
            response = await make_api_call()
            req_logger.set_response(response)
    """

    def __init__(self, logger: logging.Logger, operation: str, request_data=None):
        self.logger = logger
        self.operation = operation
        self.request_id = str(uuid.uuid4())[:8]
        self.start_time: float = time.time()  # Initialize with current time
        self.request_data = request_data
        self.response_data = None

    async def __aenter__(self):
        # Reset start time at entry
        self.start_time = time.time()

        # Log request details
        if self.request_data:
            # Truncate request data if it's too long
            request_str = str(self.request_data)
            if len(request_str) > 10000:
                request_str = request_str[:10000] + "... [truncated]"
            self.logger.debug(f"[Request:{self.request_id}] {self.operation} - Request: {request_str}")
        else:
            self.logger.debug(f"[Request:{self.request_id}] {self.operation} - Started")

        return self

    def set_response(self, response_data):
        """Set response data to be logged on exit"""
        self.response_data = response_data

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time

        if exc_type:
            # Log exception details
            self.logger.exception(
                f"[Request:{self.request_id}] {self.operation} - Failed after {duration:.3f}s: {exc_val}"
            )
        else:
            # Log success and response details
            if self.response_data:
                # Truncate response data if it's too long
                response_str = str(self.response_data)
                if len(response_str) > 10000:
                    response_str = response_str[:10000] + "... [truncated]"
                self.logger.debug(
                    f"[Request:{self.request_id}] {self.operation} - Completed in {duration:.3f}s - Response: {response_str}"
                )
            else:
                self.logger.info(f"[Request:{self.request_id}] {self.operation} - Completed in {duration:.3f}s")

        # Don't suppress exceptions
        return False


def truncate_for_logging(data, max_length: int = 500) -> str:
    """
    Truncate data for logging to prevent log bloat.

    Args:
        data: Data to truncate
        max_length: Maximum length of the string representation

    Returns:
        str: Truncated string representation
    """
    data_str = str(data)
    if len(data_str) > max_length:
        return data_str[:max_length] + "... [truncated]"
    return data_str


def sanitize_sensitive_data(data, sensitive_keys: Optional[list] = None) -> Dict:
    """
    Sanitize sensitive data for logging.

    Args:
        data: Dictionary containing data to sanitize
        sensitive_keys: List of keys to sanitize (default: ["password", "token", "key", "secret"])

    Returns:
        Dict: Sanitized dictionary
    """
    if sensitive_keys is None:
        sensitive_keys = ["password", "token", "key", "secret", "api_key", "authorization"]

    sanitized = data.copy()

    for key in sanitized:
        if any(sensitive_key in key.lower() for sensitive_key in sensitive_keys):
            sanitized[key] = "********"
        elif isinstance(sanitized[key], dict):
            sanitized[key] = sanitize_sensitive_data(sanitized[key], sensitive_keys)

    return sanitized


def log_core(core_name: str):
    """
    코어 함수의 실행을 로깅하는 데코레이터

    Args:
        core_name (str): 코어의 이름 (예: "chat", "adcopy_generation", "adcopy_review" 등)

    Returns:
        Callable: 데코레이터 함수
    """

    def decorator(func):
        # 데코레이터가 적용된 함수의 모듈 정보 저장
        module_name = func.__module__
        logger = setup_logger(module_name)

        if asyncio.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                set_core(core_name)
                logger.info(
                    f"Calling {func.__name__}",
                    extra={"function": func.__name__, "line_number": func.__code__.co_firstlineno},
                )
                return await func(*args, **kwargs)

            return async_wrapper
        else:

            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                set_core(core_name)
                logger.info(
                    f"Calling {func.__name__}",
                    extra={"function": func.__name__, "line_number": func.__code__.co_firstlineno},
                )
                return func(*args, **kwargs)

            return sync_wrapper

    return decorator
