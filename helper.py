from math import sqrt
import hashlib
from functools import wraps

def printlog(func):
    # @wraps
    def __wrapper(*args, **kwargs):
        print(f"{func.__name__} started with ({args}, {kwargs})")
        result = func(*args,**kwargs)
        print(f"{func.__name__} returned {result}")
        return result
    return __wrapper

def hash_password(password: str) -> str:
    """Хэширует пароль"""

    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    """Проверяет пароль"""
    return hash_password(password) == password_hash

class vector2:
    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y

    def __eq__(self, value):
        return isinstance(value, vector2) and self.x == value.x and self.y == value.y

    def __add__(self, value):
        if isinstance(value, (int, float, bool)):
            return vector2(self.x + value, self.y + value)
        elif isinstance(value, vector2):
            return vector2(self.x + value.x, self.y + value.y)
        else:
            raise TypeError(f"Unsupported type: {type(value)}")

    def __radd__(self, value):
        return self.__add__(value)

    def __iadd__(self, value):
        if isinstance(value, (int, float)):
            self.x += value
            self.y += value
        elif isinstance(value, vector2):
            self.x += value.x
            self.y += value.y
        else:
            raise TypeError(f"Unsupported type: {type(value)}")
        return self

    def __neg__(self):
        return vector2(-self.x, -self.y)
    
    def __sub__(self, other):
        if isinstance(other, (int, float, bool)):
            return vector2(self.x - other, self.y - other)
        elif isinstance(other, vector2):
            return vector2(self.x - other.x, self.y - other.y)
        else:
            raise TypeError(f"Unsupported type: {type(other)}")
    
    def __rsub__(self, other):
        return -self.__sub__(other)
    
    def __isub__(self, other):
        if isinstance(other, (int, float)):
            self.x -= other
            self.y -= other
        elif isinstance(other, vector2):
            self.x -= other.x
            self.y -= other.y
        else:
            raise TypeError(f"Unsupported type: {type(other)}")
        return self
    
    def to_dict(self):
        return {"x": self.x, "y": self.y}

    def get_distance(self, other):
        return sqrt((other.x - self.x) ** 2 + (other.y - self.y) ** 2)

    def get_distance_squared(self, other):
        return (other.x - self.x) ** 2 + (other.y - self.y) ** 2
    
    def __repr__(self):
        return f"vector2({self.x}, {self.y})"

