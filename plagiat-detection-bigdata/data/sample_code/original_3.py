# Code unique: Fibonacci avec memoization
from functools import lru_cache

@lru_cache(maxsize=None)
def fibonacci(n):
    """
    Calculate the nth Fibonacci number using memoization.
    """
    if n < 2:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)

def fibonacci_iterative(n):
    """
    Iterative approach for Fibonacci.
    """
    if n < 2:
        return n
    
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b

def print_fibonacci_sequence(count):
    """Print first 'count' Fibonacci numbers."""
    for i in range(count):
        print(fibonacci(i), end=" ")
    print()

if __name__ == "__main__":
    print_fibonacci_sequence(15)
