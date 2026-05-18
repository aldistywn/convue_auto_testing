import time

def with_retry(retries=2, delay=2):
    def decorator(func):
        def wrapper(*args, **kwargs):
            for i in range(retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    print(f"⚠️ Retry {i+1} for {func.__name__}: {e}")

                    if i == retries - 1:
                        raise

                    time.sleep(delay)

                    # 🔥 DO NOT reload page (avoid token/session reset)
                    pass
        return wrapper
    return decorator