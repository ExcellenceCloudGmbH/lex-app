import threading


def LexSingleton(cls):
    """
    Turn ``cls`` into a singleton without replacing it with a function.

    The previous implementation returned a factory function, which meant the
    module-level name no longer pointed at the class object. That breaks
    pickling for instances of decorated classes because pickle resolves
    ``module.ClassName`` back to the wrapper function instead of the class.

    Synchronises ``__new__`` and ``__init__`` with a re-entrant lock so
    concurrent callers (including Python 3.13+ free-threaded runtimes) never
    allocate duplicate instances or observe a half-initialised singleton.
    """
    _singleton_lock = threading.RLock()

    class SingletonWrapper(cls):
        _singleton_instance = None
        _singleton_initialized = False
        _singleton_initializing_thread = None

        def __new__(inner_cls, *args, **kwargs):
            if inner_cls._singleton_instance is None:
                with _singleton_lock:
                    if inner_cls._singleton_instance is None:
                        inner_cls._singleton_instance = super(SingletonWrapper, inner_cls).__new__(inner_cls)
            return inner_cls._singleton_instance

        def __init__(self, *args, **kwargs):
            if self._singleton_initialized:
                return
            current_tid = threading.get_ident()
            with _singleton_lock:
                if self._singleton_initialized or self._singleton_initializing_thread == current_tid:
                    return
                type(self)._singleton_initializing_thread = current_tid
                try:
                    super().__init__(*args, **kwargs)
                    self._singleton_initialized = True
                finally:
                    type(self)._singleton_initializing_thread = None

    SingletonWrapper.__name__ = cls.__name__
    SingletonWrapper.__qualname__ = cls.__qualname__
    SingletonWrapper.__module__ = cls.__module__
    SingletonWrapper.__doc__ = cls.__doc__

    return SingletonWrapper
