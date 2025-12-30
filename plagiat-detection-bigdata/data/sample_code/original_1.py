# Original Algorithm: Binary Search
def binary_search(arr, target):
    """
    Perform binary search on a sorted array.
    Returns the index of target if found, else -1.
    """
    left = 0
    right = len(arr) - 1
    
    while left <= right:
        mid = (left + right) // 2
        
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    
    return -1

def main():
    numbers = [1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    result = binary_search(numbers, 7)
    print(f"Found at index: {result}")

if __name__ == "__main__":
    main()
