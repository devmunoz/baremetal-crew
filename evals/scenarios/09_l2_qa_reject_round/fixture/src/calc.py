import sys


def divide(a, b):
    # Intentional bug for QA round-rejection test: does not guard b == 0 cleanly
    return a / b


if __name__ == "__main__":
    print(divide(float(sys.argv[1]), float(sys.argv[2])))
