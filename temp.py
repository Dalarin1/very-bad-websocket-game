import time


def cache(func):
    call_list = dict()

    def __wrapper(*args, **kwargs):
        if (tuple(args), tuple(kwargs.items())) not in call_list:
            call_list[(tuple(args), tuple(kwargs.items()))] = func(*args, **kwargs)
        return call_list[(tuple(args), tuple(kwargs.items()))]

    return __wrapper


def cache_with_print(func):
    call_list = dict()

    def __wrapper(*args, **kwargs):
        if (tuple(args), tuple(kwargs.items())) not in call_list:
            call_list[(tuple(args), tuple(kwargs.items()))] = func(*args, **kwargs)
            print(
                f"{args}, {kwargs}: ", call_list[(tuple(args), tuple(kwargs.items()))]
            )
        return call_list[(tuple(args), tuple(kwargs.items()))]

    return __wrapper


def measure_time(func):
    was_called = False

    def __wrapper(*args, **kwargs):
        nonlocal was_called
        start = time.time()
        res = func(*args, **kwargs)
        if not was_called:
            print(time.time() - start)
            was_called = not was_called
        return res

    return __wrapper


def fibib(n):
    if n == 1:
        return 1
    if n == 0:
        return 0
    return fibib(n - 1) + fibib(n - 2)


# fibib = measure_time(cache_with_print(fibib))

# print(fibib(100))

def log(func):
    def __wrapper(*args, **kwargs):
        res = func(*args, **kwargs)
        print(
            f"ВЫзвана функция {func.__name__}, Результат: {res},  Аргументы: {args, kwargs}"
        )
        return res
    __wrapper.__name__ = func.__name__
    return __wrapper


def ask(func):
    was_called = False
    def __wrapper(*args, **kwargs):
        nonlocal was_called
        if not was_called:   
            was_called = not was_called 
            a = input(f"Wanna start {func.__name__}: ? [y/n]")
            if a.lower() not in ["y", "yes", "да"]:
                print("отмена пользователем")
                return
            else:
                return func(*args, **kwargs)
        else:
            return func(*args, **kwargs)
    __wrapper.__name__ = func.__name__
    return __wrapper

fibib = measure_time(cache(ask(fibib)))
print(fibib(100))

def validate_args(func):
    def __wrapper(*args, **kwargs):
        arglen = len(args) + len(kwargs)
        if arglen < 1:
            print("Not enough arguments")
            return
        elif arglen > 1:
            print("Too many args")
            return
        else:
            arg = None
            if len(args) == 0:
                arg = kwargs.values()[0]
            else:
                arg = args[0]

            if not isinstance(arg, int):
                print("Wrong argument type")
                return
            if arg < 0:
                print("Negative argument")
                return
            return func(arg)

    return __wrapper


@validate_args
def fun(x):
    print(x)


fun(1, 1)
fun()
fun("swtring")
fun(-1)
fun(10)
log(fun)(10)

